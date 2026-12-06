import unittest

from app.melody.models import Melody
from app.recognition.matching.simple import (
    SimpleMelodyMatcher,
    best_partial_sequence_start,
    contains_subsequence,
    max_partial_sequence_score,
    subsequence_start,
)


class MatchingFastPathTest(unittest.TestCase):
    def test_subsequence_start_finds_exact_window(self) -> None:
        candidate = (60, 62, 64, 65, 67, 69)
        query = (64, 65, 67)

        self.assertTrue(contains_subsequence(candidate, query))
        self.assertEqual(subsequence_start(candidate, query), 2)
        self.assertEqual(best_partial_sequence_start(query, candidate), 2)

    def test_exact_window_scores_one(self) -> None:
        score = max_partial_sequence_score((64, 65, 67), (60, 62, 64, 65, 67, 69))

        self.assertEqual(score, 1.0)

    def test_missing_window_falls_back_to_fuzzy_score(self) -> None:
        score = max_partial_sequence_score((64, 66, 67), (60, 62, 64, 65, 67, 69))

        self.assertGreater(score, 0.0)
        self.assertLess(score, 1.0)

    def test_partial_phrase_inside_longer_tune_scores_strongly(self) -> None:
        query = Melody.from_pitches("query", "query", (64, 65, 67, 69, 71, 72, 74, 76))
        candidate = Melody.from_pitches(
            "candidate",
            "candidate",
            (55, 57, 59, 60, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79),
        )

        score = SimpleMelodyMatcher().compare(query, candidate)

        self.assertEqual(score.interval_score, 1.0)
        self.assertEqual(score.contour_score, 1.0)
        self.assertGreaterEqual(score.overall, 0.8)

    def test_octave_noisy_guitar_fragment_keeps_spanish_romance_ahead(self) -> None:
        played = Melody.from_pitches(
            "played",
            "played",
            (
                59,
                58,
                59,
                55,
                59,
                45,
                45,
                40,
                45,
                45,
                45,
                52,
                51,
                51,
                51,
                52,
                63,
                52,
                51,
                52,
                59,
                55,
                56,
                58,
                58,
                55,
                55,
                59,
                56,
                56,
                47,
                57,
                47,
                57,
                47,
                47,
                47,
            ),
        )
        spanish_romance = Melody.from_pitches(
            "spanish",
            "Spanish Romance",
            (71, 40, 59, 55, 71, 59, 55, 71, 59, 55, 71, 40, 59, 55, 69, 59, 55, 67),
        )
        wrong_match = Melody.from_pitches(
            "wrong",
            "Wrong D major arpeggio",
            (66, 67, 69, 69, 66, 62, 66, 62, 69, 66, 62, 66, 69, 69, 66, 62, 66, 62),
        )
        matcher = SimpleMelodyMatcher()

        spanish_score = matcher.compare(played, spanish_romance)
        wrong_score = matcher.compare(played, wrong_match)

        self.assertGreater(spanish_score.pitch_class_score, wrong_score.pitch_class_score)
        self.assertGreater(spanish_score.overall, wrong_score.overall)


if __name__ == "__main__":
    unittest.main()
