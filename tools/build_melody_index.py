"""Build a local MusicMentor melody index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources import (
    FixtureMelodySource,
    build_local_melody_index,
    load_melody_directory,
    save_local_melody_index,
)


def format_index_summary(index: object) -> str:
    sources: dict[str, int] = {}
    for entry in index.entries:
        sources[entry.source] = sources.get(entry.source, 0) + 1
    lines = [
        f"melodies={index.melody_count}",
        f"quality_issues={len(index.quality_issues)}",
        "sources=" + ",".join(f"{source}:{count}" for source, count in sorted(sources.items())),
        f"ngram_keys={len(index.ngram_index)}",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a local MusicMentor melody index.")
    parser.add_argument(
        "--source",
        choices=("fixture", "directory"),
        default="fixture",
        help="Melody source to index.",
    )
    parser.add_argument("--path", help="Directory path when --source directory is used.")
    parser.add_argument("--output", help="Write index JSON to this path.")
    parser.add_argument("--json", action="store_true", help="Print index JSON to stdout.")
    args = parser.parse_args()

    if args.source == "fixture":
        melodies = FixtureMelodySource().load()
    else:
        if args.path is None:
            raise SystemExit("--path is required when --source directory is used")
        ingestion = load_melody_directory(args.path)
        melodies = list(ingestion.melodies)
        if ingestion.errors:
            for error in ingestion.errors:
                print(f"ingestion_error path={error.path} source={error.source_type} message={error.message}", file=sys.stderr)

    index = build_local_melody_index(melodies)

    if args.output:
        save_local_melody_index(args.output, index)

    if args.json:
        print(json.dumps(index.to_dict(), indent=2, sort_keys=True))
    else:
        print(format_index_summary(index))

    if index.quality_issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
