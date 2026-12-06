import unittest

from app.learning import LearningProblemType, observations_from_alignment
from app.melody.models import Melody
from app.performance import align_performance
from app.practice import PracticeMode, recommendations_from_observations


class PracticeRecommendationsTest(unittest.TestCase):
    def test_observations_become_practice_recommendations(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62, 64, 65))
        performed = Melody.from_pitches("perf", "Performed", (60, 63, 65, 67))
        observations = observations_from_alignment(align_performance(reference, performed))

        recommendations = recommendations_from_observations(observations, limit=5)
        modes = tuple(recommendation.mode for recommendation in recommendations)

        self.assertIn(PracticeMode.SLOW_NOTES, modes)
        self.assertIn(PracticeMode.PHRASE_CLEANUP, modes)
        self.assertTrue(all(recommendation.instruction for recommendation in recommendations))
        self.assertEqual(
            tuple(sorted((recommendation.priority for recommendation in recommendations), reverse=True)),
            tuple(recommendation.priority for recommendation in recommendations),
        )

    def test_timing_observation_recommends_rhythm_only_practice(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62), durations=(1.0, 1.0))
        performed = Melody.from_pitches("perf", "Performed", (60, 62), durations=(1.0, 1.35))
        observations = observations_from_alignment(align_performance(reference, performed))

        recommendations = recommendations_from_observations(observations)

        self.assertEqual(len(recommendations), 1)
        self.assertEqual(recommendations[0].mode, PracticeMode.RHYTHM_ONLY)
        self.assertEqual(recommendations[0].source_problem_type, LearningProblemType.TIMING_DEVIATION)


if __name__ == "__main__":
    unittest.main()

