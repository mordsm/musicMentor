import unittest

from app.learning import LearningProblemType, observations_from_alignment
from app.melody.models import Melody
from app.performance import align_performance


class LearningObservationsTest(unittest.TestCase):
    def test_alignment_errors_become_learning_observations(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62, 64, 65))
        performed = Melody.from_pitches("perf", "Performed", (60, 63, 65, 67))

        observations = observations_from_alignment(align_performance(reference, performed))
        problem_types = tuple(observation.problem_type for observation in observations)

        self.assertIn(LearningProblemType.PITCH_ERROR, problem_types)
        self.assertIn(LearningProblemType.MISSING_NOTE, problem_types)
        self.assertIn(LearningProblemType.EXTRA_NOTE, problem_types)
        self.assertTrue(all(observation.melody_id == "ref" for observation in observations))
        self.assertTrue(all(observation.performance_id == "perf" for observation in observations))

    def test_timing_deviation_becomes_learning_observation(self) -> None:
        reference = Melody.from_pitches("ref", "Reference", (60, 62), durations=(1.0, 1.0))
        performed = Melody.from_pitches("perf", "Performed", (60, 62), durations=(1.0, 1.35))

        observations = observations_from_alignment(align_performance(reference, performed))
        timing_observations = [
            observation
            for observation in observations
            if observation.problem_type == LearningProblemType.TIMING_DEVIATION
        ]

        self.assertEqual(len(timing_observations), 1)
        self.assertEqual(timing_observations[0].location, "note_2")
        self.assertEqual(timing_observations[0].details["timing_delta"], 0.35)


if __name__ == "__main__":
    unittest.main()

