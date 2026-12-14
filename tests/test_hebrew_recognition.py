from types import SimpleNamespace
import numpy as np
from app.speech.recognition import LocalHebrewSpeechInput


def test_local_recognizer_uses_existing_model_and_in_memory_audio(tmp_path):
    calls = []
    class Model:
        def __init__(self, path, **kwargs):
            assert kwargs["local_files_only"] is True
        def transcribe(self, samples, **kwargs):
            calls.append(kwargs)
            return [SimpleNamespace(text=" עצור ")], None
    recognizer = LocalHebrewSpeechInput(tmp_path, model_factory=Model,
        recorder=lambda count, rate, device: np.zeros((count, 1), dtype=np.float32))
    assert recognizer.listen(seconds=1) == "עצור"
    assert calls[0]["language"] == "he"


def test_voice_model_path_must_exist(tmp_path):
    import pytest
    from app.speech.recognition import SpeechInputUnavailable
    with pytest.raises(SpeechInputUnavailable):
        LocalHebrewSpeechInput(tmp_path / "missing", model_factory=lambda *a, **k: None)


def test_sounddevice_is_stopped_after_speech_capture_error(tmp_path, monkeypatch):
    import sys
    import pytest
    calls = []
    def fail(*args, **kwargs):
        raise OSError("device failed")
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(rec=fail, stop=lambda: calls.append("stopped")))
    recognizer = LocalHebrewSpeechInput(tmp_path, model_factory=lambda *args, **kwargs: None)
    with pytest.raises(OSError, match="device failed"):
        recognizer.listen(seconds=1)
    assert calls == ["stopped"]
