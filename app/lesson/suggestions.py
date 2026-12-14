"""Propose a small section around a reliably located pitch or missing-note error."""
from dataclasses import dataclass
from app.api.exercise import ExerciseStatus
from app.performance.alignment import AlignmentEventType


@dataclass(frozen=True)
class SectionSuggestion:
    first: int
    last: int
    target: int


def suggest_section(result, note_count, *, radius=1):
    if radius < 0:
        raise ValueError("radius must not be negative")
    if result.status != ExerciseStatus.READY or result.alignment is None:
        return None
    for event in result.alignment.events:
        if event.event_type in (AlignmentEventType.WRONG, AlignmentEventType.MISSING) and event.reference_index is not None:
            target = event.reference_index + 1
            if not 1 <= target <= note_count:
                raise ValueError("alignment does not match the exercise")
            return SectionSuggestion(max(1, target - radius), min(note_count, target + radius), target)
    return None
