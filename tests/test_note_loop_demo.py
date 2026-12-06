import json
import unittest

from app.api.note_practice_loop import run_note_practice_loop
from app.api.note_practice_loop import note_practice_loop_result_to_dict
from app.sources.fixtures import FixtureMelodySource
from tools.note_loop_demo import build_request, format_note_loop_result


class NoteLoopDemoTest(unittest.TestCase):
    def test_build_request_can_shift_one_note(self) -> None:
        request = build_request("fixture_001", wrong_index=3, pitch_shift=2)
        pitches = tuple(note.pitch for note in request.notes)

        self.assertEqual(pitches[2], 66)

    def test_build_request_rejects_unknown_melody(self) -> None:
        with self.assertRaises(ValueError):
            build_request("missing")

    def test_format_note_loop_result_includes_session_items(self) -> None:
        melodies = FixtureMelodySource().load()
        result = run_note_practice_loop(build_request("fixture_001", wrong_index=3), melodies=melodies)

        report = format_note_loop_result(result)

        self.assertIn("status=ready", report)
        self.assertIn("top_match=fixture_001", report)
        self.assertIn("practice_session=", report)
        self.assertIn("mode=slow_notes", report)

    def test_note_loop_result_to_dict_includes_machine_readable_session(self) -> None:
        melodies = FixtureMelodySource().load()
        result = run_note_practice_loop(build_request("fixture_001", wrong_index=3), melodies=melodies)

        payload = note_practice_loop_result_to_dict(result)

        self.assertEqual(payload["status"], "ready")
        self.assertEqual(payload["identify"]["matches"][0]["melody_id"], "fixture_001")
        self.assertEqual(payload["observations"][0]["problem_type"], "pitch_error")
        self.assertEqual(payload["practice_session"]["items"][0]["recommendation"]["mode"], "slow_notes")
        json.dumps(payload)


if __name__ == "__main__":
    unittest.main()
