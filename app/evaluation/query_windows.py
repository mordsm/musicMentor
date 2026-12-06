"""Query-window helpers for long melody benchmarks."""

from __future__ import annotations

from app.melody.models import Melody


def melody_query_window(melody: Melody, *, max_notes: int = 32, start_index: int = 0) -> Melody:
    if max_notes <= 1:
        raise ValueError("max_notes must be greater than 1")
    if start_index < 0:
        raise ValueError("start_index must be non-negative")
    if len(melody.notes) <= max_notes:
        notes = melody.notes
        actual_start = 0
    else:
        actual_start = min(start_index, len(melody.notes) - max_notes)
        notes = melody.notes[actual_start : actual_start + max_notes]
    return Melody.from_notes(
        melody_id=f"{melody.melody_id}_window_{actual_start}_{len(notes)}",
        title=f"{melody.title} (window)",
        notes=tuple(notes),
        composer=melody.composer,
        source="query_window",
        metadata={
            "reference_melody_id": melody.melody_id,
            "mutation_type": "query_window",
            "source_start_index": actual_start,
            "window_note_count": len(notes),
        },
    )


def melody_query_windows(melodies: list[Melody], *, max_notes: int = 32, windows_per_melody: int = 2) -> list[Melody]:
    if windows_per_melody <= 0:
        raise ValueError("windows_per_melody must be positive")
    windows = []
    for melody in melodies:
        starts = _window_starts(len(melody.notes), max_notes=max_notes, windows_per_melody=windows_per_melody)
        for start in starts:
            windows.append(melody_query_window(melody, max_notes=max_notes, start_index=start))
    return windows


def _window_starts(note_count: int, *, max_notes: int, windows_per_melody: int) -> tuple[int, ...]:
    if note_count <= max_notes:
        return (0,)
    last_start = note_count - max_notes
    if windows_per_melody == 1:
        return (0,)
    return tuple(round(index * last_start / (windows_per_melody - 1)) for index in range(windows_per_melody))
