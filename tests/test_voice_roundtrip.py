import numpy as np
import soundfile
from tools import check_voice_roundtrip


def test_roundtrip_reports_recognized_command_without_microphone(monkeypatch, capsys):
    import io
    buffer = io.BytesIO()
    soundfile.write(buffer, np.zeros(16000, dtype=np.float32), 16000, format="WAV")
    monkeypatch.setattr(check_voice_roundtrip, "synthesize_hebrew", lambda text: buffer.getvalue())
    class Fake:
        def __init__(self, path, recorder):
            assert recorder(16000, 16000, None).shape == (16000, 1)
        def listen(self):
            return "עצור."
    monkeypatch.setattr(check_voice_roundtrip, "LocalHebrewSpeechInput", Fake)
    assert check_voice_roundtrip.main(["fake-model"]) == 0
    assert "command: stop" in capsys.readouterr().out
