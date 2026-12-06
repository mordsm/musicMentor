import unittest

from app.api.identify_notes import identify_notes
from app.api.models import IdentifyNotesRequest, NoteInput
from app.evaluation.mutation import mutate_melody
from app.practice import PracticeReadinessAction, decide_practice_readiness
from app.recognition.telemetry import InMemorySearchTelemetryStore, SearchConfirmationEvent
from app.sources.fixtures import FixtureMelodySource


class PracticeReadinessTest(unittest.TestCase):
    def test_clear_identification_can_proceed_to_analysis(self) -> None:
        melodies = FixtureMelodySource().load()
        response = identify_notes(
            IdentifyNotesRequest(
                query_id="clear-query",
                notes=tuple(NoteInput(pitch=pitch) for pitch in melodies[0].pitches),
            ),
            melodies=melodies,
        )

        decision = decide_practice_readiness(response)

        self.assertEqual(decision.action, PracticeReadinessAction.ANALYZE_PERFORMANCE)
        self.assertEqual(decision.selected_match.melody_id, melodies[0].melody_id)
        self.assertEqual(decision.confirmation_options, ())

    def test_ambiguous_identification_requests_confirmation(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[3], "partial_sequence", seed=301)
        response = identify_notes(
            IdentifyNotesRequest(
                query_id="ambiguous-query",
                notes=tuple(NoteInput(pitch=note.pitch, duration=note.duration) for note in query.notes),
            ),
            melodies=melodies,
        )

        decision = decide_practice_readiness(response)

        self.assertEqual(decision.action, PracticeReadinessAction.CONFIRM_MELODY)
        self.assertIsNone(decision.selected_match)
        self.assertGreaterEqual(len(decision.confirmation_options), 2)

    def test_confirmation_telemetry_records_selected_candidate(self) -> None:
        store = InMemorySearchTelemetryStore()
        event = SearchConfirmationEvent(
            query_id="ambiguous-query",
            selected_melody_id="fixture_004",
            candidate_melody_ids=("fixture_002", "fixture_004"),
        )

        store.record_confirmation(event)

        events = store.list_events()
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0].was_ambiguous)

    def test_confirmation_telemetry_rejects_non_candidate_selection(self) -> None:
        store = InMemorySearchTelemetryStore()
        event = SearchConfirmationEvent(
            query_id="ambiguous-query",
            selected_melody_id="fixture_999",
            candidate_melody_ids=("fixture_002", "fixture_004"),
        )

        with self.assertRaises(ValueError):
            store.record_confirmation(event)


if __name__ == "__main__":
    unittest.main()

