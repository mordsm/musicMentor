"""Run source quality checks for available local melody sources."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.melody.models import Melody
from app.sources import (
    FixtureMelodySource,
    MidiSourceAdapter,
    MusicXMLSourceAdapter,
    format_quality_report,
    has_quality_errors,
    validate_melody_source,
)


def load_source_melodies(source: str, path: str | None = None) -> list[Melody]:
    if source == "fixture":
        return FixtureMelodySource().load()
    if source == "midi":
        if path is None:
            raise ValueError("--path is required for MIDI source quality checks")
        return MidiSourceAdapter().load_from_file(path)
    if source == "musicxml":
        if path is None:
            raise ValueError("--path is required for MusicXML source quality checks")
        return MusicXMLSourceAdapter().load_from_file(path)
    raise ValueError(f"unsupported source: {source}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MusicMentor melody source quality checks.")
    parser.add_argument(
        "--source",
        choices=("fixture", "midi", "musicxml"),
        default="fixture",
        help="Source to validate.",
    )
    parser.add_argument("--path", help="Path to a MIDI or MusicXML file when validating file-based sources.")
    args = parser.parse_args()

    try:
        melodies = load_source_melodies(args.source, args.path)
    except (ImportError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    issues = validate_melody_source(melodies)
    print(format_quality_report(issues))
    if has_quality_errors(issues):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
