"""Canonical musical data structures used across MusicMentor."""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Any


@dataclass(frozen=True)
class NoteEvent:
    """A monophonic note event in MIDI pitch space."""

    pitch: int
    start_time: float = 0.0
    duration: float = 1.0
    confidence: float = 1.0
    source: str | None = None
    session_id: str | None = None
    velocity: int | None = None
    channel: int | None = None


@dataclass(frozen=True)
class Melody:
    """Canonical melody representation shared by recognition and learning."""

    melody_id: str
    title: str
    composer: str | None
    source: str
    notes: tuple[NoteEvent, ...]
    intervals: tuple[int, ...] = field(default_factory=tuple)
    normalized_intervals: tuple[int, ...] = field(default_factory=tuple)
    contour: tuple[str, ...] = field(default_factory=tuple)
    rhythm: tuple[float, ...] = field(default_factory=tuple)
    ngrams: tuple[tuple[int, ...], ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_pitches(
        cls,
        melody_id: str,
        title: str,
        pitches: list[int] | tuple[int, ...],
        *,
        durations: list[float] | tuple[float, ...] | None = None,
        composer: str | None = None,
        source: str = "fixture",
        metadata: dict[str, Any] | None = None,
    ) -> "Melody":
        if durations is None:
            durations = tuple(1.0 for _ in pitches)
        if len(pitches) != len(durations):
            raise ValueError("pitches and durations must have the same length")

        start = 0.0
        notes: list[NoteEvent] = []
        for pitch, duration in zip(pitches, durations, strict=True):
            notes.append(NoteEvent(pitch=pitch, start_time=start, duration=float(duration)))
            start += float(duration)

        return cls.from_notes(
            melody_id=melody_id,
            title=title,
            notes=tuple(notes),
            composer=composer,
            source=source,
            metadata=metadata or {},
        )

    @classmethod
    def from_notes(
        cls,
        melody_id: str,
        title: str,
        notes: tuple[NoteEvent, ...],
        *,
        composer: str | None = None,
        source: str = "unknown",
        metadata: dict[str, Any] | None = None,
    ) -> "Melody":
        intervals = calculate_intervals(notes)
        return cls(
            melody_id=melody_id,
            title=title,
            composer=composer,
            source=source,
            notes=notes,
            intervals=intervals,
            normalized_intervals=normalize_intervals(intervals),
            contour=calculate_contour(intervals),
            rhythm=normalize_rhythm(notes),
            ngrams=calculate_ngrams(intervals, size=3),
            metadata=metadata or {},
        )

    @property
    def pitches(self) -> tuple[int, ...]:
        return tuple(note.pitch for note in self.notes)


def calculate_intervals(notes: tuple[NoteEvent, ...]) -> tuple[int, ...]:
    return tuple(
        current.pitch - previous.pitch
        for previous, current in zip(notes, notes[1:], strict=False)
    )


def normalize_intervals(intervals: tuple[int, ...]) -> tuple[int, ...]:
    return intervals


def calculate_contour(intervals: tuple[int, ...]) -> tuple[str, ...]:
    contour = []
    for interval in intervals:
        if interval > 0:
            contour.append("UP")
        elif interval < 0:
            contour.append("DOWN")
        else:
            contour.append("SAME")
    return tuple(contour)


def normalize_rhythm(notes: tuple[NoteEvent, ...]) -> tuple[float, ...]:
    if not notes:
        return ()
    durations = tuple(max(note.duration, 0.001) for note in notes)
    baseline = median(durations) or 1.0
    return tuple(round(duration / baseline, 3) for duration in durations)


def calculate_ngrams(intervals: tuple[int, ...], size: int) -> tuple[tuple[int, ...], ...]:
    if size <= 0:
        raise ValueError("ngram size must be positive")
    if len(intervals) < size:
        return ()
    return tuple(tuple(intervals[index : index + size]) for index in range(len(intervals) - size + 1))

