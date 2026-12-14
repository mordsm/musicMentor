import numpy as np
import librosa
from app.evaluation.recording_calibration import evaluate_recording
from app.melody.models import Melody, NoteEvent


def test_evaluation_scores_input_and_does_not_copy_audio(monkeypatch):
    monkeypatch.setattr(librosa, "load", lambda *args, **kwargs: (np.zeros(20), 100))
    class Fake:
        def __init__(self, config):
            assert config.split_repeated_onsets
        def transcribe_samples(self, samples, rate):
            return Melody.from_notes("x", "x", (NoteEvent(69, .2),))
    result = evaluate_recording("unread.wav", (NoteEvent(69, .2),), split=True, transcriber_factory=Fake)
    assert result["f1"] == 1 and result["mode"] == "experimental_onset_split"
    assert "audio_path" not in result and result["detected_notes"][0]["pitch"] == 69
