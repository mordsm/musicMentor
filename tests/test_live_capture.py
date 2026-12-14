import numpy as np
from app.performance_input.live_microphone import run_live_capture


def test_stream_closes_before_return_on_live_intervention(monkeypatch):
    now = [0.0]
    streams = []
    class Stream:
        def __init__(self, **kwargs):
            self.callback = kwargs["callback"]
            self.closed = False
            streams.append(self)
        def start(self):
            for i in range(3):
                now[0] += .128
                self.callback(np.zeros((2048, 1), dtype=np.float32), 2048, None, None)
        def stop(self):
            pass
        def close(self):
            self.closed = True
    monkeypatch.setattr("app.performance_input.live_microphone.estimate_pitch", lambda *args: (69, .95, .1))
    notes = []
    elapsed = run_live_capture("s", lambda note, t: notes.append(note) or True,
                               seconds=.35, stream_factory=Stream, clock=lambda: now[0])
    assert streams[0].closed and elapsed >= .35


def test_live_stream_correction_stops_and_closes_before_return(monkeypatch):
    import time
    streams = []
    class Stream:
        def __init__(self, **kwargs):
            self.callback = kwargs["callback"]
            self.closed = False
            streams.append(self)
        def start(self):
            for _ in range(3):
                self.callback(np.zeros((2048, 1), dtype=np.float32), 2048, None, None)
            for _ in range(3):
                self.callback(np.ones((2048, 1), dtype=np.float32), 2048, None, None)
        def stop(self):
            pass
        def close(self):
            self.closed = True
    monkeypatch.setattr("app.performance_input.live_microphone.estimate_pitch", lambda data, rate: (69, .96, .1) if data[0] == 0 else None)
    notes = []
    run_live_capture("s", lambda note, t: notes.append(note) or True, seconds=.1, stream_factory=Stream)
    assert len(notes) == 1 and notes[0].pitch == 69
    assert streams[0].closed


def test_stream_rejects_overflow_and_closes():
    import pytest
    streams = []
    class Overflow:
        def __init__(self, **kwargs):
            self.callback = kwargs["callback"]
            self.closed = False
            streams.append(self)
        def start(self):
            self.callback(np.zeros((2048, 1), dtype=np.float32), 2048, None, "overflow")
        def stop(self):
            pass
        def close(self):
            self.closed = True
    with pytest.raises(RuntimeError, match="overflow"):
        run_live_capture("s", lambda *a: None, seconds=.1, stream_factory=Overflow)
    assert streams[0].closed


def test_stop_event_closes_live_stream_without_finalizing_notes():
    from threading import Event
    stop = Event()
    streams = []
    class Stream:
        def __init__(self, **kwargs):
            self.closed = False
            streams.append(self)
        def start(self):
            stop.set()
        def stop(self):
            pass
        def close(self):
            self.closed = True
    seen = []
    run_live_capture("s", lambda *args: seen.append(args), seconds=.1, stream_factory=Stream, stop_event=stop)
    assert streams[0].closed and not seen


def test_live_capture_reports_device_overflow_without_scoring():
    from app.performance_input.live_microphone import run_live_capture
    import pytest
    class Stream:
        def __init__(self, **kwargs):
            self.callback = kwargs["callback"]
        def start(self):
            self.callback(np.zeros((1024, 1), dtype=np.float32), 1024, None, "overflow")
        def stop(self):
            pass
        def close(self):
            pass
    with pytest.raises(RuntimeError, match="overflow"):
        run_live_capture("x", lambda *args: False, seconds=.1, stream_factory=Stream)
