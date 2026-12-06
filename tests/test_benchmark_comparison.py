import unittest

from app.evaluation.comparison import compare_benchmark_records


class BenchmarkComparisonTest(unittest.TestCase):
    def test_compare_benchmark_records_reports_metric_deltas(self) -> None:
        before = {
            "top1_accuracy": 0.9,
            "top5_accuracy": 0.98,
            "mean_rank": 1.2,
            "mean_latency_ms": 2.0,
            "ambiguous_query_count": 20,
            "top1_misses": 15,
        }
        after = {
            "top1_accuracy": 0.94,
            "top5_accuracy": 1.0,
            "mean_rank": 1.1,
            "mean_latency_ms": 2.5,
            "ambiguous_query_count": 17,
            "top1_misses": 9,
        }

        comparison = compare_benchmark_records(before, after)
        deltas = {delta.metric: delta.delta for delta in comparison.deltas}

        self.assertEqual(deltas["top1_accuracy"], 0.04)
        self.assertEqual(deltas["top5_accuracy"], 0.02)
        self.assertEqual(deltas["mean_rank"], -0.1)
        self.assertEqual(deltas["ambiguous_query_count"], -3.0)
        self.assertEqual(deltas["top1_misses"], -6.0)
        self.assertIn("top1_accuracy", comparison.as_lines()[0])

    def test_compare_benchmark_records_rejects_missing_metric(self) -> None:
        with self.assertRaises(ValueError):
            compare_benchmark_records({}, {"top1_accuracy": 1.0})


if __name__ == "__main__":
    unittest.main()

