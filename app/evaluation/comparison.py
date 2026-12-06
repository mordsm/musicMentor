"""Compare two benchmark JSON records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


METRICS = (
    "top1_accuracy",
    "top5_accuracy",
    "mean_rank",
    "mean_latency_ms",
    "ambiguous_query_count",
    "top1_misses",
)


@dataclass(frozen=True)
class BenchmarkMetricDelta:
    metric: str
    before: float
    after: float
    delta: float


@dataclass(frozen=True)
class BenchmarkComparison:
    deltas: tuple[BenchmarkMetricDelta, ...]

    def as_lines(self) -> tuple[str, ...]:
        return tuple(
            f"{delta.metric}: before={delta.before} after={delta.after} delta={delta.delta:+.4f}"
            for delta in self.deltas
        )


def compare_benchmark_records(
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    metrics: tuple[str, ...] = METRICS,
) -> BenchmarkComparison:
    deltas = []
    for metric in metrics:
        before_value = _number(before, metric)
        after_value = _number(after, metric)
        deltas.append(
            BenchmarkMetricDelta(
                metric=metric,
                before=before_value,
                after=after_value,
                delta=round(after_value - before_value, 4),
            )
        )
    return BenchmarkComparison(deltas=tuple(deltas))


def _number(payload: dict[str, Any], key: str) -> float:
    if key not in payload:
        raise ValueError(f"benchmark record missing metric: {key}")
    value = payload[key]
    if not isinstance(value, int | float):
        raise ValueError(f"benchmark metric must be numeric: {key}")
    return float(value)

