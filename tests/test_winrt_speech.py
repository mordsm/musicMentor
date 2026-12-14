import base64
from types import SimpleNamespace
import pytest
from app.speech import SpeechUnavailable
from app.speech.winrt import synthesize_hebrew


def test_synthesizer_passes_text_as_data_and_returns_audio():
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout=base64.b64encode(b"audio").decode())
    assert synthesize_hebrew("שלום; $(x)", runner=run, platform="win32") == b"audio"
    assert base64.b64decode(calls[0][1]["input"]).decode() == "שלום; $(x)"
    assert "שלום" not in " ".join(calls[0][0])


def test_synthesizer_reports_missing_or_invalid_voice():
    for result in (SimpleNamespace(returncode=1, stdout=""), SimpleNamespace(returncode=0, stdout="!")):
        with pytest.raises(SpeechUnavailable):
            synthesize_hebrew("שלום", platform="win32", runner=lambda *a, **k: result)


def test_onecore_playback_uses_requested_output(monkeypatch):
    import io
    import numpy as np
    import soundfile
    import sys
    from types import SimpleNamespace
    from app.speech import winrt
    buffer = io.BytesIO()
    soundfile.write(buffer, np.zeros(1600, dtype=np.float32), 16000, format="WAV")
    calls = []
    monkeypatch.setattr(winrt, "synthesize_hebrew", lambda text: buffer.getvalue())
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(play=lambda samples, **kw: calls.append(kw), stop=lambda: calls.append("stopped")))
    winrt.speak_hebrew_winrt("שלום", device=3)
    assert calls[0]["device"] == 3 and calls[0]["blocking"] is True
    assert calls[-1] == "stopped"


def test_onecore_output_stops_after_interruption(monkeypatch):
    import io
    import numpy as np
    import soundfile
    import sys
    from types import SimpleNamespace
    from app.speech import winrt
    buffer = io.BytesIO()
    soundfile.write(buffer, np.zeros(100, dtype=np.float32), 16000, format="WAV")
    calls = []
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()
    monkeypatch.setattr(winrt, "synthesize_hebrew", lambda text: buffer.getvalue())
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(play=interrupt, stop=lambda: calls.append("stopped")))
    with pytest.raises(KeyboardInterrupt):
        winrt.speak_hebrew_winrt("שלום")
    assert calls == ["stopped"]
