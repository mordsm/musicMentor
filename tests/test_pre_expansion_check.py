from argparse import Namespace
import unittest

from tools.pre_expansion_check import CheckRun, _gate_record, build_pre_expansion_commands


class PreExpansionCheckTest(unittest.TestCase):
    def test_pre_expansion_bundle_includes_required_checks(self) -> None:
        commands = build_pre_expansion_commands(
            manifest="manifest.json",
            benchmark="benchmark.json",
            top5_accuracy=0.99,
            max_mean_latency_ms=100.0,
            max_top1_misses=0,
            include_combined_benchmark=False,
            allow_insecure_tls=False,
        )

        self.assertEqual(
            [command.name for command in commands],
            ["unit_tests", "compileall", "manifest", "policy", "benchmark_gate"],
        )
        self.assertIn("manifest.json", commands[2].args)
        self.assertIn("benchmark.json", commands[4].args)

    def test_pre_expansion_bundle_can_include_combined_benchmark(self) -> None:
        commands = build_pre_expansion_commands(
            manifest="manifest.json",
            benchmark="benchmark.json",
            top5_accuracy=0.99,
            max_mean_latency_ms=100.0,
            max_top1_misses=0,
            include_combined_benchmark=True,
            allow_insecure_tls=True,
        )

        self.assertEqual(commands[-1].name, "combined_benchmark")
        self.assertIn("--allow-insecure-tls", commands[-1].args)

    def test_gate_record_exports_auditable_shape(self) -> None:
        commands = build_pre_expansion_commands(
            manifest="manifest.json",
            benchmark="benchmark.json",
            top5_accuracy=0.99,
            max_mean_latency_ms=100.0,
            max_top1_misses=0,
            include_combined_benchmark=False,
            allow_insecure_tls=False,
        )

        record = _gate_record(
            Namespace(
                manifest="manifest.json",
                benchmark="benchmark.json",
                top5_accuracy=0.99,
                max_mean_latency_ms=100.0,
                max_top1_misses=0,
                include_combined_benchmark=False,
            ),
            commands,
            (CheckRun("unit_tests", 0),),
            passed=True,
        )

        self.assertEqual(record["gate_id"], "reviewed25_to_reviewed100")
        self.assertTrue(record["passed"])
        self.assertEqual(record["thresholds"]["max_mean_latency_ms"], 100.0)
        self.assertEqual(record["runs"][0]["name"], "unit_tests")


if __name__ == "__main__":
    unittest.main()
