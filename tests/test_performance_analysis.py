import unittest

from app.api.identify_notes import identify_notes
from app.api.models import IdentifyNotesRequest, NoteInput
from app.evaluation.mutation import mutate_melody
from app.melody.models import Melody
from app.performance import AlignmentEventType, PerformanceAnalysisStatus, align_performance, prepare_performance_analysis
from app.practice import decide_practice_readiness
from app.sources.fixtures import FixtureMelodySource


class PerformanceAnalysisGateTest(unittest.TestCase):
    def test_clear_match_is_ready_for_performance_analysis(self) -> None:
        melodies = FixtureMelodySource().load()
        response = identify_notes(
            IdentifyNotesRequest(
                query_id="clear-query",
                notes=tuple(NoteInput(pitch=pitch) for pitch in melodies[0].pitches),
            ),
            melodies=melodies,
        )

        gate = prepare_performance_analysis(decide_practice_readiness(response))

        self.assertEqual(gate.status, PerformanceAnalysisStatus.READY)
        self.assertEqual(gate.melody_id, melodies[0].melody_id)

    def test_ambiguous_match_blocks_performance_analysis(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[3], "partial_sequence", seed=301)
        response = identify_notes(
            IdentifyNotesRequest(
                query_id="ambiguous-query",
                notes=tuple(NoteInput(pitch=note.pitch, duration=note.duration) for note in query.notes),
            ),
            melodies=melodies,
        )

        gate = prepare_performance_analysis(decide_practice_readiness(response))

        self.assertEqual(gate.status, PerformanceAnalysisStatus.NEEDS_MELODY_CONFIRMATION)
        self.assertIsNone(gate.melody_id)

    def test_alignment_counts_correct_wrong_missing_and_extra_notes(self) -> None:
        reference = Melody.from_pitches(
            "ref",
            "Reference",
            (60, 62, 64, 65),
        )
        performed = Melody.from_pitches(
            "perf",
            "Performed",
            (60, 63, 65, 67),
        )

        alignment = align_performance(reference, performed)

        self.assertEqual(alignment.correct_count, 2)
        self.assertEqual(alignment.wrong_count, 1)
        self.assertEqual(alignment.missing_count, 1)
        self.assertEqual(alignment.extra_count, 1)
        self.assertEqual(
            tuple(event.event_type for event in alignment.events),
            (
                AlignmentEventType.CORRECT,
                AlignmentEventType.MISSING,
                AlignmentEventType.WRONG,
                AlignmentEventType.CORRECT,
                AlignmentEventType.EXTRA,
            ),
        )

    def test_alignment_reports_pitch_and_timing_delta_for_wrong_note(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62), durations=(1.0, 1.0))
        performed = Melody.from_pitches("perf", "Performed", (60, 63), durations=(1.0, 1.5))

        alignment = align_performance(reference, performed)
        wrong_event = next(event for event in alignment.events if event.event_type == AlignmentEventType.WRONG)

        self.assertEqual(wrong_event.pitch_delta, 1)
        self.assertEqual(wrong_event.timing_delta, 0.5)


if __name__ == "__main__":
    unittest.main()
