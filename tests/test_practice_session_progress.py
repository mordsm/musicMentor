import unittest

from app.learning import observations_from_alignment
from app.melody.models import Melody
from app.performance import align_performance
from app.practice import create_practice_session, recommendations_from_observations
from app.progress import (
    InMemoryProgressEventStore,
    PracticeCompletionEvent,
    format_progress_report,
    summarize_progress_by_melody,
)


class PracticeSessionProgressTest(unittest.TestCase):
    def test_recommendations_become_ordered_practice_session(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62, 64, 65))
        performed = Melody.from_pitches("perf", "Performed", (60, 63, 65, 67))
        observations = observations_from_alignment(align_performance(reference, performed))
        recommendations = recommendations_from_observations(observations, limit=3)

        session = create_practice_session(
            recommendations,
            melody_id="ref",
            performance_id="perf",
            session_id="session_1",
        )

        self.assertEqual(session.session_id, "session_1")
        self.assertEqual(session.melody_id, "ref")
        self.assertEqual(tuple(item.order for item in session.items), (1, 2, 3))
        self.assertTrue(all(item.success_goal for item in session.items))

    def test_progress_store_records_completed_practice_item(self) -> None:
        store = InMemoryProgressEventStore()
        event = PracticeCompletionEvent(
            session_id="session_1",
            item_id="item_1",
            melody_id="ref",
            performance_id="perf",
            completed=True,
            attempts=3,
        )

        store.record(event)

        events = store.list_events()
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0].was_successful)

    def test_progress_store_rejects_negative_attempts(self) -> None:
        store = InMemoryProgressEventStore()
        event = PracticeCompletionEvent(
            session_id="session_1",
            item_id="item_1",
            melody_id="ref",
            performance_id="perf",
            completed=False,
            attempts=-1,
        )

        with self.assertRaises(ValueError):
            store.record(event)

    def test_progress_summary_aggregates_by_melody(self) -> None:
        events = (
            PracticeCompletionEvent(
                session_id="session_1",
                item_id="item_1",
                melody_id="melody_a",
                performance_id="perf_1",
                completed=True,
                attempts=3,
            ),
            PracticeCompletionEvent(
                session_id="session_1",
                item_id="item_2",
                melody_id="melody_a",
                performance_id="perf_1",
                completed=False,
                attempts=2,
            ),
            PracticeCompletionEvent(
                session_id="session_2",
                item_id="item_1",
                melody_id="melody_b",
                performance_id="perf_2",
                completed=True,
                attempts=1,
            ),
        )

        summaries = summarize_progress_by_melody(events)

        self.assertEqual(tuple(summary.melody_id for summary in summaries), ("melody_a", "melody_b"))
        self.assertEqual(summaries[0].event_count, 2)
        self.assertEqual(summaries[0].completed_count, 1)
        self.assertEqual(summaries[0].total_attempts, 5)
        self.assertEqual(summaries[0].success_rate, 0.5)
        self.assertEqual(summaries[1].success_rate, 1.0)

    def test_progress_summary_handles_empty_events(self) -> None:
        self.assertEqual(summarize_progress_by_melody(()), ())

    def test_progress_report_formats_summary_table(self) -> None:
        summaries = summarize_progress_by_melody(
            (
                PracticeCompletionEvent(
                    session_id="session_1",
                    item_id="item_1",
                    melody_id="melody_a",
                    performance_id="perf_1",
                    completed=True,
                    attempts=3,
                ),
            )
        )

        report = format_progress_report(summaries)

        self.assertIn("melody_id event_count completed_count total_attempts success_rate", report)
        self.assertIn("melody_a 1 1 3 1.0000", report)

    def test_progress_report_handles_empty_summary(self) -> None:
        self.assertEqual(format_progress_report(()), "No progress events found.")


if __name__ == "__main__":
    unittest.main()
