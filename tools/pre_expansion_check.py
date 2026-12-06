"""Run the local pre-expansion health checks for MusicMentor corpora."""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.common.json_store import write_json

repo_root = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class CheckCommand:
    name: str
    args: tuple[str, ...]


@dataclass(frozen=True)
class CheckRun:
    name: str
    exit_code: int

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "exit_code": self.exit_code,
            "passed": self.exit_code == 0,
        }


def build_pre_expansion_commands(
    *,
    manifest: str,
    benchmark: str,
    top5_accuracy: float,
    max_mean_latency_ms: float,
    max_top1_misses: int,
    include_combined_benchmark: bool,
    allow_insecure_tls: bool,
) -> tuple[CheckCommand, ...]:
    commands = [
        CheckCommand("unit_tests", (sys.executable, "-m", "unittest", "discover", "-s", "tests")),
        CheckCommand("compileall", (sys.executable, "-m", "compileall", "app", "tests", "tools")),
        CheckCommand(
            "manifest",
            (
                sys.executable,
                "tools/check_corpus_manifest.py",
                manifest,
                "--verify-cache",
            ),
        ),
        CheckCommand(
            "policy",
            (
                sys.executable,
                "tools/corpus_expansion_status.py",
                manifest,
                "--top5-accuracy",
                str(top5_accuracy),
                "--verify-cache",
            ),
        ),
        CheckCommand(
            "benchmark_gate",
            (
                sys.executable,
                "tools/check_benchmark_gate.py",
                benchmark,
                "--min-top5-accuracy",
                str(top5_accuracy),
                "--max-mean-latency-ms",
                str(max_mean_latency_ms),
                "--max-top1-misses",
                str(max_top1_misses),
            ),
        ),
    ]
    if include_combined_benchmark:
        command = [sys.executable, "-m", "app.evaluation.combined_corpus_benchmark", "--failures", "--failure-limit", "3"]
        if allow_insecure_tls:
            command.append("--allow-insecure-tls")
        commands.append(CheckCommand("combined_benchmark", tuple(command)))
    return tuple(commands)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MusicMentor pre-expansion checks.")
    parser.add_argument("--manifest", default="data/normalized/mutopia_reviewed25_manifest.json")
    parser.add_argument("--benchmark", default="data/benchmark/mutopia_reviewed25_window24_benchmark.json")
    parser.add_argument("--top5-accuracy", type=float, default=0.99)
    parser.add_argument("--max-mean-latency-ms", type=float, default=100.0)
    parser.add_argument("--max-top1-misses", type=int, default=0)
    parser.add_argument("--include-combined-benchmark", action="store_true")
    parser.add_argument("--allow-insecure-tls", action="store_true")
    parser.add_argument("--list", action="store_true", help="Print planned commands without running them.")
    parser.add_argument("--output", help="Write a JSON pre-expansion gate record.")
    args = parser.parse_args()

    commands = build_pre_expansion_commands(
        manifest=args.manifest,
        benchmark=args.benchmark,
        top5_accuracy=args.top5_accuracy,
        max_mean_latency_ms=args.max_mean_latency_ms,
        max_top1_misses=args.max_top1_misses,
        include_combined_benchmark=args.include_combined_benchmark,
        allow_insecure_tls=args.allow_insecure_tls,
    )

    if args.list:
        for command in commands:
            print(f"{command.name}: {' '.join(command.args)}")
        return

    runs = []
    for command in commands:
        print(f"== {command.name} ==", flush=True)
        completed = subprocess.run(command.args, cwd=repo_root, check=False)
        runs.append(CheckRun(name=command.name, exit_code=completed.returncode))
        if completed.returncode != 0:
            if args.output:
                write_json(args.output, _gate_record(args, commands, tuple(runs), passed=False))
            raise SystemExit(completed.returncode)
    if args.output:
        write_json(args.output, _gate_record(args, commands, tuple(runs), passed=True))
    print("pre_expansion_check_passed=true", flush=True)


def _gate_record(
    args: argparse.Namespace,
    commands: tuple[CheckCommand, ...],
    runs: tuple[CheckRun, ...],
    *,
    passed: bool,
) -> dict[str, Any]:
    return {
        "gate_id": "reviewed25_to_reviewed100",
        "generated_at": datetime.now(UTC).isoformat(),
        "passed": passed,
        "manifest": args.manifest,
        "benchmark": args.benchmark,
        "thresholds": {
            "top5_accuracy": args.top5_accuracy,
            "max_mean_latency_ms": args.max_mean_latency_ms,
            "max_top1_misses": args.max_top1_misses,
        },
        "include_combined_benchmark": args.include_combined_benchmark,
        "commands": [
            {
                "name": command.name,
                "args": list(command.args),
            }
            for command in commands
        ],
        "runs": [run.to_dict() for run in runs],
    }


if __name__ == "__main__":
    main()
