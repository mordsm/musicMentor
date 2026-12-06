"""Performance Analyzer entry guard."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.practice.readiness import PracticeReadinessDecision


class PerformanceAnalysisStatus(StrEnum):
    READY = "ready"
    NEEDS_MELODY_CONFIRMATION = "needs_melody_confirmation"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class PerformanceAnalysisGate:
    status: PerformanceAnalysisStatus
    melody_id: str | None
    reason: str


def prepare_performance_analysis(decision: "PracticeReadinessDecision") -> PerformanceAnalysisGate:
    """Gate performance analysis on confirmed melody identity."""

    from app.practice.readiness import PracticeReadinessAction

    if decision.action == PracticeReadinessAction.ANALYZE_PERFORMANCE and decision.selected_match is not None:
        return PerformanceAnalysisGate(
            status=PerformanceAnalysisStatus.READY,
            melody_id=decision.selected_match.melody_id,
            reason="Melody identity is confirmed enough for performance analysis.",
        )

    if decision.action == PracticeReadinessAction.CONFIRM_MELODY:
        return PerformanceAnalysisGate(
            status=PerformanceAnalysisStatus.NEEDS_MELODY_CONFIRMATION,
            melody_id=None,
            reason="Performance analysis requires a confirmed reference melody.",
        )

    return PerformanceAnalysisGate(
        status=PerformanceAnalysisStatus.NO_MATCH,
        melody_id=None,
        reason="Performance analysis cannot run without a melody candidate.",
    )
