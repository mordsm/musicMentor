import unittest

from app.melody.models import Melody
from app.recognition.retrieval.enhanced import EnhancedCandidateRetriever


class EnhancedCandidateRetrieverTest(unittest.TestCase):
    def test_exact_query_window_in_long_candidate_is_not_penalized_by_candidate_length(self) -> None:
        query = Melody.from_pitches("query", "query", (60, 62, 64, 65, 67, 69))
        long_match = Melody.from_pitches(
            "long-match",
            "long match",
            tuple(range(40, 80)) + query.pitches + tuple(range(80, 120)),
        )
        partial_short = Melody.from_pitches("partial-short", "partial short", (60, 62, 64, 70, 71, 72))

        results = EnhancedCandidateRetriever([partial_short, long_match]).retrieve(query, limit=2)

        self.assertEqual(results[0].melody_id, "long-match")

    def test_exact_pitch_window_returns_exact_matches_only(self) -> None:
        query = Melody.from_pitches("query", "query", (60, 62, 64, 65, 67, 69, 71, 72))
        long_match = Melody.from_pitches("long-match", "long match", tuple(range(40, 70)) + query.pitches)
        unrelated = Melody.from_pitches("unrelated", "unrelated", tuple(range(72, 100)))

        results = EnhancedCandidateRetriever([unrelated, long_match]).retrieve(query, limit=20)

        self.assertEqual([melody.melody_id for melody in results], ["long-match"])


if __name__ == "__main__":
    unittest.main()
