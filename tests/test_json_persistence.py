import tempfile
import unittest
from pathlib import Path

from app.evaluation.benchmark import run_benchmark
from app.evaluation.persistence import load_benchmark_record, save_benchmark_result
from app.progress import (
    PracticeCompletionEvent,
    load_progress_events,
    save_progress_events,
    save_progress_summaries,
    summarize_progress_by_melody,
)
from app.progress.persistence import practice_completion_event_to_dict


class JsonPersistenceTest(unittest.TestCase):
    def test_benchmark_result_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            result = run_benchmark()

            save_benchmark_result(path, result)
            payload = load_benchmark_record(path)

        self.assertEqual(payload["query_count"], 150)
        self.assertIn("top5_accuracy", payload)
        self.assertIsInstance(payload["failures"], list)

    def test_progress_events_round_trip(self) -> None:
        event = PracticeCompletionEvent(
            session_id="session_1",
            item_id="item_1",
            melody_id="melody_a",
            performance_id="perf_1",
            completed=True,
            attempts=3,
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "progress_events.json"
            save_progress_events(path, (event,))
            loaded = load_progress_events(path)

        self.assertEqual(len(loaded), 1)
        self.assertEqual(practice_completion_event_to_dict(loaded[0])["session_id"], "session_1")
        self.assertTrue(loaded[0].was_successful)

    def test_progress_summaries_can_be_saved(self) -> None:
        events = (
            PracticeCompletionEvent(
                session_id="session_1",
                item_id="item_1",
                melody_id="melody_a",
                performance_id="perf_1",
                completed=True,
                attempts=3,
            ),
        )
        summaries = summarize_progress_by_melody(events)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "progress_summaries.json"
            save_progress_summaries(path, summaries)
            self.assertTrue(path.exists())

    def test_benchmark_json_can_be_written_with_common_store(self) -> None:
        from app.common import read_json, write_json
        from app.evaluation.benchmark import benchmark_result_to_dict

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark" / "run.json"
            write_json(path, benchmark_result_to_dict(run_benchmark()))
            payload = read_json(path)

        self.assertIsInstance(payload, dict)
        self.assertEqual(payload["query_count"], 150)


if __name__ == "__main__":
    unittest.main()
