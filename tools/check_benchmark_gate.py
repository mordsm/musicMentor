"""Check benchmark JSON records against accuracy and latency gates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.evaluation.gates import BenchmarkGateThresholds, evaluate_benchmark_gates
from app.evaluation.persistence import load_benchmark_record


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a benchmark JSON record against quality gates.")
    parser.add_argument("benchmark", help="Path to benchmark JSON record.")
    parser.add_argument("--min-top5-accuracy", type=float, default=0.99)
    parser.add_argument("--max-mean-latency-ms", type=float, default=100.0)
    parser.add_argument("--max-top1-misses", type=int)
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    args = parser.parse_args()

    result = evaluate_benchmark_gates(
        load_benchmark_record(args.benchmark),
        thresholds=BenchmarkGateThresholds(
            min_top5_accuracy=args.min_top5_accuracy,
            max_mean_latency_ms=args.max_mean_latency_ms,
            max_top1_misses=args.max_top1_misses,
        ),
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        for line in result.as_lines():
            print(line)
    if not result.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
