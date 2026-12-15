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


def list_content_pieces(directory: Path | None = None) -> tuple[PieceV1, ...]:
    """Load and validate all PieceV1 JSON files in the content directory."""
    root = directory or DEFAULT_CONTENT_DIR
    if not root.exists():
        return ()
    return tuple(load_piece_file(path) for path in sorted(root.glob("*.json")))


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
