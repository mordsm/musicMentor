"""Bounded microphone capture for post-attempt monophonic transcription."""

from dataclasses import replace
from threading import Lock

from app.performance_input import InputCapabilities, PerformanceInput
from app.performance_input.signal_quality import assess_signal


class MicrophoneInput(PerformanceInput):
    capabilities = InputCapabilities(False, False, "post-attempt", "unvalidated")

    def __init__(self, transcriber, session_id: str, *, device=None, sample_rate=22050, max_seconds=30):
        if sample_rate <= 0 or max_seconds <= 0:
            raise ValueError("sample_rate and max_seconds must be positive")
        self.transcriber = transcriber
        self.session_id = session_id
        self.device = device
        self.sample_rate = sample_rate
        self.max_frames = int(sample_rate * max_seconds)
        self._lock = Lock()
        self._stream = None
        self._frames = []
        self._count = 0
        self._error = None

    def _callback(self, data, frames, timing, status):
        with self._lock:
            if status:
                self._error = "microphone input reported an error or overflow"
            if self._count + frames > self.max_frames:
                self._error = "microphone capture exceeded its duration limit"
                return
            self._frames.append(data[:, 0].copy())
            self._count += frames

    def start(self):
        if self._stream is not None:
            raise RuntimeError("microphone is already running")
        try:
            import sounddevice
        except ImportError as exc:
            raise RuntimeError("microphone input requires the 'microphone' extra") from exc
        with self._lock:
            self._frames = []
            self._count = 0
            self._error = None
        stream = sounddevice.InputStream(device=self.device, samplerate=self.sample_rate,
                                        channels=1, dtype="float32", callback=self._callback)
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._stream = stream

    def stop(self):
        stream, self._stream = self._stream, None
        try:
            if stream is not None:
                try:
                    stream.stop()
                finally:
                    stream.close()
        finally:
            with self._lock:
                self._frames = []
                self._count = 0

    def events(self):
        if self._stream is None:
            raise RuntimeError("microphone is not running")
        # Freeze capture before reading buffers; analysis happens after the attempt.
        self._stream.stop()
        with self._lock:
            error = self._error
            frames = self._frames
            self._frames = []
            self._count = 0
        if error:
            raise RuntimeError(error)
        if not frames:
            return iter(())
        import numpy as np
        samples = np.concatenate(frames)
        quality = assess_signal(samples)
        if not quality.usable:
            raise RuntimeError(f"microphone signal unsuitable: {quality.reason}")
        notes = self.transcriber.transcribe_samples(samples, self.sample_rate).notes
        return iter(replace(note, source="microphone", session_id=self.session_id,
                            velocity=None, channel=None) for note in notes)
