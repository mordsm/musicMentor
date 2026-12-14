"""Single-source projections from PieceV1 to Melody, bars, staff, and playback payloads."""

from __future__ import annotations

from math import isfinite
from typing import Any

from app.content.schema import ContentEvent, NoteContentEvent, PieceV1, RestContentEvent
from app.content.spelling import hebrew_name_from_spelling, spelling_to_vexflow
from app.melody.models import Melody, NoteEvent

_BEAT_EPSILON = 1e-9

_DURATION_TO_VEXFLOW: dict[float, str] = {
    4.0: "w",
    3.0: "hd",
    2.0: "h",
    1.5: "qd",
    1.0: "q",
    0.5: "8",
    0.25: "16",
}


def duration_beats_to_vexflow(duration_beats: float, *, is_rest: bool = False) -> str:
    """Map supported V1 beat duration to VexFlow duration token."""
    for beats, code in _DURATION_TO_VEXFLOW.items():
        if abs(duration_beats - beats) <= _BEAT_EPSILON:
            return f"{code}r" if is_rest else code
    raise ValueError(f"unsupported beat duration for VexFlow: {duration_beats}")


def slice_piece_events(
    piece: PieceV1,
    phrase_id: str | None = None,
) -> tuple[tuple[ContentEvent, ...], float, float]:
    """Return (events, start_beat, end_beat) for full piece or a named phrase."""
    if phrase_id is None:
        return piece.events, 0.0, piece.total_beats

    target = next((p for p in piece.phrases if p.id == phrase_id), None)
    if target is None:
        raise ValueError(f"unknown phrase_id {phrase_id!r} for piece {piece.id!r}")

    sliced = tuple(
        ev
        for ev in piece.events
        if ev.onset_beats >= target.start_beat - _BEAT_EPSILON
        and ev.onset_beats + ev.duration_beats <= target.end_beat + _BEAT_EPSILON
    )
    return sliced, target.start_beat, target.end_beat


def piece_to_melody(
    piece: PieceV1,
    *,
    phrase_id: str | None = None,
    tempo_scale: float = 1.0,
) -> Melody:
    """Project PieceV1 (or one phrase) into canonical Melody with exact beat->seconds timing.

    tempo_scale > 1.0 plays slower (matching app.playback semantics? No — here we clarify:
    tempo_scale is playback speed multiplier: 1.0 = piece.tempo_bpm, 0.5 = half speed).
    """
    if not isfinite(tempo_scale) or not (0.25 <= tempo_scale <= 2.0):
        raise ValueError("tempo_scale must be between 0.25 and 2.0")

    events, start_beat, end_beat = slice_piece_events(piece, phrase_id)
    seconds_per_beat = 60.0 / (piece.tempo_bpm * tempo_scale)
    notes: list[NoteEvent] = []

    for ev in events:
        if isinstance(ev, NoteContentEvent):
            rel_onset = round((ev.onset_beats - start_beat) * seconds_per_beat, 6)
            dur_s = round(ev.duration_beats * seconds_per_beat, 6)
            notes.append(
                NoteEvent(
                    pitch=ev.pitch,
                    start_time=rel_onset,
                    duration=dur_s,
                    confidence=1.0,
                    source="piece_v1",
                )
            )

    suffix = f"#{phrase_id}" if phrase_id else ""
    return Melody.from_notes(
        melody_id=f"{piece.id}@v{piece.revision}{suffix}",
        title=piece.title_he,
        notes=tuple(notes),
        composer=piece.source,
        source="piece_v1",
        metadata={
            "schema_version": piece.schema_version,
            "piece_id": piece.id,
            "revision": piece.revision,
            "phrase_id": phrase_id,
            "tempo_bpm": piece.tempo_bpm,
            "tempo_scale": tempo_scale,
            "start_beat": start_beat,
            "end_beat": end_beat,
            "clef": piece.clef,
            "hand": piece.hand,
            "license": piece.license,
        },
    )


def piece_to_ui_payload(piece: PieceV1) -> dict[str, Any]:
    """Derive single-source JSON payload for staff rendering, virtual keyboard, and Web Audio demo."""
    beats_per_bar = piece.meter[0]
    bars: list[dict[str, Any]] = [
        {"bar_index": bar_idx, "start_beat": bar_idx * beats_per_bar, "end_beat": (bar_idx + 1) * beats_per_bar, "events": []}
        for bar_idx in range(piece.bar_count)
    ]

    flat_events: list[dict[str, Any]] = []
    pitches: list[int] = []

    for event_index, ev in enumerate(piece.events):
        bar_index = int((ev.onset_beats + _BEAT_EPSILON) // beats_per_bar)
        if isinstance(ev, NoteContentEvent):
            vf_key, vf_acc = spelling_to_vexflow(ev.spelling)
            entry: dict[str, Any] = {
                "event_index": event_index,
                "bar_index": bar_index,
                "kind": "note",
                "pitch": ev.pitch,
                "spelling": ev.spelling,
                "hebrew_name": hebrew_name_from_spelling(ev.spelling, include_octave=False),
                "hebrew_name_with_octave": hebrew_name_from_spelling(ev.spelling, include_octave=True),
                "is_middle_c": ev.pitch == 60,
                "vexflow_key": vf_key,
                "vexflow_accidental": vf_acc,
                "vexflow_duration": duration_beats_to_vexflow(ev.duration_beats, is_rest=False),
                "onset_beats": ev.onset_beats,
                "duration_beats": ev.duration_beats,
                "fingering": ev.fingering,
            }
            pitches.append(ev.pitch)
        else:
            assert isinstance(ev, RestContentEvent)
            rest_key = "b/4" if piece.clef == "treble" else "d/3"
            entry = {
                "event_index": event_index,
                "bar_index": bar_index,
                "kind": "rest",
                "vexflow_key": rest_key,
                "vexflow_accidental": None,
                "vexflow_duration": duration_beats_to_vexflow(ev.duration_beats, is_rest=True),
                "onset_beats": ev.onset_beats,
                "duration_beats": ev.duration_beats,
            }
        flat_events.append(entry)
        bars[bar_index]["events"].append(entry)

    return {
        "schema_version": piece.schema_version,
        "id": piece.id,
        "revision": piece.revision,
        "title_he": piece.title_he,
        "source": piece.source,
        "license": piece.license,
        "tempo_bpm": piece.tempo_bpm,
        "meter": list(piece.meter),
        "clef": piece.clef,
        "hand": piece.hand,
        "total_beats": piece.total_beats,
        "bar_count": piece.bar_count,
        "note_count": len(pitches),
        "midi_range": [min(pitches), max(pitches)] if pitches else None,
        "events": flat_events,
        "bars": bars,
        "phrases": [
            {
                "id": p.id,
                "start_beat": p.start_beat,
                "end_beat": p.end_beat,
                "start_bar": int(round(p.start_beat / beats_per_bar)) + 1,
                "end_bar": int(round(p.end_beat / beats_per_bar)),
                "title_he": p.title_he
                or f"מקטע {i + 1} (תיבות {int(round(p.start_beat / beats_per_bar)) + 1}–{int(round(p.end_beat / beats_per_bar))})",
            }
            for i, p in enumerate(piece.phrases)
        ],
    }
