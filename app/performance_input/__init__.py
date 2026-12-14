"""Hardware-independent performance input contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from dataclasses import replace
from typing import Iterator

from app.melody.models import NoteEvent
from app.transcription.interfaces import MelodyTranscriber


@dataclass(frozen=True)
class InputCapabilities:
    polyphonic: bool
    velocity: bool
    latency: str
    reliability: str


class PerformanceInput(ABC):
    """A single session, with times in seconds relative to its monotonic start."""

    capabilities: InputCapabilities

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def events(self) -> Iterator[NoteEvent]: ...


class SimulatedMidiInput(PerformanceInput):
    capabilities = InputCapabilities(True, True, "simulated", "simulated")

    def __init__(self, notes: tuple[NoteEvent, ...], session_id: str) -> None:
        self._notes = notes
        self._session_id = session_id
        self._running = False

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def events(self) -> Iterator[NoteEvent]:
        if not self._running:
            raise RuntimeError("input is not running")
        for note in sorted(self._notes, key=lambda item: item.start_time):
            if not self._running:
                break
            yield replace(note, source="simulated_midi", session_id=self._session_id)


class RecordedAudioInput(PerformanceInput):
    capabilities = InputCapabilities(False, False, "offline", "transcriber-dependent")

    def __init__(self, path: str, transcriber: MelodyTranscriber, session_id: str) -> None:
        self._path = path
        self._transcriber = transcriber
        self._session_id = session_id
        self._running = False

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def events(self) -> Iterator[NoteEvent]:
        if not self._running:
            raise RuntimeError("input is not running")
        notes = self._transcriber.transcribe_audio_file(self._path).notes
        for note in sorted(notes, key=lambda item: item.start_time):
            if not self._running:
                break
            yield replace(note, source="recorded_audio", session_id=self._session_id, velocity=None, channel=None)
