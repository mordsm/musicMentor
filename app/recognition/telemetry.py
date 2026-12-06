"""Recognition telemetry for future MelodyMatch system learning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class SearchConfirmationEvent:
    """A learner/user confirmation of an ambiguous melody recognition result."""

    query_id: str
    selected_melody_id: str
    candidate_melody_ids: tuple[str, ...]
    source: str = "identify_notes"
    created_at: datetime = datetime.now(UTC)

    @property
    def was_ambiguous(self) -> bool:
        return len(self.candidate_melody_ids) > 1


class InMemorySearchTelemetryStore:
    """Simple store for tests and early local experiments."""

    def __init__(self) -> None:
        self._events: list[SearchConfirmationEvent] = []

    def record_confirmation(self, event: SearchConfirmationEvent) -> None:
        if event.selected_melody_id not in event.candidate_melody_ids:
            raise ValueError("selected melody must be one of the candidate melodies")
        self._events.append(event)

    def list_events(self) -> tuple[SearchConfirmationEvent, ...]:
        return tuple(self._events)

