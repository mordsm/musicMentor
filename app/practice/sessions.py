"""Practice session model built from Practice Coach recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from app.practice.recommendations import PracticeRecommendation


@dataclass(frozen=True)
class PracticeSessionItem:
    item_id: str
    order: int
    recommendation: PracticeRecommendation
    success_goal: str


@dataclass(frozen=True)
class PracticeSession:
    session_id: str
    melody_id: str
    performance_id: str
    items: tuple[PracticeSessionItem, ...]


def create_practice_session(
    recommendations: tuple[PracticeRecommendation, ...],
    *,
    melody_id: str,
    performance_id: str,
    session_id: str | None = None,
) -> PracticeSession:
    items = tuple(
        PracticeSessionItem(
            item_id=f"item_{index + 1}",
            order=index + 1,
            recommendation=recommendation,
            success_goal=_success_goal(recommendation),
        )
        for index, recommendation in enumerate(recommendations)
    )
    return PracticeSession(
        session_id=session_id or str(uuid4()),
        melody_id=melody_id,
        performance_id=performance_id,
        items=items,
    )


def _success_goal(recommendation: PracticeRecommendation) -> str:
    return f"Play {recommendation.target} correctly three times in a row."

