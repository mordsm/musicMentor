import numpy as np
from tools.check_voice_stop import check_monitor


def test_generated_stop_monitor_drives_stop():
    class Fake:
        def transcribe_samples(self, audio):
            return "עצור"
    result = check_monitor(Fake(), np.zeros(32000, dtype=np.float32))
    assert result["stop"] and not result["dropped"]


def test_generated_nonstop_audio_does_not_end_lesson():
    class Fake:
        def transcribe_samples(self, audio):
            return "נגינה"
    result = check_monitor(Fake(), np.zeros(32000, dtype=np.float32))
    assert not result["stop"] and not result["dropped"]
