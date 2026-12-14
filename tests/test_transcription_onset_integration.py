import numpy as np
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber, LibrosaTranscriptionConfig


def test_transcriber_passes_detected_attacks_to_segmentation(monkeypatch):
    import librosa
    monkeypatch.setattr(librosa, "pyin", lambda *args, **kwargs: (np.array([440.] * 8), np.array([True] * 8), np.array([.9] * 8)))
    monkeypatch.setattr("app.transcription.librosa_transcriber.detect_onset_frames", lambda *args: (4,))
    config = LibrosaTranscriptionConfig(hop_length=1, min_note_duration=.2, split_repeated_onsets=True)
    result = LibrosaMonophonicTranscriber(config).transcribe_samples(np.zeros(8), 10)
    assert result.pitches == (69, 69)
    config = LibrosaTranscriptionConfig(hop_length=1, min_note_duration=.2, split_repeated_onsets=False)
    assert LibrosaMonophonicTranscriber(config).transcribe_samples(np.zeros(8), 10).pitches == (69,)
