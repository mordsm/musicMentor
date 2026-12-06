"""Define the MelodyTranscriber interface for audio -> `Melody` conversion."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable, Tuple

from app.melody.models import Melody


class MelodyTranscriber(ABC):
    """Abstract interface for converting audio or pitch sequences to `Melody`.

    Implementations may transcribe from raw audio files, streaming input,
    or from pre-extracted frequency/time pairs.
    """

    @abstractmethod
    def transcribe_from_pitch_sequence(self, pitches: Iterable[Tuple[float, float]]) -> Melody:
        """Transcribe from an iterable of (frequency_hz, duration_seconds) pairs.

        Returns a `Melody` in canonical representation.
        """

    @abstractmethod
    def transcribe_audio_file(self, path: str) -> Melody:
        """Transcribe from an audio file at `path`.

        Not all implementations must support file-level transcription.
        """
