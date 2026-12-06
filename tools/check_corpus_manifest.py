"""Check and compare MusicMentor corpus sync manifests."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources import (
    check_corpus_sync_manifest_record,
    diff_corpus_sync_manifest_records,
    load_corpus_sync_manifest_record,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check and compare corpus sync manifests.")
    parser.add_argument("manifest", help="Path to the current corpus sync manifest JSON file.")
    parser.add_argument("--before", help="Optional baseline manifest JSON file to compare against.")
    parser.add_argument("--verify-cache", action="store_true", help="Verify that each cache_path exists on disk.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    parser.add_argument("--fail-on-diff", action="store_true", help="Exit non-zero when --before detects any diff.")
    args = parser.parse_args()

    manifest = load_corpus_sync_manifest_record(args.manifest)
    check = check_corpus_sync_manifest_record(manifest, verify_cache=args.verify_cache)
    diff = None
    if args.before:
        diff = diff_corpus_sync_manifest_records(load_corpus_sync_manifest_record(args.before), manifest)

    if args.json:
        payload = {"check": check.to_dict()}
        if diff is not None:
            payload["diff"] = diff.to_dict()
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for line in check.as_lines():
            print(line)
        if diff is not None:
            for line in diff.as_lines():
                print(line)

    if not check.ok or (args.fail_on_diff and diff is not None and diff.changed):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
