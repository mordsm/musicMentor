"""Verify a local speech model loads without opening the microphone."""
import argparse
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.speech.recognition import LocalHebrewSpeechInput


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    args = parser.parse_args()
    recognizer = LocalHebrewSpeechInput(args.model, recorder=lambda n, rate, device: np.zeros((n, 1), dtype=np.float32))
    print("Local model loaded; silence transcription:", repr(recognizer.listen(seconds=1)))


if __name__ == "__main__":
    main()
