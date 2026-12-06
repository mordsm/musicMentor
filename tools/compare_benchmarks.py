"""Compare two benchmark JSON export files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.evaluation.comparison import compare_benchmark_records
from app.evaluation.persistence import load_benchmark_record


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two benchmark JSON records.")
    parser.add_argument("before", help="Path to the baseline benchmark JSON file.")
    parser.add_argument("after", help="Path to the new benchmark JSON file.")
    args = parser.parse_args()

    comparison = compare_benchmark_records(
        load_benchmark_record(args.before),
        load_benchmark_record(args.after),
    )
    for line in comparison.as_lines():
        print(line)


if __name__ == "__main__":
    main()

