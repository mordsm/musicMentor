"""Ranking layer for MelodyMatch."""

from __future__ import annotations

from dataclasses import dataclass

from app.melody.models import Melody
from app.recognition.matching.simple import MatchScore


@dataclass(frozen=True)
class RankedMatch:
    melody: Melody
    score: MatchScore
    rank: int


class WeightedRankingEngine:
    def rank(self, scored_candidates: list[tuple[Melody, MatchScore]], limit: int = 5) -> list[RankedMatch]:
        # Break ties deterministically. Pitch is deliberately only a tie-breaker
        # so transposed-but-correct melodies are not heavily penalized.
        def sort_key(item: tuple[Melody, MatchScore]) -> tuple[float, float, float, float, float, float]:
            melody, score = item
            return (
                score.overall,
                score.location_score,
                score.pitch_score,
                score.alignment_score,
                score.interval_score,
                score.contour_score,
            )

        ordered = sorted(scored_candidates, key=sort_key, reverse=True)
        return [
            RankedMatch(melody=melody, score=score, rank=index + 1)
            for index, (melody, score) in enumerate(ordered[:limit])
        ]
