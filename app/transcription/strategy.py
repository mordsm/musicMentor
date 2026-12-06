"""Chosen MVP strategy for monophonic audio transcription."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TranscriptionStrategy:
    name: str
    scope: str
    primary_library: str
    pitch_tracker: str
    output: str
    limitations: tuple[str, ...]


MONOPHONIC_MVP_STRATEGY = TranscriptionStrategy(
    name="monophonic-librosa-pyin",
    scope="single melodic line from a local audio file",
    primary_library="librosa",
    pitch_tracker="librosa.pyin",
    output="canonical Melody with NoteEvent pitch, start_time, duration, and confidence",
    limitations=(
        "monophonic audio only",
        "not suitable for chords or polyphonic accompaniment",
        "requires benchmark validation before user-facing accuracy claims",
        "audio decoding support depends on local codecs and file format support",
    ),
)
