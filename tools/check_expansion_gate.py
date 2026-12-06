"""Check a pre-expansion gate record before growing a corpus batch."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.common.json_store import read_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a corpus expansion gate record.")
    parser.add_argument("gate_record", help="Path to the pre-expansion gate JSON record.")
    parser.add_argument("--expected-gate-id", default="reviewed25_to_reviewed100")
    args = parser.parse_args()

    payload = read_json(args.gate_record)
    if not isinstance(payload, dict):
        raise SystemExit("expansion gate record must be a JSON object")
    if payload.get("gate_id") != args.expected_gate_id:
        raise SystemExit(f"unexpected gate_id: {payload.get('gate_id')}")
    if payload.get("passed") is not True:
        raise SystemExit("expansion gate did not pass")
    failed = [run for run in payload.get("runs", []) if isinstance(run, dict) and run.get("passed") is not True]
    if failed:
        raise SystemExit("expansion gate contains failed checks")
    print("expansion_gate_passed=true")


if __name__ == "__main__":
    main()
