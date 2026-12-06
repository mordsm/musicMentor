import unittest

from app.api.identify_notes import identify_notes
from app.api.models import IdentifyNotesRequest, NoteInput, QueryWindowOptions
from app.evaluation.benchmark import benchmark_result_to_dict, format_failure_report, run_benchmark
from app.evaluation.mutation import mutate_melody
from app.recognition.orchestration.search import SearchOrchestrator
from app.sources.fixtures import FixtureMelodySource


class VerticalSliceTest(unittest.TestCase):
    def test_fixture_source_has_initial_benchmark_size(self) -> None:
        melodies = FixtureMelodySource().load()

        self.assertEqual(len(melodies), 30)
        self.assertTrue(all(melody.intervals for melody in melodies))
        self.assertTrue(all(melody.contour for melody in melodies))

    def test_transposed_query_keeps_reference_in_top_five(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[0], "transposition", seed=1)

        result = SearchOrchestrator(melodies).search(query)

        self.assertIn(melodies[0].melody_id, [match.melody.melody_id for match in result.matches])

    def test_benchmark_reaches_nontrivial_baseline(self) -> None:
        result = run_benchmark()

        self.assertEqual(result.query_count, 150)
        self.assertGreaterEqual(result.top5_accuracy, 0.7)

    def test_failure_report_is_available(self) -> None:
        result = run_benchmark(variations_per_melody=7)
        report = format_failure_report(result, limit=3)

        self.assertIn("top1_misses=", report)
        self.assertLessEqual(report.count("miss query="), 3)

    def test_benchmark_result_can_export_json_shape(self) -> None:
        result = run_benchmark()
        payload = benchmark_result_to_dict(result)

        self.assertEqual(payload["query_count"], 150)
        self.assertIn("top5_accuracy", payload)
        self.assertIn("ambiguous_query_count", payload)
        self.assertIsInstance(payload["failures"], list)

    def test_identify_notes_returns_ranked_matches(self) -> None:
        melodies = FixtureMelodySource().load()
        request = IdentifyNotesRequest(
            query_id="test-query",
            notes=tuple(NoteInput(pitch=pitch) for pitch in melodies[0].pitches),
        )

        response = identify_notes(request, melodies=melodies)

        self.assertEqual(response.query_id, "test-query")
        self.assertEqual(response.matches[0].melody_id, melodies[0].melody_id)
        self.assertEqual(response.matches[0].rank, 1)
        self.assertEqual(response.matches[0].pitch_score, 1.0)
        self.assertEqual(response.matches[0].location_score, 0.0)
        self.assertEqual(response.search_strategy, "full_query")
        self.assertFalse(response.fallback_used)

    def test_partial_query_uses_source_location_hint(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[3], "partial_sequence", seed=301)

        result = SearchOrchestrator(melodies).search(query)
        expected = next(match for match in result.matches if match.melody.melody_id == melodies[3].melody_id)

        self.assertGreater(expected.score.location_score, 0.0)

    def test_ambiguous_match_requests_confirmation(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[3], "partial_sequence", seed=301)
        request = IdentifyNotesRequest(
            query_id="ambiguous-query",
            notes=tuple(NoteInput(pitch=note.pitch, duration=note.duration) for note in query.notes),
        )

        response = identify_notes(request, melodies=melodies)

        self.assertTrue(response.needs_confirmation)
        self.assertGreaterEqual(len(response.ambiguity_group), 2)
        self.assertIn(melodies[3].melody_id, [match.melody_id for match in response.ambiguity_group])

    def test_identify_notes_uses_query_window_for_long_queries(self) -> None:
        melodies = FixtureMelodySource().load()
        long_reference = melodies[0]
        repeated_notes = tuple(
            NoteInput(pitch=note.pitch)
            for _repeat in range(12)
            for note in long_reference.notes
        )

        response = identify_notes(
            IdentifyNotesRequest(
                query_id="long-query",
                notes=repeated_notes,
                query_window=QueryWindowOptions(enabled=True),
            ),
            melodies=[long_reference, *melodies[1:5]],
        )

        self.assertEqual(response.search_strategy, "query_window")
        self.assertFalse(response.fallback_used)
        self.assertEqual(response.window_note_count, 24)
        self.assertEqual(response.window_start_index, 0)
        self.assertEqual(response.matches[0].melody_id, long_reference.melody_id)

    def test_identify_notes_can_disable_query_windowing(self) -> None:
        melodies = FixtureMelodySource().load()
        long_reference = melodies[0]
        repeated_notes = tuple(
            NoteInput(pitch=note.pitch)
            for _repeat in range(12)
            for note in long_reference.notes
        )

        response = identify_notes(
            IdentifyNotesRequest(
                query_id="long-query-full",
                notes=repeated_notes,
                query_window=QueryWindowOptions(enabled=False),
            ),
            melodies=[long_reference, *melodies[1:5]],
        )

        self.assertEqual(response.search_strategy, "full_query")
        self.assertIsNone(response.window_note_count)

    def test_identify_notes_uses_full_query_by_default(self) -> None:
        melodies = FixtureMelodySource().load()
        query = tuple(NoteInput(pitch=pitch) for pitch in melodies[14].pitches * 7)

        response = identify_notes(
            IdentifyNotesRequest(query_id="long-query-default", notes=query),
            melodies=melodies,
        )

        self.assertEqual(response.search_strategy, "full_query")
        self.assertIsNone(response.window_note_count)

    def test_identify_notes_accepts_custom_query_window_size(self) -> None:
        melodies = FixtureMelodySource().load()
        long_reference = melodies[0]
        repeated_notes = tuple(
            NoteInput(pitch=note.pitch)
            for _repeat in range(12)
            for note in long_reference.notes
        )

        response = identify_notes(
            IdentifyNotesRequest(
                query_id="long-query-custom-window",
                notes=repeated_notes,
                query_window=QueryWindowOptions(enabled=True, max_notes=16, min_trigger_notes=32),
            ),
            melodies=[long_reference, *melodies[1:5]],
        )

        self.assertEqual(response.search_strategy, "query_window")
        self.assertEqual(response.window_note_count, 16)


if __name__ == "__main__":
    unittest.main()
