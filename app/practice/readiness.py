"""Practice Coach readiness decisions after melody identification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.api.models import IdentifyMatch, IdentifyNotesResponse


class PracticeReadinessAction(StrEnum):
    CONFIRM_MELODY = "confirm_melody"
    ANALYZE_PERFORMANCE = "analyze_performance"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class PracticeReadinessDecision:
    action: PracticeReadinessAction
    selected_match: IdentifyMatch | None
    confirmation_options: tuple[IdentifyMatch, ...]
    reason: str


def decide_practice_readiness(response: IdentifyNotesResponse) -> PracticeReadinessDecision:
    """Decide whether MusicMentor can proceed to performance feedback."""

    if not response.matches:
        return PracticeReadinessDecision(
            action=PracticeReadinessAction.NO_MATCH,
            selected_match=None,
            confirmation_options=(),
            reason="No melody candidates were found.",
        )

    if response.needs_confirmation:
        return PracticeReadinessDecision(
            action=PracticeReadinessAction.CONFIRM_MELODY,
            selected_match=None,
            confirmation_options=response.ambiguity_group,
            reason="Multiple melody candidates are equally plausible.",
        )

    return PracticeReadinessDecision(
        action=PracticeReadinessAction.ANALYZE_PERFORMANCE,
        selected_match=response.matches[0],
        confirmation_options=(),
        reason="A single best melody candidate is available.",
    )

