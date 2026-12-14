"""Run local Hebrew TTS to local STT without speaker or microphone use."""
import argparse
import io
import sys
from pathlib import Path
import librosa
import numpy as np
import soundfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.lesson.commands import parse_command
from app.speech.recognition import LocalHebrewSpeechInput
from app.speech.winrt import synthesize_hebrew


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--phrase", default="עצור")
    args = parser.parse_args(argv)
    audio = synthesize_hebrew(args.phrase)
    samples, rate = soundfile.read(io.BytesIO(audio), dtype="float32", always_2d=True)
    samples = np.mean(samples, axis=1)
    if rate != 16000:
        samples = librosa.resample(samples, orig_sr=rate, target_sr=16000)
    recognizer = LocalHebrewSpeechInput(args.model, recorder=lambda count, sample_rate, device: samples.reshape(-1, 1))
    recognized = recognizer.listen()
    print(f"Generated phrase: {args.phrase}; recognized: {recognized!r}; command: {parse_command(recognized).value}")
    return 0 if parse_command(recognized).value != "unknown" else 1


if __name__ == "__main__":
    raise SystemExit(main())
