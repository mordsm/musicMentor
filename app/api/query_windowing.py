"""Adaptive query-windowing for long note-identification requests."""

from __future__ import annotations

from dataclasses import dataclass

from app.evaluation.query_windows import melody_query_window
from app.melody.models import Melody
from app.recognition.orchestration.search import SearchOrchestrator, SearchResult


@dataclass(frozen=True)
class WindowedSearchResult:
    result: SearchResult
    searched_query: Melody
    strategy: str
    fallback_used: bool
    window_note_count: int | None
    window_start_index: int | None


def search_with_adaptive_query_window(
    orchestrator: SearchOrchestrator,
    query: Melody,
    *,
    max_window_notes: int = 24,
    min_window_trigger_notes: int = 48,
    candidate_limit: int = 20,
    result_limit: int = 5,
) -> WindowedSearchResult:
    if len(query.notes) < min_window_trigger_notes:
        result = orchestrator.search(query, candidate_limit=candidate_limit, result_limit=result_limit)
        return WindowedSearchResult(
            result=result,
            searched_query=query,
            strategy="full_query",
            fallback_used=False,
            window_note_count=None,
            window_start_index=None,
        )

    window = melody_query_window(query, max_notes=max_window_notes, start_index=0)
    window_result = orchestrator.search(window, candidate_limit=candidate_limit, result_limit=result_limit)
    if window_result.matches and not window_result.is_ambiguous:
        return WindowedSearchResult(
            result=window_result,
            searched_query=window,
            strategy="query_window",
            fallback_used=False,
            window_note_count=len(window.notes),
            window_start_index=int(window.metadata.get("source_start_index", 0)),
        )

    full_result = orchestrator.search(query, candidate_limit=candidate_limit, result_limit=result_limit)
    return WindowedSearchResult(
        result=full_result,
        searched_query=query,
        strategy="full_query_fallback",
        fallback_used=True,
        window_note_count=len(window.notes),
        window_start_index=int(window.metadata.get("source_start_index", 0)),
    )
