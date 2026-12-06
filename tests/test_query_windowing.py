import unittest

from app.api.query_windowing import search_with_adaptive_query_window
from app.melody.models import Melody
from app.recognition.orchestration.search import SearchResult


class FakeOrchestrator:
    def __init__(self, first: SearchResult, second: SearchResult | None = None) -> None:
        self.calls = 0
        self.first = first
        self.second = second or first

    def search(self, query: Melody, *, candidate_limit: int = 20, result_limit: int = 5) -> SearchResult:
        self.calls += 1
        return self.first if self.calls == 1 else self.second


def search_result(*, ambiguous: bool, has_matches: bool = True) -> SearchResult:
    return SearchResult(
        matches=[object()] if has_matches else [],
        retrieved_count=1 if has_matches else 0,
        latency_ms=1.0,
        is_ambiguous=ambiguous,
        ambiguity_group=[object(), object()] if ambiguous else [],
    )


class QueryWindowingTest(unittest.TestCase):
    def test_short_query_uses_full_query(self) -> None:
        query = Melody.from_pitches("q", "query", tuple(range(60, 70)))
        orchestrator = FakeOrchestrator(search_result(ambiguous=False))

        result = search_with_adaptive_query_window(orchestrator, query)

        self.assertEqual(result.strategy, "full_query")
        self.assertEqual(orchestrator.calls, 1)

    def test_long_unambiguous_query_uses_window(self) -> None:
        query = Melody.from_pitches("q", "query", tuple(range(60, 120)))
        orchestrator = FakeOrchestrator(search_result(ambiguous=False))

        result = search_with_adaptive_query_window(orchestrator, query, max_window_notes=24)

        self.assertEqual(result.strategy, "query_window")
        self.assertFalse(result.fallback_used)
        self.assertEqual(len(result.searched_query.notes), 24)

    def test_long_ambiguous_window_falls_back_to_full_query(self) -> None:
        query = Melody.from_pitches("q", "query", tuple(range(60, 120)))
        orchestrator = FakeOrchestrator(search_result(ambiguous=True), search_result(ambiguous=False))

        result = search_with_adaptive_query_window(orchestrator, query, max_window_notes=24)

        self.assertEqual(result.strategy, "full_query_fallback")
        self.assertTrue(result.fallback_used)
        self.assertEqual(orchestrator.calls, 2)
        self.assertEqual(result.searched_query.melody_id, "q")


if __name__ == "__main__":
    unittest.main()
