"""Progress Model events from completed practice work."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class PracticeCompletionEvent:
    session_id: str
    item_id: str
    melody_id: str
    performance_id: str
    completed: bool
    attempts: int
    created_at: datetime = datetime.now(UTC)

    @property
    def was_successful(self) -> bool:
        return self.completed and self.attempts > 0


class InMemoryProgressEventStore:
    def __init__(self) -> None:
        self._events: list[PracticeCompletionEvent] = []

    def record(self, event: PracticeCompletionEvent) -> None:
        if event.attempts < 0:
            raise ValueError("attempts must not be negative")
        self._events.append(event)

    def list_events(self) -> tuple[PracticeCompletionEvent, ...]:
        return tuple(self._events)

