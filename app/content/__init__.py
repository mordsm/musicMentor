"""Content layer: PieceV1 single-source musical schema, loader, and projections."""

from __future__ import annotations

from pathlib import Path

from app.content.projections import (
    SegmentRef,
    duration_beats_to_vexflow,
    piece_to_melody,
    piece_to_ui_payload,
    slice_piece_events,
    slice_segment_notes,
)
from app.content.schema import (
    ContentEvent,
    ContentValidationError,
    NoteContentEvent,
    PhraseBoundary,
    PieceV1,
    RestContentEvent,
    load_piece_file,
    validate_piece_payload,
)
from app.content.spelling import hebrew_name_from_spelling, parse_spelling, parse_spelling_to_midi, spelling_to_vexflow

DEFAULT_CONTENT_DIR = Path(__file__).resolve().parents[2] / "data" / "content" / "pieces"
DEFAULT_FIRST_PIECE_PATH = DEFAULT_CONTENT_DIR / "mary_had_a_little_lamb_v1.json"


def load_default_piece() -> PieceV1:
    """Load and validate the default MVP first piece (Mary Had a Little Lamb)."""
    return load_piece_file(DEFAULT_FIRST_PIECE_PATH)


_CANONICAL_PIECE_ORDER: tuple[str, ...] = (
    "mary_had_a_little_lamb_c_major_rh",
    "ode_to_joy_c_major_rh",
    "yonatan_hakatan_c_major_rh",
    "twinkle_twinkle_c_major_rh",
    "jingle_bells_c_major_rh",
    "london_bridge_c_major_rh",
    "when_the_saints_c_major_rh",
    "oh_susanna_c_major_rh",
    "aura_lee_c_major_rh",
    "old_macdonald_c_major_rh",
    "row_your_boat_c_major_rh",
    "go_tell_aunt_rhody_c_major_rh",
    "new_world_symphony_c_major_rh",
    "vivaldi_spring_c_major_rh",
    "uga_uga_c_major_rh",
    "camptown_races_c_major_rh",
    "tech_01_finger_independence_rh",
    "tech_02_c_major_scale_thumb_under_rh",
    "tech_03_reaching_la_stretch_shift_rh",
    "tech_04_chords_c_f_g_am_rh",
    "tech_05_rhythm_durations_rests_rh",
    "tech_06_intervals_and_f_sharp_rh",
)


def list_content_pieces(directory: Path | None = None) -> tuple[PieceV1, ...]:
    """Load and validate all PieceV1 JSON files in pedagogical catalog order."""
    root = directory or DEFAULT_CONTENT_DIR
    if not root.exists():
        return ()
    loaded = [load_piece_file(path) for path in sorted(root.glob("*.json"))]
    order_index = {pid: idx for idx, pid in enumerate(_CANONICAL_PIECE_ORDER)}
    loaded.sort(key=lambda piece: (order_index.get(piece.id, len(_CANONICAL_PIECE_ORDER)), piece.id))
    return tuple(loaded)


__all__ = [
    "ContentEvent",
    "ContentValidationError",
    "DEFAULT_CONTENT_DIR",
    "DEFAULT_FIRST_PIECE_PATH",
    "NoteContentEvent",
    "PhraseBoundary",
    "PieceV1",
    "RestContentEvent",
    "SegmentRef",
    "duration_beats_to_vexflow",
    "hebrew_name_from_spelling",
    "list_content_pieces",
    "load_default_piece",
    "load_piece_file",
    "parse_spelling",
    "parse_spelling_to_midi",
    "piece_to_melody",
    "piece_to_ui_payload",
    "slice_piece_events",
    "slice_segment_notes",
    "spelling_to_vexflow",
    "validate_piece_payload",
]
