"""Progress summaries from practice completion events."""

from __future__ import annotations

from dataclasses import dataclass

from app.progress.events import PracticeCompletionEvent


@dataclass(frozen=True)
class MelodyProgressSummary:
    melody_id: str
    event_count: int
    completed_count: int
    total_attempts: int
    success_rate: float


def summarize_progress_by_melody(
    events: tuple[PracticeCompletionEvent, ...],
) -> tuple[MelodyProgressSummary, ...]:
    grouped: dict[str, list[PracticeCompletionEvent]] = {}
    for event in events:
        grouped.setdefault(event.melody_id, []).append(event)

    summaries = []
    for melody_id, melody_events in sorted(grouped.items()):
        event_count = len(melody_events)
        completed_count = sum(1 for event in melody_events if event.completed)
        total_attempts = sum(event.attempts for event in melody_events)
        success_rate = completed_count / event_count if event_count else 0.0
        summaries.append(
            MelodyProgressSummary(
                melody_id=melody_id,
                event_count=event_count,
                completed_count=completed_count,
                total_attempts=total_attempts,
                success_rate=round(success_rate, 4),
            )
        )

    return tuple(summaries)

