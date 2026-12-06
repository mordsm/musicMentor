import unittest

from app.evaluation.query_windows import melody_query_window, melody_query_windows
from app.melody.models import Melody


class QueryWindowTest(unittest.TestCase):
    def test_query_window_preserves_reference_metadata(self) -> None:
        melody = Melody.from_pitches("m1", "Long melody", tuple(range(60, 100)))

        window = melody_query_window(melody, max_notes=8, start_index=5)

        self.assertEqual(len(window.notes), 8)
        self.assertEqual(window.metadata["reference_melody_id"], "m1")
        self.assertEqual(window.metadata["mutation_type"], "query_window")
        self.assertEqual(window.metadata["source_start_index"], 5)

    def test_query_windows_spread_across_long_melody(self) -> None:
        melody = Melody.from_pitches("m1", "Long melody", tuple(range(60, 100)))

        windows = melody_query_windows([melody], max_notes=10, windows_per_melody=3)

        self.assertEqual(len(windows), 3)
        self.assertEqual([window.metadata["source_start_index"] for window in windows], [0, 15, 30])

    def test_short_melody_gets_single_window(self) -> None:
        melody = Melody.from_pitches("m1", "Short melody", (60, 62, 64))

        windows = melody_query_windows([melody], max_notes=10, windows_per_melody=3)

        self.assertEqual(len(windows), 1)
        self.assertEqual(len(windows[0].notes), 3)


if __name__ == "__main__":
    unittest.main()
