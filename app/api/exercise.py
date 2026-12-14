"""Evaluate a selected exercise without attempting melody identification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from app.learning import LearningObservation, observations_from_alignment
from app.melody.models import Melody
from app.performance import align_performance
from app.performance.alignment import PerformanceAlignment
from app.practice import PracticeSession, create_practice_session, recommendations_from_observations


class ExerciseStatus(StrEnum):
    READY = "ready"
    RETRY = "retry"


@dataclass(frozen=True)
class ExerciseResult:
    status: ExerciseStatus
    reason: str
    alignment: PerformanceAlignment | None = None
    observations: tuple[LearningObservation, ...] = ()
    practice_session: PracticeSession | None = None


def evaluate_exercise(
    reference: Melody,
    performed: Melody,
    *,
    minimum_confidence: float = 0.7,
) -> ExerciseResult:
    """Analyze a known exercise only when the input is sufficiently reliable.

    Confidence is an adapter estimate, not a calibrated probability. A retry is
    deliberately conservative: uncertain transcriptions must not blame a pupil.
    """
    if not isfinite(minimum_confidence) or not 0 <= minimum_confidence <= 1:
        raise ValueError("minimum_confidence must be between 0 and 1")
    if not reference.notes:
        raise ValueError("reference exercise must contain notes")
    if not performed.notes:
        return ExerciseResult(ExerciseStatus.RETRY, "No notes detected; check the input and try again.")
    if any(not isfinite(note.confidence) or not minimum_confidence <= note.confidence <= 1 for note in performed.notes):
        return ExerciseResult(ExerciseStatus.RETRY, "Detection is uncertain; check the input and try again.")

    alignment = align_performance(reference, performed)
    observations = observations_from_alignment(alignment)
    recommendations = recommendations_from_observations(observations)
    session = create_practice_session(
        recommendations, melody_id=reference.melody_id, performance_id=performed.melody_id
    )
    return ExerciseResult(ExerciseStatus.READY, "Selected exercise analyzed.", alignment, observations, session)
