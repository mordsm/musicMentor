"""A minimal, deterministic MelodyTranscriber useful for testing and examples.

This implementation converts a sequence of (frequency_hz, duration) pairs to
quantized MIDI `NoteEvent`s and returns a `Melody`. It intentionally keeps
dependencies minimal so it can run in CI without heavy audio libraries.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable, Tuple
import math

from app.melody.models import Melody, NoteEvent


def frequency_to_midi(frequency_hz: float) -> int:
    """Convert frequency in Hz to nearest MIDI note number."""
    if frequency_hz <= 0 or math.isinf(frequency_hz) or math.isnan(frequency_hz):
        raise ValueError("frequency must be a positive finite number")
    return int(round(69 + 12 * math.log2(frequency_hz / 440.0)))


class SimpleMelodyTranscriber:
    """Simple pitch-sequence transcriber.

    Methods
    - `transcribe_from_pitch_sequence`: Accepts iterable of `(freq_hz, duration)`.
    - `transcribe_audio_file`: Not implemented here (placeholder).
    """

    def transcribe_from_pitch_sequence(self, pitches: Iterable[Tuple[float, float]]) -> Melody:
        notes = []
        start = 0.0
        for freq, duration in pitches:
            midi = frequency_to_midi(freq)
            notes.append(NoteEvent(pitch=midi, start_time=start, duration=float(duration)))
            start += float(duration)

        return Melody.from_notes(melody_id="transcribed_query", title="transcribed", notes=tuple(notes), source="simple_transcriber")

    def transcribe_audio_file(self, path: str) -> Melody:
        raise NotImplementedError("file-based transcription is not implemented in SimpleMelodyTranscriber")
