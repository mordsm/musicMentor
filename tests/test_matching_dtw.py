import unittest

from app.recognition.matching.dtw import dtw_similarity, dtw_distance, DtwMelodyMatcher
from app.melody.models import Melody, NoteEvent


class DtwTest(unittest.TestCase):
    def test_dtw_identical_sequences(self):
        a = (0, 2, 2, -1)
        b = (0, 2, 2, -1)
        self.assertAlmostEqual(dtw_distance(a, b), 0.0)
        self.assertAlmostEqual(dtw_similarity(a, b), 1.0)

    def test_dtw_shifted_similarity_less_than_one(self):
        a = (0, 2, 2, -1)
        b = (2, 2, -1)
        self.assertLess(dtw_similarity(a, b), 1.0)

    def test_dtw_matcher_produces_score(self):
        # Build simple melodies from pitches
        m1 = Melody.from_pitches("m1", "m1", (60, 62, 64, 63))
        m2 = Melody.from_pitches("m2", "m2", (60, 62, 64, 63))
        matcher = DtwMelodyMatcher()
        score = matcher.compare(m1, m2)
        self.assertEqual(score.overall, 1.0)


if __name__ == "__main__":
    unittest.main()
