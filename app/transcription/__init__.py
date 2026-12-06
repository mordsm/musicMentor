"""Transcription interfaces and simple implementations."""

from .interfaces import MelodyTranscriber
from .librosa_transcriber import LibrosaMonophonicTranscriber, LibrosaTranscriptionConfig
from .simple import SimpleMelodyTranscriber
from .strategy import MONOPHONIC_MVP_STRATEGY, TranscriptionStrategy

__all__ = [
    "LibrosaMonophonicTranscriber",
    "LibrosaTranscriptionConfig",
    "MONOPHONIC_MVP_STRATEGY",
    "MelodyTranscriber",
    "SimpleMelodyTranscriber",
    "TranscriptionStrategy",
]
"""Audio-to-melody transcription boundary."""
