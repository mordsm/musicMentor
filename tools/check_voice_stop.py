"""Exercise experimental voice-stop monitoring using generated audio only."""
import argparse
import io
import sys
from pathlib import Path
from threading import Event
import librosa
import numpy as np
import soundfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.speech.recognition import LocalHebrewSpeechInput
from app.speech.stop_monitor import VoiceStopMonitor
from app.speech.winrt import synthesize_hebrew
from tools.voice_lesson_simulation import generated_music


def check_monitor(recognizer, samples):
    done = Event()
    texts = []
    class Observed:
        def transcribe_samples(self, audio):
            result = recognizer.transcribe_samples(audio)
            texts.append(result)
            done.set()
            return result
    monitor = VoiceStopMonitor(Observed())
    monitor.start()
    data = np.pad(samples, (0, max(0, 32000 - len(samples))))
    for i in range(0, len(data), 1024):
        monitor.feed(data[i:i+1024])
    completed = done.wait(60)
    monitor.close()
    if not completed or monitor.failure:
        raise RuntimeError(f"Voice monitor did not finish: {monitor.failure}")
    return {"recognized": texts[0], "stop": monitor.stop_requested.is_set(), "dropped": monitor.dropped}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    args = parser.parse_args(argv)
    recognizer = LocalHebrewSpeechInput(args.model, recorder=lambda *a: None)
    audio = synthesize_hebrew("עצור")
    samples, rate = soundfile.read(io.BytesIO(audio), dtype="float32", always_2d=True)
    samples = np.mean(samples, axis=1)
    if rate != 16000:
        samples = librosa.resample(samples, orig_sr=rate, target_sr=16000)
    voice = check_monitor(recognizer, samples)
    music = check_monitor(recognizer, generated_music([60, 62, 64]))
    print("Generated stop:", voice)
    print("Generated music:", music)
    return 0 if voice["stop"] and not music["stop"] and not voice["dropped"] and not music["dropped"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
