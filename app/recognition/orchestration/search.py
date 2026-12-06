"""Search orchestration for the MelodyMatch recognition engine."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from app.melody.models import Melody
from app.recognition.matching.simple import SimpleMelodyMatcher
from app.recognition.ranking.weighted import RankedMatch, WeightedRankingEngine
from app.recognition.retrieval.enhanced import EnhancedCandidateRetriever

AMBIGUITY_EPSILON = 0.0001


@dataclass(frozen=True)
class SearchResult:
    matches: list[RankedMatch]
    retrieved_count: int
    latency_ms: float
    is_ambiguous: bool
    ambiguity_group: list[RankedMatch]


class SearchOrchestrator:
    def __init__(
        self,
        melodies: list[Melody],
        *,
        matcher: SimpleMelodyMatcher | None = None,
        retriever: type | None = None,
    ) -> None:
        # Allow injecting a custom retriever factory or instance; default to EnhancedCandidateRetriever.
        self._retriever = retriever(melodies) if retriever is not None else EnhancedCandidateRetriever(melodies)
        # Allow injecting a custom matcher for tuning; default matches previous tuned values.
        self._matcher = matcher or SimpleMelodyMatcher()
        self._ranker = WeightedRankingEngine()

    def search(self, query: Melody, *, candidate_limit: int = 20, result_limit: int = 5) -> SearchResult:
        started = perf_counter()
        candidates = self._retriever.retrieve(query, limit=candidate_limit)
        scored = [(candidate, self._matcher.compare(query, candidate)) for candidate in candidates]
        matches = self._ranker.rank(scored, limit=result_limit)
        if matches and matches[0].score.overall < 0.45 and len(candidates) >= candidate_limit:
            candidates = self._retriever.retrieve(query, limit=max(candidate_limit, 1000))
            scored = [(candidate, self._matcher.compare(query, candidate)) for candidate in candidates]
            matches = self._ranker.rank(scored, limit=result_limit)
        ambiguity_group = find_ambiguity_group(matches)
        latency_ms = (perf_counter() - started) * 1000
        return SearchResult(
            matches=matches,
            retrieved_count=len(candidates),
            latency_ms=round(latency_ms, 3),
            is_ambiguous=len(ambiguity_group) > 1,
            ambiguity_group=ambiguity_group,
        )


def find_ambiguity_group(matches: list[RankedMatch]) -> list[RankedMatch]:
    if not matches:
        return []
    top_key = _ambiguity_key(matches[0])
    return [
        match
        for match in matches
        if all(abs(left - right) <= AMBIGUITY_EPSILON for left, right in zip(_ambiguity_key(match), top_key, strict=True))
    ]


def _ambiguity_key(match: RankedMatch) -> tuple[float, float, float]:
    return (
        match.score.overall,
        match.score.location_score,
        match.score.pitch_score,
    )
