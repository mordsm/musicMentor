import sys
from types import SimpleNamespace

import numpy as np
import pytest

from app.melody.models import Melody, NoteEvent
from app.performance_input.microphone import MicrophoneInput


class Stream:
    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]
        self.closed = False
        self.stopped = False
    def start(self):
        self.callback(np.array([[0.1], [0.2]], dtype=np.float32), 2, None, None)
    def stop(self):
        self.stopped = True
    def close(self):
        self.closed = True


class Transcriber:
    def transcribe_samples(self, samples, sample_rate):
        assert sample_rate == 10
        assert len(samples) == 2
        return Melody.from_notes("attempt", "attempt", (NoteEvent(60, confidence=.9),))


def test_capture_stops_before_analysis_and_does_not_store_audio(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=Stream))
    source = MicrophoneInput(Transcriber(), "session", sample_rate=10)
    source.start()
    stream = source._stream
    notes = tuple(source.events())
    assert stream.stopped
    assert notes[0].source == "microphone" and notes[0].session_id == "session"
    assert notes[0].velocity is None
    source.stop()
    assert stream.closed and source._frames == []


def test_overflow_rejects_attempt_and_cleans_up(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=Stream))
    source = MicrophoneInput(Transcriber(), "session", sample_rate=10, max_seconds=.1)
    source.start()
    with pytest.raises(RuntimeError, match="duration limit"):
        tuple(source.events())
    source.stop()
    assert source._frames == []


def test_empty_file_transcription_keeps_existing_error(monkeypatch):
    from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber
    import librosa
    path = __file__
    monkeypatch.setattr(librosa, "load", lambda *args, **kwargs: (np.zeros(16), 22050))
    monkeypatch.setattr(LibrosaMonophonicTranscriber, "transcribe_samples", lambda *args, **kwargs: Melody.from_notes("empty", "empty", ()))
    with pytest.raises(ValueError, match="no voiced note events"):
        LibrosaMonophonicTranscriber().transcribe_audio_file(str(path))


def test_quality_rejects_silence_clipping_and_invalid_samples():
    from app.performance_input.signal_quality import assess_signal
    assert not assess_signal(np.zeros(100)).usable
    assert not assess_signal(np.ones(100)).usable
    assert not assess_signal(np.array([float("nan")])).usable
    assert assess_signal(np.array([0.1, -0.1])).usable


def test_bad_signal_never_reaches_transcriber(monkeypatch):
    class SilentStream(Stream):
        def start(self):
            self.callback(np.zeros((10, 1), dtype=np.float32), 10, None, None)
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=SilentStream))
    source = MicrophoneInput(Transcriber(), "session", sample_rate=10)
    source.start()
    with pytest.raises(RuntimeError, match="too quiet"):
        tuple(source.events())
    source.stop()


def test_stop_failure_still_clears_private_audio(monkeypatch):
    class BrokenStream(Stream):
        def stop(self):
            raise OSError("disconnected")
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=BrokenStream))
    source = MicrophoneInput(Transcriber(), "session", sample_rate=10)
    source.start()
    stream = source._stream
    with pytest.raises(OSError, match="disconnected"):
        source.stop()
    assert stream.closed and source._frames == [] and source._stream is None
