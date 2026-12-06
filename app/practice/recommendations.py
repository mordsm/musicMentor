"""Rule-based Practice Coach recommendations from learning observations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.learning.observations import LearningObservation, LearningProblemType


class PracticeMode(StrEnum):
    SLOW_NOTES = "slow_notes"
    PHRASE_CLEANUP = "phrase_cleanup"
    RHYTHM_ONLY = "rhythm_only"


@dataclass(frozen=True)
class PracticeRecommendation:
    mode: PracticeMode
    target: str
    priority: float
    instruction: str
    reason: str
    source_problem_type: LearningProblemType


def recommendations_from_observations(
    observations: tuple[LearningObservation, ...],
    *,
    limit: int = 3,
) -> tuple[PracticeRecommendation, ...]:
    recommendations = [_recommendation_from_observation(observation) for observation in observations]
    recommendations.sort(key=lambda recommendation: recommendation.priority, reverse=True)
    return tuple(recommendations[:limit])


def _recommendation_from_observation(observation: LearningObservation) -> PracticeRecommendation:
    if observation.problem_type == LearningProblemType.PITCH_ERROR:
        pitch_delta = observation.details.get("pitch_delta")
        return PracticeRecommendation(
            mode=PracticeMode.SLOW_NOTES,
            target=observation.location,
            priority=_priority(observation.severity, 0.75),
            instruction=f"Practice {observation.location} slowly and check the target pitch before moving on.",
            reason=f"Pitch was off by {pitch_delta} semitone(s).",
            source_problem_type=observation.problem_type,
        )

    if observation.problem_type == LearningProblemType.TIMING_DEVIATION:
        timing_delta = observation.details.get("timing_delta")
        return PracticeRecommendation(
            mode=PracticeMode.RHYTHM_ONLY,
            target=observation.location,
            priority=_priority(observation.severity, 0.7),
            instruction=f"Clap or tap {observation.location} before replaying it on the instrument.",
            reason=f"Timing differed by {timing_delta} second(s).",
            source_problem_type=observation.problem_type,
        )

    if observation.problem_type == LearningProblemType.MISSING_NOTE:
        return PracticeRecommendation(
            mode=PracticeMode.PHRASE_CLEANUP,
            target=observation.location,
            priority=_priority(observation.severity, 0.65),
            instruction=f"Loop the short phrase around {observation.location} and make sure the missing note is included.",
            reason="A reference note was skipped.",
            source_problem_type=observation.problem_type,
        )

    return PracticeRecommendation(
        mode=PracticeMode.PHRASE_CLEANUP,
        target=observation.location,
        priority=_priority(observation.severity, 0.55),
        instruction=f"Replay the phrase around {observation.location} without adding extra notes.",
        reason="An extra note was played.",
        source_problem_type=observation.problem_type,
    )


def _priority(severity: float, weight: float) -> float:
    return round(max(0.0, min(1.0, severity * weight)), 4)
