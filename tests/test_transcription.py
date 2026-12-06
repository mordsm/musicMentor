import unittest

from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber, notes_from_f0_track
from app.transcription.simple import SimpleMelodyTranscriber, frequency_to_midi
from app.transcription.strategy import MONOPHONIC_MVP_STRATEGY


class TranscriptionTest(unittest.TestCase):
    def test_frequency_to_midi_middle_c_and_a4(self):
        # A4 = 440 Hz -> MIDI 69
        self.assertEqual(frequency_to_midi(440.0), 69)
        # Middle C (approx 261.6256 Hz) -> MIDI 60
        self.assertEqual(frequency_to_midi(261.6255653005986), 60)

    def test_transcribe_sequence(self):
        transcriber = SimpleMelodyTranscriber()
        seq = [(440.0, 0.5), (493.88, 0.5), (523.25, 1.0)]  # A4, B4, C5
        melody = transcriber.transcribe_from_pitch_sequence(seq)
        pitches = tuple(note.pitch for note in melody.notes)
        self.assertEqual(pitches, (69, 71, 72))

    def test_monophonic_mvp_strategy_is_explicit(self):
        self.assertEqual(MONOPHONIC_MVP_STRATEGY.name, "monophonic-librosa-pyin")
        self.assertEqual(MONOPHONIC_MVP_STRATEGY.primary_library, "librosa")
        self.assertEqual(MONOPHONIC_MVP_STRATEGY.pitch_tracker, "librosa.pyin")
        self.assertIn("monophonic audio only", MONOPHONIC_MVP_STRATEGY.limitations)

    def test_f0_track_segments_into_note_events(self):
        notes = notes_from_f0_track(
            [440.0, 440.0, 493.88, 493.88, None, 523.25, 523.25],
            [True, True, True, True, False, True, True],
            [0.9, 0.8, 0.7, 0.9, 0.0, 0.6, 0.8],
            sample_rate=10,
            hop_length=1,
            min_note_duration=0.1,
            min_confidence=0.2,
        )

        self.assertEqual(tuple(note.pitch for note in notes), (69, 71, 72))
        self.assertEqual(notes[0].start_time, 0.0)
        self.assertEqual(notes[0].duration, 0.2)
        self.assertEqual(notes[0].confidence, 0.85)
        self.assertEqual(notes[2].start_time, 0.5)

    def test_f0_track_ignores_short_segments_and_low_confidence(self):
        notes = notes_from_f0_track(
            [440.0, 493.88, 493.88, 523.25, 523.25],
            [True, True, True, True, True],
            [0.9, 0.1, 0.95, 0.95, 0.9],
            sample_rate=10,
            hop_length=1,
            min_note_duration=0.2,
            min_confidence=0.2,
        )

        self.assertEqual(tuple(note.pitch for note in notes), (72,))

    def test_librosa_transcriber_pitch_sequence_path_uses_canonical_melody(self):
        melody = LibrosaMonophonicTranscriber().transcribe_from_pitch_sequence(
            [(440.0, 0.5), (493.88, 0.5), (523.25, 1.0)]
        )

        self.assertEqual(melody.source, "librosa_pitch_sequence")
        self.assertEqual(melody.pitches, (69, 71, 72))


if __name__ == "__main__":
    unittest.main()
