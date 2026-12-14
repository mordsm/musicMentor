"""Experimental live microphone notes; audio is never written to disk."""
import queue
import time
import numpy as np
from app.transcription.streaming import estimate_pitch
from app.transcription.note_tracker import StableNoteTracker


def run_live_capture(session_id, on_note, *, seconds=10, device=None, sample_rate=16000,
                     block_size=1024, stream_factory=None, clock=time.monotonic,
                     on_audio=None, stop_event=None):
    if not 0 < seconds <= 28:
        raise ValueError("duration must be greater than zero and at most 28 seconds")
    if stream_factory is None:
        import sounddevice
        stream_factory = sounddevice.InputStream
    blocks = queue.Queue(maxsize=12)
    failures = []
    def callback(data, frames, timing, status):
        if status:
            failures.append("audio overflow or device error")
        if on_audio is not None:
            on_audio(data[:, 0])
        try:
            blocks.put_nowait((data[:, 0].copy(), clock()))
        except queue.Full:
            failures.append("audio processing could not keep up")
    tracker = StableNoteTracker(sample_rate, block_size, session_id, stable_frames=2, release_frames=1)
    start = clock()
    deadline = start + seconds
    stream = stream_factory(samplerate=sample_rate, channels=1, dtype="float32", blocksize=block_size,
                            device=device, callback=callback)
    try:
        stream.start()
        while clock() < deadline:
            if stop_event is not None and stop_event.is_set():
                return max(0.0, clock() - start)
            if failures:
                raise RuntimeError(failures[0])
            try:
                samples, received = blocks.get(timeout=min(.1, max(.001, deadline - clock())))
            except queue.Empty:
                continue
            # Timestamp is relative to capture start; windows end at callback time.
            timestamp = max(0.0, received - start - len(samples) / sample_rate)
            for note in tracker.update(estimate_pitch(samples, sample_rate), timestamp):
                if on_note(note, max(0.0, clock() - start)):
                    return max(0.0, clock() - start)
        if failures:
            raise RuntimeError(failures[0])
        if stop_event is not None and stop_event.is_set():
            return max(0.0, clock() - start)
        for note in tracker.finish(max(0.0, clock() - start)):
            on_note(note, max(0.0, clock() - start))
        return max(0.0, clock() - start)
    finally:
        try:
            stream.stop()
        finally:
            stream.close()
