import unittest

from app.evaluation.gates import BenchmarkGateThresholds, evaluate_benchmark_gates


def benchmark_record(**overrides: object) -> dict[str, object]:
    payload = {
        "query_count": 50,
        "top1_accuracy": 1.0,
        "top5_accuracy": 1.0,
        "mean_rank": 1.0,
        "mean_latency_ms": 49.0,
        "ambiguous_query_count": 0,
        "top1_misses": 0,
    }
    payload.update(overrides)
    return payload


class BenchmarkGatesTest(unittest.TestCase):
    def test_gate_passes_when_accuracy_and_latency_are_inside_thresholds(self) -> None:
        result = evaluate_benchmark_gates(benchmark_record())

        self.assertTrue(result.passed)
        self.assertEqual(result.as_lines(), ("benchmark_gate_passed=true",))

    def test_gate_reports_low_top5_accuracy(self) -> None:
        result = evaluate_benchmark_gates(benchmark_record(top5_accuracy=0.95))

        self.assertFalse(result.passed)
        self.assertEqual(result.issues[0].code, "top5_accuracy_below_minimum")

    def test_gate_reports_high_latency(self) -> None:
        result = evaluate_benchmark_gates(benchmark_record(mean_latency_ms=150.0))

        self.assertFalse(result.passed)
        self.assertEqual(result.issues[0].code, "mean_latency_above_maximum")

    def test_gate_can_limit_top1_misses(self) -> None:
        result = evaluate_benchmark_gates(
            benchmark_record(top1_misses=3),
            thresholds=BenchmarkGateThresholds(max_top1_misses=0),
        )

        self.assertFalse(result.passed)
        self.assertEqual(result.issues[0].code, "top1_misses_above_maximum")


if __name__ == "__main__":
    unittest.main()
