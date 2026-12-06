"""Benchmark quality gates for accuracy and latency regressions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BenchmarkGateThresholds:
    min_top5_accuracy: float = 0.99
    max_mean_latency_ms: float = 100.0
    max_top1_misses: int | None = None


@dataclass(frozen=True)
class BenchmarkGateIssue:
    code: str
    metric: str
    actual: float
    threshold: float

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "metric": self.metric,
            "actual": self.actual,
            "threshold": self.threshold,
        }


@dataclass(frozen=True)
class BenchmarkGateResult:
    issues: tuple[BenchmarkGateIssue, ...]

    @property
    def passed(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "issue_count": len(self.issues),
            "issues": [issue.to_dict() for issue in self.issues],
        }

    def as_lines(self) -> tuple[str, ...]:
        if self.passed:
            return ("benchmark_gate_passed=true",)
        return tuple(
            f"{issue.code}: metric={issue.metric} actual={issue.actual} threshold={issue.threshold}"
            for issue in self.issues
        )


def evaluate_benchmark_gates(
    record: dict[str, Any],
    *,
    thresholds: BenchmarkGateThresholds | None = None,
) -> BenchmarkGateResult:
    thresholds = thresholds or BenchmarkGateThresholds()
    issues = []
    top5_accuracy = _number(record, "top5_accuracy")
    mean_latency_ms = _number(record, "mean_latency_ms")
    top1_misses = _number(record, "top1_misses")

    if top5_accuracy < thresholds.min_top5_accuracy:
        issues.append(
            BenchmarkGateIssue(
                code="top5_accuracy_below_minimum",
                metric="top5_accuracy",
                actual=top5_accuracy,
                threshold=thresholds.min_top5_accuracy,
            )
        )
    if mean_latency_ms > thresholds.max_mean_latency_ms:
        issues.append(
            BenchmarkGateIssue(
                code="mean_latency_above_maximum",
                metric="mean_latency_ms",
                actual=mean_latency_ms,
                threshold=thresholds.max_mean_latency_ms,
            )
        )
    if thresholds.max_top1_misses is not None and top1_misses > thresholds.max_top1_misses:
        issues.append(
            BenchmarkGateIssue(
                code="top1_misses_above_maximum",
                metric="top1_misses",
                actual=top1_misses,
                threshold=float(thresholds.max_top1_misses),
            )
        )

    return BenchmarkGateResult(issues=tuple(issues))


def _number(payload: dict[str, Any], key: str) -> float:
    if key not in payload:
        raise ValueError(f"benchmark record missing metric: {key}")
    value = payload[key]
    if not isinstance(value, int | float):
        raise ValueError(f"benchmark metric must be numeric: {key}")
    return float(value)
