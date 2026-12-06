"""Ingest a local directory of MIDI and MusicXML files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources import directory_ingestion_result_to_dict, load_melody_directory


def format_directory_ingestion_summary(result: object) -> str:
    lines = [
        f"root={result.root}",
        f"scanned_files={result.scanned_file_count}",
        f"loaded_files={result.loaded_file_count}",
        f"melodies={result.melody_count}",
        f"errors={len(result.errors)}",
    ]
    for error in result.errors:
        lines.append(f"error path={error.path} source={error.source_type} message={error.message}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest local MIDI/MusicXML files into canonical melodies.")
    parser.add_argument("path", help="Directory containing .mid, .midi, .musicxml, .xml, or .mxl files.")
    parser.add_argument("--no-recursive", action="store_true", help="Only scan the top-level directory.")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable JSON result.")
    args = parser.parse_args()

    try:
        result = load_melody_directory(args.path, recursive=not args.no_recursive)
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    if args.json:
        print(json.dumps(directory_ingestion_result_to_dict(result), indent=2, sort_keys=True))
    else:
        print(format_directory_ingestion_summary(result))

    if result.errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
