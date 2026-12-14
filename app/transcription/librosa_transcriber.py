"""File-based monophonic transcription using librosa pYIN."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence, Tuple

from app.melody.models import Melody, NoteEvent
from app.transcription.simple import frequency_to_midi
from app.transcription.onsets import detect_onset_frames, consolidate_onsets


@dataclass(frozen=True)
class LibrosaTranscriptionConfig:
    fmin_note: str = "E2"
    fmax_note: str = "C7"
    frame_length: int = 4096
    hop_length: int = 128
    min_note_duration: float = 0.05
    min_confidence: float = 0.12
    split_repeated_onsets: bool = False
    onset_guard_seconds: float = 0.12


class LibrosaMonophonicTranscriber:
    """Transcribe a local monophonic audio file into canonical MusicMentor notes."""

    def __init__(self, config: LibrosaTranscriptionConfig | None = None) -> None:
        self.config = config or LibrosaTranscriptionConfig()

    def transcribe_from_pitch_sequence(self, pitches: Iterable[Tuple[float, float]]) -> Melody:
        notes = []
        start = 0.0
        for frequency_hz, duration in pitches:
            notes.append(
                NoteEvent(
                    pitch=frequency_to_midi(frequency_hz),
                    start_time=start,
                    duration=float(duration),
                    confidence=1.0,
                )
            )
            start += float(duration)
        return Melody.from_notes(
            melody_id="transcribed_query",
            title="transcribed audio",
            notes=tuple(notes),
            source="librosa_pitch_sequence",
        )

    def transcribe_audio_file(self, path: str) -> Melody:
        try:
            import librosa
        except ImportError as exc:
            raise RuntimeError("audio transcription requires installing the 'audio' extra") from exc

        audio_path = Path(path)
        if not audio_path.exists():
            raise FileNotFoundError(f"audio file not found: {path}")

        y, sample_rate = librosa.load(str(audio_path), sr=None, mono=True)
        melody = self.transcribe_samples(y, sample_rate, name=audio_path.stem)
        if not melody.notes:
            raise ValueError("audio transcription produced no voiced note events")
        return Melody.from_notes(
            melody_id=melody.melody_id, title=melody.title, notes=melody.notes,
            source=melody.source, metadata={**melody.metadata, "audio_path": str(audio_path)},
        )

    def transcribe_samples(self, y, sample_rate: int, *, name: str = "microphone") -> Melody:
        """Analyze mono samples in memory after capture has ended."""
        import librosa

        f0, voiced_flag, voiced_prob = librosa.pyin(
            y,
            fmin=librosa.note_to_hz(self.config.fmin_note),
            fmax=librosa.note_to_hz(self.config.fmax_note),
            sr=sample_rate,
            frame_length=self.config.frame_length,
            hop_length=self.config.hop_length,
        )
        onsets = detect_onset_frames(y, sample_rate, self.config.hop_length) if self.config.split_repeated_onsets else ()
        notes = notes_from_f0_track(
            f0,
            voiced_flag,
            voiced_prob,
            sample_rate=sample_rate,
            hop_length=self.config.hop_length,
            min_note_duration=self.config.min_note_duration,
            min_confidence=self.config.min_confidence,
            onset_frames=consolidate_onsets(onsets, sample_rate, self.config.hop_length, merge_seconds=self.config.onset_guard_seconds),
            onset_guard_seconds=self.config.onset_guard_seconds,
        )
        return Melody.from_notes(
            melody_id=name,
            title=name,
            notes=tuple(notes),
            source="librosa_pyin",
            metadata={
                "strategy": "monophonic-librosa-pyin",
                "sample_rate": sample_rate,
            },
        )


def notes_from_f0_track(
    f0_values: Sequence[float | None],
    voiced_flags: Sequence[bool],
    voiced_probs: Sequence[float],
    *,
    sample_rate: int,
    hop_length: int,
    min_note_duration: float,
    min_confidence: float,
    onset_frames: Sequence[int] = (),
    onset_guard_seconds: float = 0.0,
) -> tuple[NoteEvent, ...]:
    if not (len(f0_values) == len(voiced_flags) == len(voiced_probs)):
        raise ValueError("f0, voiced flags, and voiced probabilities must have the same length")

    if not math.isfinite(onset_guard_seconds) or onset_guard_seconds < 0:
        raise ValueError("onset guard must be finite and nonnegative")
    onset_set = set(onset_frames)
    notes: list[NoteEvent] = []
    active_pitch: int | None = None
    active_start: float = 0.0
    active_confidences: list[float] = []

    for frame_index, (frequency, voiced, confidence) in enumerate(zip(f0_values, voiced_flags, voiced_probs, strict=True)):
        frame_time = frame_index * hop_length / sample_rate
        pitch = _frame_pitch(frequency, voiced, confidence, min_confidence)
        if pitch is None:
            _close_active_note(
                notes,
                active_pitch,
                active_start,
                frame_time,
                active_confidences,
                min_note_duration=min_note_duration,
            )
            active_pitch = None
            active_confidences = []
            continue

        if active_pitch is None:
            active_pitch = pitch
            active_start = frame_time
            active_confidences = [float(confidence)]
            continue

        if pitch == active_pitch:
            # Require enough voiced frames on both sides to avoid a spurious
            # attack deleting a short fragment of an otherwise sustained note.
            if frame_index in onset_set and frame_time - active_start >= max(min_note_duration, onset_guard_seconds):
                remaining = 0
                for f, v, c in zip(f0_values[frame_index:], voiced_flags[frame_index:], voiced_probs[frame_index:], strict=True):
                    if _frame_pitch(f, v, c, min_confidence) != pitch:
                        break
                    remaining += 1
                if remaining * hop_length / sample_rate >= max(min_note_duration, onset_guard_seconds):
                    _close_active_note(notes, active_pitch, active_start, frame_time, active_confidences,
                                       min_note_duration=min_note_duration)
                    active_start = frame_time
                    active_confidences = []
            active_confidences.append(float(confidence))
            continue

        _close_active_note(
            notes,
            active_pitch,
            active_start,
            frame_time,
            active_confidences,
            min_note_duration=min_note_duration,
        )
        active_pitch = pitch
        active_start = frame_time
        active_confidences = [float(confidence)]

    end_time = len(f0_values) * hop_length / sample_rate
    _close_active_note(
        notes,
        active_pitch,
        active_start,
        end_time,
        active_confidences,
        min_note_duration=min_note_duration,
    )
    return tuple(notes)


def _frame_pitch(
    frequency: float | None,
    voiced: bool,
    confidence: float,
    min_confidence: float,
) -> int | None:
    if not voiced or confidence < min_confidence or frequency is None:
        return None
    if not math.isfinite(float(frequency)) or frequency <= 0:
        return None
    return frequency_to_midi(float(frequency))


def _close_active_note(
    notes: list[NoteEvent],
    pitch: int | None,
    start_time: float,
    end_time: float,
    confidences: list[float],
    *,
    min_note_duration: float,
) -> None:
    if pitch is None:
        return
    duration = round(end_time - start_time, 6)
    if duration < min_note_duration:
        return
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    notes.append(
        NoteEvent(
            pitch=pitch,
            start_time=round(start_time, 6),
            duration=duration,
            confidence=round(confidence, 4),
        )
    )
