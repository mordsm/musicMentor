"""Validated PieceV1 musical content schema (single source of truth)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

from app.content.spelling import parse_spelling_to_midi

SUPPORTED_SCHEMA_VERSION = 1
SUPPORTED_METER = (4, 4)
SUPPORTED_CLEFS = frozenset({"treble", "bass"})
SUPPORTED_HANDS = frozenset({"right", "left"})
SUPPORTED_BEAT_DURATIONS = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
_BEAT_EPSILON = 1e-9

_UNSUPPORTED_FEATURE_KEYS = {
    "pickup_beats": "pickup measures (anacrusis) are not supported in V1",
    "anacrusis": "pickup measures (anacrusis) are not supported in V1",
    "meter_changes": "meter changes are not supported in V1",
    "dynamics": "dynamics are not supported in V1",
    "articulations": "articulations are not supported in V1",
    "ties": "ties are not supported in V1",
    "voices": "polyphony / multiple learner voices are not supported in V1",
    "polyphony": "polyphony is not supported in V1",
}


class ContentValidationError(ValueError):
    """Raised when a PieceV1 document violates the V1 musical contract."""


@dataclass(frozen=True)
class NoteContentEvent:
    kind: str  # always "note"
    pitch: int
    spelling: str
    onset_beats: float
    duration_beats: float
    fingering: int | None = None


@dataclass(frozen=True)
class RestContentEvent:
    kind: str  # always "rest"
    onset_beats: float
    duration_beats: float


ContentEvent = NoteContentEvent | RestContentEvent


@dataclass(frozen=True)
class PhraseBoundary:
    id: str
    start_beat: float
    end_beat: float
    title_he: str | None = None


@dataclass(frozen=True)
class PieceV1:
    schema_version: int
    id: str
    revision: int
    title_he: str
    source: str
    license: str
    tempo_bpm: float
    meter: tuple[int, int]
    clef: str
    hand: str
    events: tuple[ContentEvent, ...]
    phrases: tuple[PhraseBoundary, ...]

    @property
    def total_beats(self) -> float:
        if not self.events:
            return 0.0
        last = self.events[-1]
        return round(last.onset_beats + last.duration_beats, 6)

    @property
    def bar_count(self) -> int:
        return int(round(self.total_beats / self.meter[0]))

    @property
    def note_events(self) -> tuple[NoteContentEvent, ...]:
        return tuple(ev for ev in self.events if isinstance(ev, NoteContentEvent))


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(float(value))


def _require_non_empty_str(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ContentValidationError(f"{key} must be a non-empty string")
    return value.strip()


def _is_supported_duration(duration_beats: float) -> bool:
    return any(abs(duration_beats - candidate) <= _BEAT_EPSILON for candidate in SUPPORTED_BEAT_DURATIONS)


def validate_piece_payload(payload: Any) -> PieceV1:
    """Validate raw JSON dict against PieceV1 contract and return typed PieceV1."""
    if not isinstance(payload, dict):
        raise ContentValidationError("piece document must be a JSON object")

    for unsupported_key, reason in _UNSUPPORTED_FEATURE_KEYS.items():
        if unsupported_key in payload and payload[unsupported_key] not in (None, False, 0, [], {}):
            raise ContentValidationError(f"unsupported V1 feature '{unsupported_key}': {reason}")

    schema_version = payload.get("schema_version")
    if not _is_strict_int(schema_version) or schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ContentValidationError(
            f"unsupported schema_version {schema_version!r}; expected {SUPPORTED_SCHEMA_VERSION}"
        )

    piece_id = _require_non_empty_str(payload, "id")
    revision = payload.get("revision")
    if not _is_strict_int(revision) or revision < 1:
        raise ContentValidationError("revision must be a positive integer")

    title_he = _require_non_empty_str(payload, "title_he")
    source = _require_non_empty_str(payload, "source")
    license_str = _require_non_empty_str(payload, "license")

    tempo_bpm = payload.get("tempo_bpm")
    if not _is_finite_number(tempo_bpm) or not (20.0 <= float(tempo_bpm) <= 240.0):
        raise ContentValidationError("tempo_bpm must be a finite number between 20 and 240")

    meter_raw = payload.get("meter")
    if (
        not isinstance(meter_raw, (list, tuple))
        or len(meter_raw) != 2
        or not all(_is_strict_int(x) for x in meter_raw)
    ):
        raise ContentValidationError("meter must be a 2-element integer array [numerator, denominator]")
    meter = (int(meter_raw[0]), int(meter_raw[1]))
    if meter != SUPPORTED_METER:
        raise ContentValidationError(f"unsupported meter {list(meter)}; V1 only supports [4, 4]")

    clef = payload.get("clef")
    if clef not in SUPPORTED_CLEFS:
        raise ContentValidationError(f"unsupported clef {clef!r}; expected 'treble' or 'bass'")

    hand = payload.get("hand")
    if hand not in SUPPORTED_HANDS:
        raise ContentValidationError(f"unsupported hand {hand!r}; expected 'right' or 'left'")

    raw_events = payload.get("events")
    if not isinstance(raw_events, list) or not raw_events:
        raise ContentValidationError("events must be a non-empty list")

    beats_per_bar = float(meter[0])
    parsed_events: list[ContentEvent] = []
    event_boundaries: set[float] = {0.0}
    cursor = 0.0

    for idx, item in enumerate(raw_events):
        if not isinstance(item, dict):
            raise ContentValidationError(f"events[{idx}] must be an object")
        for unsupported_ev_key in ("tie", "tied", "dynamics", "articulation", "voice"):
            if unsupported_ev_key in item and item[unsupported_ev_key] not in (None, False):
                raise ContentValidationError(
                    f"events[{idx}] contains unsupported V1 field '{unsupported_ev_key}'"
                )

        kind = item.get("kind")
        if kind not in {"note", "rest"}:
            raise ContentValidationError(f"events[{idx}].kind must be 'note' or 'rest', got {kind!r}")

        onset = item.get("onset_beats")
        duration = item.get("duration_beats")
        if not _is_finite_number(onset) or float(onset) < 0:
            raise ContentValidationError(f"events[{idx}].onset_beats must be a non-negative finite number")
        if not _is_finite_number(duration) or float(duration) <= 0:
            raise ContentValidationError(f"events[{idx}].duration_beats must be a positive finite number")

        onset_f = float(onset)
        duration_f = float(duration)

        if not _is_supported_duration(duration_f):
            raise ContentValidationError(
                f"events[{idx}].duration_beats={duration_f} is not a supported V1 beat duration {SUPPORTED_BEAT_DURATIONS}"
            )

        if idx == 0 and abs(onset_f) > _BEAT_EPSILON:
            raise ContentValidationError(
                f"first event must start at onset_beats=0 (pickup measures are not supported in V1); got {onset_f}"
            )

        if onset_f < cursor - _BEAT_EPSILON:
            raise ContentValidationError(
                f"events[{idx}] overlaps or is out of order: onset_beats={onset_f} < previous end={cursor}"
            )
        if onset_f > cursor + _BEAT_EPSILON:
            raise ContentValidationError(
                f"events[{idx}] leaves an uncovered gap between beat {cursor} and beat {onset_f}; include explicit rests"
            )

        start_bar = int((onset_f + _BEAT_EPSILON) // beats_per_bar)
        end_bar = int((onset_f + duration_f - _BEAT_EPSILON) // beats_per_bar)
        if start_bar != end_bar:
            raise ContentValidationError(
                f"events[{idx}] crosses barline ({onset_f}..{onset_f + duration_f}); ties across barlines are not supported in V1"
            )

        if kind == "note":
            pitch = item.get("pitch")
            if not _is_strict_int(pitch) or not (0 <= pitch <= 127):
                raise ContentValidationError(f"events[{idx}].pitch must be an integer in 0..127, got {pitch!r}")
            spelling = item.get("spelling")
            if not isinstance(spelling, str) or not spelling.strip():
                raise ContentValidationError(f"events[{idx}].spelling must be a non-empty string")
            try:
                expected_midi = parse_spelling_to_midi(spelling)
            except ValueError as exc:
                raise ContentValidationError(f"events[{idx}]: {exc}") from exc
            if expected_midi != pitch:
                raise ContentValidationError(
                    f"events[{idx}] pitch/spelling mismatch: pitch={pitch} but spelling={spelling!r} maps to MIDI {expected_midi}"
                )
            fingering = item.get("fingering")
            if fingering is not None:
                if not _is_strict_int(fingering) or not (1 <= fingering <= 5):
                    raise ContentValidationError(f"events[{idx}].fingering must be an integer 1..5, got {fingering!r}")
            parsed_events.append(
                NoteContentEvent(
                    kind="note",
                    pitch=pitch,
                    spelling=spelling,
                    onset_beats=round(onset_f, 6),
                    duration_beats=round(duration_f, 6),
                    fingering=fingering,
                )
            )
        else:
            parsed_events.append(
                RestContentEvent(
                    kind="rest",
                    onset_beats=round(onset_f, 6),
                    duration_beats=round(duration_f, 6),
                )
            )

        cursor = round(onset_f + duration_f, 6)
        event_boundaries.add(cursor)

    # Complete bar coverage check (must end on a full 4/4 bar boundary)
    bar_remainder = cursor % beats_per_bar
    if bar_remainder > _BEAT_EPSILON and abs(bar_remainder - beats_per_bar) > _BEAT_EPSILON:
        raise ContentValidationError(
            f"events total duration {cursor} beats does not fill complete 4/4 bars (remainder {bar_remainder})"
        )

    # Validate phrases
    raw_phrases = payload.get("phrases")
    if not isinstance(raw_phrases, list) or not raw_phrases:
        raise ContentValidationError("phrases must be a non-empty list")

    parsed_phrases: list[PhraseBoundary] = []
    seen_phrase_ids: set[str] = set()
    prev_end = -1.0

    def _on_boundary(beat: float) -> bool:
        return any(abs(beat - b) <= _BEAT_EPSILON for b in event_boundaries)

    for idx, p in enumerate(raw_phrases):
        if not isinstance(p, dict):
            raise ContentValidationError(f"phrases[{idx}] must be an object")
        pid = _require_non_empty_str(p, "id")
        if pid in seen_phrase_ids:
            raise ContentValidationError(f"duplicate phrase id {pid!r}")
        seen_phrase_ids.add(pid)

        start_beat = p.get("start_beat")
        end_beat = p.get("end_beat")
        if not _is_finite_number(start_beat) or not _is_finite_number(end_beat):
            raise ContentValidationError(f"phrases[{idx}] start_beat and end_beat must be finite numbers")
        sb = float(start_beat)
        eb = float(end_beat)
        if sb < 0 or eb > cursor + _BEAT_EPSILON or sb >= eb:
            raise ContentValidationError(
                f"phrases[{idx}] invalid beat range [{sb}, {eb}] for piece length {cursor}"
            )
        if prev_end >= 0 and sb < prev_end - _BEAT_EPSILON:
            raise ContentValidationError(
                f"phrases[{idx}] overlaps or is out of order: start_beat={sb} < previous end_beat={prev_end}"
            )
        if not _on_boundary(sb) or not _on_boundary(eb):
            raise ContentValidationError(
                f"phrases[{idx}] boundaries [{sb}, {eb}] must align with event boundaries"
            )
        title_opt = p.get("title_he")
        if title_opt is not None and (not isinstance(title_opt, str) or not title_opt.strip()):
            raise ContentValidationError(f"phrases[{idx}].title_he must be a non-empty string when provided")

        parsed_phrases.append(
            PhraseBoundary(
                id=pid,
                start_beat=round(sb, 6),
                end_beat=round(eb, 6),
                title_he=title_opt.strip() if isinstance(title_opt, str) else None,
            )
        )
        prev_end = eb

    return PieceV1(
        schema_version=int(schema_version),
        id=piece_id,
        revision=int(revision),
        title_he=title_he,
        source=source,
        license=license_str,
        tempo_bpm=float(tempo_bpm),
        meter=meter,
        clef=str(clef),
        hand=str(hand),
        events=tuple(parsed_events),
        phrases=tuple(parsed_phrases),
    )


def load_piece_file(path: str | Path) -> PieceV1:
    """Load and strictly validate a PieceV1 JSON file from disk."""
    file_path = Path(path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContentValidationError(f"failed to read piece file {file_path}: {exc}") from exc
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ContentValidationError(f"invalid JSON in {file_path}: {exc}") from exc
    return validate_piece_payload(payload)
