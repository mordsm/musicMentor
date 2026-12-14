import numpy as np
from app.speech.stop_monitor import VoiceStopMonitor


def test_voice_stop_recognizes_only_stop_and_clears_buffer():
    class Recognizer:
        def transcribe_samples(self, samples):
            assert len(samples) >= 16
            return "עצור."
    monitor = VoiceStopMonitor(Recognizer(), sample_rate=16, window_seconds=1)
    monitor.start()
    monitor.feed(np.zeros(16, dtype=np.float32))
    assert monitor.stop_requested.wait(2)
    monitor.close()
    assert monitor.queue.empty() and monitor.failure is None


def test_other_commands_do_not_stop_and_worker_can_close():
    class Recognizer:
        def transcribe_samples(self, samples):
            return "הדגם"
    monitor = VoiceStopMonitor(Recognizer(), sample_rate=16, window_seconds=1)
    monitor.start()
    monitor.feed(np.zeros(16, dtype=np.float32))
    monitor.close()
    assert not monitor.stop_requested.is_set()


def test_voice_stop_rejects_invalid_window():
    import pytest
    with pytest.raises(ValueError):
        VoiceStopMonitor(object(), window_seconds=0)
