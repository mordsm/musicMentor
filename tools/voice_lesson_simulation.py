"""Exercise the local voice and live-note pipeline with generated data only."""
import argparse
import io
import sys
from pathlib import Path
import numpy as np
import librosa
import soundfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evaluation.live_synthetic import events_from_samples
from app.lesson.voice_lesson import VoiceLesson, LiveAttempt
from app.melody.models import Melody
from app.playback import render_demonstration
from app.speech.recognition import LocalHebrewSpeechInput
from app.speech.winrt import synthesize_hebrew


def generated_music(pitches, rate=16000):
    blocks = [np.zeros(round(.2 * rate))]
    for pitch in pitches:
        t = np.arange(round(.5 * rate)) / rate
        envelope = np.minimum(1, np.minimum(t / .02, (.5 - t) / .03))
        blocks.extend((.2 * np.sin(2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t) * envelope,
                       np.zeros(round(.15 * rate))))
    return np.concatenate(blocks).astype(np.float32)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generated-data voice lesson without physical devices")
    parser.add_argument("model")
    args = parser.parse_args(argv)
    model = LocalHebrewSpeechInput(args.model, recorder=lambda *a: None)
    spoken = []
    def say(text):
        data = synthesize_hebrew(text)
        spoken.append((text, len(data)))
        print(f"Teacher (generated locally): {text}", flush=True)
    def recognize(text):
        audio = synthesize_hebrew(text)
        samples, rate = soundfile.read(io.BytesIO(audio), dtype="float32", always_2d=True)
        mono = np.mean(samples, axis=1)
        if rate != 16000:
            mono = librosa.resample(mono, orig_sr=rate, target_sr=16000)
        model.recorder = lambda count, sample_rate, device: mono.reshape(-1, 1)
        return model.listen()
    attempts = iter(((60, 63, 64), (60, 62, 64)))
    results = []
    def capture(coach):
        correction = []
        def on_note(note, timestamp):
            feedback = coach.observe(note, timestamp)
            if feedback is not None:
                correction.append(feedback)
                return True
            return coach.uncertain
        notes, times = events_from_samples(generated_music(next(attempts)), 16000, on_note=on_note)
        result = LiveAttempt(notes, correction[0] if correction else None, times[-1] if times else 0,
                             coach.uncertain, times)
        results.append(result)
        return result
    ref = Melody.from_pitches("synthetic", "Generated practice", (60, 62, 64))
    demo = []
    answers = iter(("מתחיל", "תווים", "תווים", "עשר דקות", "עשר דקות"))
    confirmation = None
    def intake_answer():
        nonlocal confirmation
        if confirmation is not None:
            expected, confirmation = confirmation, None
        else:
            expected = next(answers)
        recognized = recognize(expected)
        print(f"Generated intake {expected!r}; recognized {recognized!r}", flush=True)
        if expected not in ("כן", "לא"):
            confirmation = "כן" if recognized.strip().strip(".,!?;:") == expected else "לא"
        return recognized
    def demonstrate(notes, scale):
        samples = render_demonstration(notes, tempo_scale=scale)
        demo.append((tuple(n.pitch for n in notes), len(samples)))
    lesson = VoiceLesson(ref, say=say, listen=intake_answer, demonstrate=demonstrate, capture=capture)
    if not lesson.intake():
        return 1
    lesson.demonstrate(ref.notes, lesson.tempo_scale)
    for phrase in ("תרגל", "תרגל", "עצור"):
        command = recognize(phrase)
        print(f"Generated command {phrase!r}; recognized {command!r}", flush=True)
        if not command or not lesson.dispatch(command):
            if phrase == "עצור" and command:
                break
            return 1
    if (len(results) != 2 or results[0].correction is None or results[1].correction is not None
            or results[1].uncertain or len(results[1].notes) != 3 or len(demo) < 2 or not spoken):
        return 1
    print("Generated-data lesson completed; no microphone or speaker was used.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
