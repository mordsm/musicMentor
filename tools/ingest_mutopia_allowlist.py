"""Ingest approved Mutopia MIDI allowlist entries."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources import (
    MUTOPIA_ALLOWLIST,
    build_mutopia_sync_manifest,
    build_local_melody_index,
    ingest_mutopia_allowlist,
    mutopia_allowlist_to_dict,
    save_corpus_sync_manifest,
    save_local_melody_index,
)
from app.sources.remote_adapter import RemoteMelodyAdapter


def format_mutopia_ingestion_summary(melodies: object, index: object) -> str:
    return "\n".join(
        [
            f"melodies={len(melodies)}",
            f"quality_issues={len(index.quality_issues)}",
            f"ngram_keys={len(index.ngram_index)}",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest approved Mutopia MIDI allowlist entries.")
    parser.add_argument("--list", action="store_true", help="Print the Mutopia allowlist and exit.")
    parser.add_argument(
        "--entry-id",
        action="append",
        help="Allowlist entry id to ingest. May be repeated. Defaults to all allowlisted entries.",
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    parser.add_argument("--index-output", help="Write a local melody index JSON file.")
    parser.add_argument("--manifest-output", help="Write a corpus sync manifest JSON file.")
    parser.add_argument(
        "--allow-insecure-tls",
        action="store_true",
        help="Disable TLS certificate verification for allowlisted Mutopia downloads.",
    )
    args = parser.parse_args()

    if args.list:
        print(json.dumps(mutopia_allowlist_to_dict(), indent=2, sort_keys=True))
        return

    try:
        adapter = None
        if args.allow_insecure_tls:
            print("warning: TLS certificate verification disabled for allowlisted Mutopia downloads", file=sys.stderr)
            adapter = RemoteMelodyAdapter(verify_tls=False)
        melodies = ingest_mutopia_allowlist(tuple(args.entry_id) if args.entry_id else None, adapter=adapter)
    except (ImportError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc

    index = build_local_melody_index(melodies)
    if args.index_output:
        save_local_melody_index(args.index_output, index)
    if args.manifest_output:
        selected_ids = set(args.entry_id or [entry.entry_id for entry in MUTOPIA_ALLOWLIST])
        selected_entries = tuple(entry for entry in MUTOPIA_ALLOWLIST if entry.entry_id in selected_ids)
        save_corpus_sync_manifest(args.manifest_output, build_mutopia_sync_manifest(selected_entries, index))

    if args.json:
        print(json.dumps(index.to_dict(), indent=2, sort_keys=True))
    else:
        print(format_mutopia_ingestion_summary(melodies, index))

    if index.quality_issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
