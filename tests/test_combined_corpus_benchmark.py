import unittest

from app.evaluation.combined_corpus_benchmark import (
    combined_corpus_benchmark_result_to_dict,
    run_combined_corpus_benchmark,
)
from app.sources.fixtures import FixtureMelodySource
from app.sources.mutopia import ingest_mutopia_allowlist
from tests.test_mutopia_ingestion import FakeRemoteAdapter


class CombinedCorpusBenchmarkTest(unittest.TestCase):
    def test_combined_corpus_benchmark_includes_mutopia_candidate_source(self) -> None:
        fixtures = FixtureMelodySource().load()
        mutopia = list(ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter()))

        result = run_combined_corpus_benchmark(
            query_melodies=fixtures[:2],
            candidate_melodies=[*fixtures, *mutopia],
            variations_per_melody=1,
        )

        self.assertEqual(result.query_count, 2)
        self.assertEqual(result.candidate_sources["fixture"], 30)
        self.assertEqual(result.candidate_sources["mutopia"], 1)
        self.assertGreaterEqual(result.top5_accuracy, 0.5)

    def test_combined_corpus_benchmark_exports_json_shape(self) -> None:
        fixtures = FixtureMelodySource().load()
        result = run_combined_corpus_benchmark(
            query_melodies=fixtures[:1],
            candidate_melodies=fixtures[:3],
            variations_per_melody=1,
        )

        payload = combined_corpus_benchmark_result_to_dict(result)

        self.assertEqual(payload["query_count"], 1)
        self.assertEqual(payload["candidate_count"], 3)
        self.assertIn("candidate_sources", payload)
        self.assertIn("top5_accuracy", payload)


if __name__ == "__main__":
    unittest.main()
