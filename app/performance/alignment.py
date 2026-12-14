"""Note-level alignment between a reference melody and a user performance."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from statistics import median

from app.melody.models import Melody, NoteEvent

DELETE_COST = 1.0
INSERT_COST = 1.0
SUBSTITUTE_COST = 1.0


class AlignmentEventType(StrEnum):
    CORRECT = "correct"
    WRONG = "wrong"
    MISSING = "missing"
    EXTRA = "extra"


@dataclass(frozen=True)
class AlignmentEvent:
    event_type: AlignmentEventType
    reference_index: int | None
    performed_index: int | None
    reference_note: NoteEvent | None
    performed_note: NoteEvent | None
    pitch_delta: int | None = None
    timing_delta: float | None = None  # Legacy duration difference, in seconds.
    onset_delta: float | None = None  # Tempo-adjusted onset difference, in seconds.


@dataclass(frozen=True)
class PerformanceAlignment:
    reference_melody_id: str
    performed_melody_id: str
    events: tuple[AlignmentEvent, ...]

    @property
    def correct_count(self) -> int:
        return count_events(self.events, AlignmentEventType.CORRECT)

    @property
    def wrong_count(self) -> int:
        return count_events(self.events, AlignmentEventType.WRONG)

    @property
    def missing_count(self) -> int:
        return count_events(self.events, AlignmentEventType.MISSING)

    @property
    def extra_count(self) -> int:
        return count_events(self.events, AlignmentEventType.EXTRA)


def align_performance(reference: Melody, performed: Melody) -> PerformanceAlignment:
    """Align performed notes to a confirmed reference melody."""

    operations = _edit_operations(reference.notes, performed.notes)
    events = tuple(_operation_to_event(operation, reference.notes, performed.notes) for operation in operations)
    events = _with_onset_deltas(events)
    return PerformanceAlignment(
        reference_melody_id=reference.melody_id,
        performed_melody_id=performed.melody_id,
        events=events,
    )


def _with_onset_deltas(events: tuple[AlignmentEvent, ...]) -> tuple[AlignmentEvent, ...]:
    # Estimate a global tempo from matched pitches; fewer than three cannot
    # distinguish a local timing error from a different overall tempo.
    matched = [event for event in events if event.event_type == AlignmentEventType.CORRECT]
    if len(matched) < 3:
        return events
    intervals = []
    for first, second in zip(matched, matched[1:]):
        ref = second.reference_note.start_time - first.reference_note.start_time
        actual = second.performed_note.start_time - first.performed_note.start_time
        if ref > 0 and actual > 0:
            intervals.append(actual / ref)
    if len(intervals) < 2:
        return events
    scale = median(intervals)
    offsets = [event.performed_note.start_time - scale * event.reference_note.start_time for event in matched]
    offset = median(offsets)
    return tuple(
        replace(event, onset_delta=round(event.performed_note.start_time - (offset + scale * event.reference_note.start_time), 4))
        if event.reference_note is not None and event.performed_note is not None else event
        for event in events
    )


def count_events(events: tuple[AlignmentEvent, ...], event_type: AlignmentEventType) -> int:
    return sum(1 for event in events if event.event_type == event_type)


def _edit_operations(
    reference: tuple[NoteEvent, ...],
    performed: tuple[NoteEvent, ...],
) -> list[tuple[str, int | None, int | None]]:
    rows = len(reference) + 1
    cols = len(performed) + 1
    costs = [[0.0] * cols for _ in range(rows)]

    for row in range(1, rows):
        costs[row][0] = row * DELETE_COST
    for col in range(1, cols):
        costs[0][col] = col * INSERT_COST

    for row in range(1, rows):
        for col in range(1, cols):
            substitute_cost = 0.0 if reference[row - 1].pitch == performed[col - 1].pitch else SUBSTITUTE_COST
            costs[row][col] = min(
                costs[row - 1][col - 1] + substitute_cost,
                costs[row - 1][col] + DELETE_COST,
                costs[row][col - 1] + INSERT_COST,
            )

    operations: list[tuple[str, int | None, int | None]] = []
    row = len(reference)
    col = len(performed)
    while row > 0 or col > 0:
        if row > 1 and col > 0 and reference[row - 2].pitch == performed[col - 1].pitch:
            if costs[row][col] == costs[row - 1][col] + DELETE_COST:
                operations.append(("delete", row - 1, None))
                row -= 1
                continue

        if row > 0 and col > 1 and reference[row - 1].pitch == performed[col - 2].pitch:
            if costs[row][col] == costs[row][col - 1] + INSERT_COST:
                operations.append(("insert", None, col - 1))
                col -= 1
                continue

        if row > 0 and col > 0:
            substitute_cost = 0.0 if reference[row - 1].pitch == performed[col - 1].pitch else SUBSTITUTE_COST
            if costs[row][col] == costs[row - 1][col - 1] + substitute_cost:
                operations.append(("match" if substitute_cost == 0 else "substitute", row - 1, col - 1))
                row -= 1
                col -= 1
                continue

        if row > 0 and costs[row][col] == costs[row - 1][col] + DELETE_COST:
            operations.append(("delete", row - 1, None))
            row -= 1
            continue

        operations.append(("insert", None, col - 1))
        col -= 1

    operations.reverse()
    return operations


def _operation_to_event(
    operation: tuple[str, int | None, int | None],
    reference: tuple[NoteEvent, ...],
    performed: tuple[NoteEvent, ...],
) -> AlignmentEvent:
    operation_type, reference_index, performed_index = operation
    reference_note = reference[reference_index] if reference_index is not None else None
    performed_note = performed[performed_index] if performed_index is not None else None

    if operation_type == "match":
        return AlignmentEvent(
            event_type=AlignmentEventType.CORRECT,
            reference_index=reference_index,
            performed_index=performed_index,
            reference_note=reference_note,
            performed_note=performed_note,
            pitch_delta=0,
            timing_delta=_timing_delta(reference_note, performed_note),
        )
    if operation_type == "substitute":
        return AlignmentEvent(
            event_type=AlignmentEventType.WRONG,
            reference_index=reference_index,
            performed_index=performed_index,
            reference_note=reference_note,
            performed_note=performed_note,
            pitch_delta=performed_note.pitch - reference_note.pitch if reference_note and performed_note else None,
            timing_delta=_timing_delta(reference_note, performed_note),
        )
    if operation_type == "delete":
        return AlignmentEvent(
            event_type=AlignmentEventType.MISSING,
            reference_index=reference_index,
            performed_index=None,
            reference_note=reference_note,
            performed_note=None,
        )
    return AlignmentEvent(
        event_type=AlignmentEventType.EXTRA,
        reference_index=None,
        performed_index=performed_index,
        reference_note=None,
        performed_note=performed_note,
    )


def _timing_delta(reference_note: NoteEvent | None, performed_note: NoteEvent | None) -> float | None:
    if reference_note is None or performed_note is None:
        return None
    return round(performed_note.duration - reference_note.duration, 4)
