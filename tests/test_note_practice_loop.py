import unittest

from app.api.models import IdentifyNotesRequest, NoteInput
from app.api.note_practice_loop import NotePracticeLoopStatus, run_note_practice_loop
from app.evaluation.mutation import mutate_melody
from app.sources.fixtures import FixtureMelodySource


class NotePracticeLoopTest(unittest.TestCase):
    def test_clear_note_loop_returns_practice_session(self) -> None:
        melodies = FixtureMelodySource().load()
        performed_pitches = list(melodies[0].pitches)
        performed_pitches[2] += 1
        request = IdentifyNotesRequest(
            query_id="loop-clear",
            notes=tuple(NoteInput(pitch=pitch) for pitch in performed_pitches),
        )

        result = run_note_practice_loop(request, melodies=melodies)

        self.assertEqual(result.status, NotePracticeLoopStatus.READY)
        self.assertIsNotNone(result.practice_session)
        self.assertEqual(result.practice_session.melody_id, melodies[0].melody_id)
        self.assertTrue(result.observations)
        self.assertTrue(result.practice_session.items)

    def test_ambiguous_note_loop_stops_for_confirmation(self) -> None:
        melodies = FixtureMelodySource().load()
        query = mutate_melody(melodies[20], "missing_note", seed=2002)
        request = IdentifyNotesRequest(
            query_id="loop-ambiguous",
            notes=tuple(NoteInput(pitch=note.pitch, duration=note.duration) for note in query.notes),
        )

        result = run_note_practice_loop(request, melodies=melodies)

        self.assertEqual(result.status, NotePracticeLoopStatus.NEEDS_CONFIRMATION)
        self.assertIsNone(result.practice_session)
        self.assertEqual(result.observations, ())
        self.assertTrue(result.identify_response.needs_confirmation)


if __name__ == "__main__":
    unittest.main()

