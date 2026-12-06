"""Report corpus expansion stage and gate status for a sync manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources import (
    corpus_expansion_policy_to_dict,
    evaluate_mutopia_expansion_status,
    load_corpus_sync_manifest_record,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Report corpus expansion policy status.")
    parser.add_argument("manifest", nargs="?", help="Path to a corpus sync manifest JSON file.")
    parser.add_argument("--top5-accuracy", type=float, help="Latest combined benchmark Top-5 accuracy.")
    parser.add_argument("--verify-cache", action="store_true", help="Verify that cache files exist.")
    parser.add_argument("--policy", action="store_true", help="Print the expansion policy ladder and exit.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    args = parser.parse_args()

    if args.policy:
        print(json.dumps(corpus_expansion_policy_to_dict(), indent=2, sort_keys=True))
        return
    if not args.manifest:
        raise SystemExit("manifest path is required unless --policy is used")

    manifest = load_corpus_sync_manifest_record(args.manifest)
    status = evaluate_mutopia_expansion_status(
        manifest,
        top5_accuracy=args.top5_accuracy,
        verify_cache=args.verify_cache,
    )
    if args.json:
        print(json.dumps(status.to_dict(), indent=2, sort_keys=True))
        return
    for line in status.as_lines():
        print(line)


if __name__ == "__main__":
    main()
