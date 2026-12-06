"""Transcribe a monophonic audio file into MusicMentor note events."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe a local monophonic audio file.")
    parser.add_argument("path", help="Path to a local audio file.")
    args = parser.parse_args()

    melody = LibrosaMonophonicTranscriber().transcribe_audio_file(args.path)
    print(
        json.dumps(
            {
                "melody_id": melody.melody_id,
                "source": melody.source,
                "metadata": melody.metadata,
                "notes": [
                    {
                        "pitch": note.pitch,
                        "start_time": note.start_time,
                        "duration": note.duration,
                        "confidence": note.confidence,
                    }
                    for note in melody.notes
                ],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
