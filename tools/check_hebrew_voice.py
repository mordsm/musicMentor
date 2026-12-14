"""Generate Hebrew speech in memory without playing audio."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.speech.winrt import synthesize_hebrew


def main():
    parser = argparse.ArgumentParser()
    parser.parse_args()
    audio = synthesize_hebrew("שלום, זהו תרגול מוזיקלי.")
    print(f"Synthesized {len(audio)} bytes in memory; no audio was played.")


if __name__ == "__main__":
    main()
