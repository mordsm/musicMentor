import base64
from types import SimpleNamespace
import pytest
from app.speech import SpeechUnavailable, speak_hebrew


def test_hebrew_text_is_data_and_process_is_blocking():
    calls = []
    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)
    message = "שלום; $(unsafe)"
    speak_hebrew(message, runner=runner, platform="win32")
    command, args = calls[0]
    assert message not in " ".join(command)
    assert base64.b64decode(args["input"]).decode("utf-8") == message
    assert args["timeout"] == 60 and args["capture_output"]


def test_missing_voice_or_platform_fails_safely():
    with pytest.raises(SpeechUnavailable):
        speak_hebrew("שלום", platform="linux")
    with pytest.raises(SpeechUnavailable):
        speak_hebrew("שלום", platform="win32", runner=lambda *a, **k: SimpleNamespace(returncode=1))
