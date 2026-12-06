"""Persistence boundary for benchmark JSON records."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.common.json_store import read_json, write_json
from app.evaluation.benchmark import BenchmarkResult, benchmark_result_to_dict


def save_benchmark_result(path: str | Path, result: BenchmarkResult) -> None:
    write_json(path, benchmark_result_to_dict(result))


def load_benchmark_record(path: str | Path) -> dict[str, Any]:
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise ValueError("benchmark record must be a JSON object")
    return payload

