"""API data contracts for note-based recognition."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class NoteInput:
    pitch: int
    duration: float = 1.0
    start_time: float | None = None
    confidence: float = 1.0


@dataclass(frozen=True)
class IdentifyNotesRequest:
    notes: tuple[NoteInput, ...]
    query_id: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)
    query_window: "QueryWindowOptions" = field(default_factory=lambda: QueryWindowOptions())


@dataclass(frozen=True)
class QueryWindowOptions:
    enabled: bool = False
    max_notes: int = 24
    min_trigger_notes: int = 48


@dataclass(frozen=True)
class IdentifyMatch:
    melody_id: str
    title: str
    score: float
    rank: int
    interval_score: float
    contour_score: float
    rhythm_score: float
    alignment_score: float
    pitch_score: float = 0.0
    pitch_class_score: float = 0.0
    location_score: float = 0.0


@dataclass(frozen=True)
class IdentifyNotesResponse:
    query_id: str
    matches: tuple[IdentifyMatch, ...]
    retrieved_count: int
    latency_ms: float
    needs_confirmation: bool = False
    ambiguity_group: tuple[IdentifyMatch, ...] = ()
    search_strategy: str = "full_query"
    fallback_used: bool = False
    window_note_count: int | None = None
    window_start_index: int | None = None
