"""Experimental stop-only speech monitor for a shared live audio stream."""
from queue import Queue, Full, Empty
from threading import Event, Thread
import numpy as np
from app.lesson.commands import Command, parse_command


class VoiceStopMonitor:
    def __init__(self, recognizer, *, sample_rate=16000, window_seconds=2):
        if sample_rate <= 0 or not 0 < window_seconds <= 4:
            raise ValueError("invalid voice-stop window")
        self.recognizer = recognizer
        self.sample_rate = sample_rate
        self.window_samples = round(sample_rate * window_seconds)
        self.stop_requested = Event()
        self.finished = Event()
        self.queue = Queue(maxsize=64)
        self.failure = None
        self.dropped = 0
        self.worker = Thread(target=self._run, daemon=True)

    def start(self):
        self.worker.start()

    def feed(self, samples):
        if self.finished.is_set():
            return
        try:
            self.queue.put_nowait(np.asarray(samples, dtype=np.float32).copy())
        except Full:
            self.dropped += 1

    def _run(self):
        chunks = []
        count = 0
        try:
            while not self.finished.is_set() and not self.stop_requested.is_set():
                try:
                    chunk = self.queue.get(timeout=.1)
                except Empty:
                    continue
                chunks.append(chunk)
                count += len(chunk)
                if count < self.window_samples:
                    continue
                audio = np.concatenate(chunks)
                chunks, count = [], 0
                text = self.recognizer.transcribe_samples(audio)
                if parse_command(text) == Command.STOP:
                    self.stop_requested.set()
        except Exception as exc:
            self.failure = exc
        finally:
            # Do not retain raw speech or music after monitoring ends.
            chunks.clear()
            while True:
                try:
                    self.queue.get_nowait()
                except Empty:
                    break

    def close(self):
        self.finished.set()
        self.worker.join()
