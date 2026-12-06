import unittest

from app.evaluation.mutopia_corpus_benchmark import (
    mutopia_corpus_benchmark_result_to_dict,
    run_mutopia_corpus_benchmark,
)
from app.sources.fixtures import FixtureMelodySource
from app.sources.mutopia import ingest_mutopia_allowlist
from tests.test_mutopia_ingestion import FakeRemoteAdapter


class MutopiaCorpusBenchmarkTest(unittest.TestCase):
    def test_mutopia_corpus_benchmark_uses_mutopia_queries(self) -> None:
        fixtures = FixtureMelodySource().load()
        mutopia = list(ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter()))

        result = run_mutopia_corpus_benchmark(
            query_melodies=mutopia,
            candidate_melodies=[*fixtures, *mutopia],
            variations_per_melody=1,
        )

        self.assertEqual(result.query_count, 1)
        self.assertEqual(result.candidate_sources["fixture"], 30)
        self.assertEqual(result.candidate_sources["mutopia"], 1)
        self.assertGreaterEqual(result.top5_accuracy, 0.5)

    def test_mutopia_corpus_benchmark_exports_query_sources(self) -> None:
        fixtures = FixtureMelodySource().load()
        mutopia = list(ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter()))
        result = run_mutopia_corpus_benchmark(
            query_melodies=mutopia,
            candidate_melodies=[*fixtures[:2], *mutopia],
            variations_per_melody=1,
        )

        payload = mutopia_corpus_benchmark_result_to_dict(result, mutopia)

        self.assertEqual(payload["query_sources"], {"mutopia": 1})
        self.assertEqual(payload["candidate_sources"]["mutopia"], 1)
        self.assertIn("top5_accuracy", payload)

    def test_mutopia_corpus_benchmark_can_use_query_windows(self) -> None:
        fixtures = FixtureMelodySource().load()
        mutopia = list(ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter()))

        result = run_mutopia_corpus_benchmark(
            query_melodies=mutopia,
            candidate_melodies=[*fixtures[:2], *mutopia],
            query_window_notes=3,
            windows_per_melody=2,
        )

        self.assertEqual(result.query_count, 2)
        self.assertGreaterEqual(result.top5_accuracy, 0.5)


if __name__ == "__main__":
    unittest.main()
