import random
import unittest

from app.evaluation.audio_transcription_benchmark import (
    audio_transcription_benchmark_result_to_dict,
    midi_to_frequency,
    run_audio_transcription_benchmark,
    synthetic_f0_track_from_melody,
)
from app.evaluation.guitar_corpus_benchmark import run_guitar_corpus_benchmark
from app.melody.models import Melody
from app.sources.fixtures import FixtureMelodySource
from app.transcription.librosa_transcriber import notes_from_f0_track


class AudioTranscriptionBenchmarkTest(unittest.TestCase):
    def test_midi_to_frequency_uses_a4_reference(self) -> None:
        self.assertAlmostEqual(midi_to_frequency(69), 440.0)

    def test_synthetic_f0_track_round_trips_to_expected_pitches(self) -> None:
        melody = Melody.from_pitches(
            melody_id="round-trip",
            title="Round Trip",
            pitches=(60, 62, 64),
        )
        f0, voiced, confidence = synthetic_f0_track_from_melody(
            melody,
            frame_rate=100,
            note_duration=0.2,
            frequency_jitter_cents=0.0,
            silence_frames_between_notes=1,
            rng=random.Random(7),
        )

        notes = notes_from_f0_track(
            f0,
            voiced,
            confidence,
            sample_rate=100,
            hop_length=1,
            min_note_duration=0.05,
            min_confidence=0.2,
        )

        self.assertEqual(tuple(note.pitch for note in notes), melody.pitches)

    def test_audio_transcription_benchmark_reaches_clean_synthetic_baseline(self) -> None:
        melodies = FixtureMelodySource().load()[:3]

        result = run_audio_transcription_benchmark(melodies, frequency_jitter_cents=0.0)

        self.assertEqual(result.melody_count, 3)
        self.assertEqual(result.pitch_accuracy, 1.0)
        self.assertEqual(result.note_count_accuracy, 1.0)
        self.assertEqual(result.failures, ())

    def test_audio_transcription_benchmark_exports_json_shape(self) -> None:
        result = run_audio_transcription_benchmark(FixtureMelodySource().load()[:1], frequency_jitter_cents=0.0)
        payload = audio_transcription_benchmark_result_to_dict(result)

        self.assertEqual(payload["melody_count"], 1)
        self.assertIn("pitch_accuracy", payload)
        self.assertIn("note_count_accuracy", payload)
        self.assertIsInstance(payload["failures"], list)

    def test_spanish_romance_benchmark_reaches_a_real_guitar_piece(self) -> None:
        result = run_guitar_corpus_benchmark()

        self.assertEqual(result["reference_title"], "Spanish Romance")
        self.assertTrue(result["top_match_title"])
        self.assertIn(result["match_quality"], {"matched_confidently", "matched_but_weak", "not_found"})


if __name__ == "__main__":
    unittest.main()
