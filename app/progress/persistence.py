"""Persistence boundary for progress JSON records."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from app.common.json_store import read_json, write_json
from app.progress.events import PracticeCompletionEvent
from app.progress.summary import MelodyProgressSummary


def practice_completion_event_to_dict(event: PracticeCompletionEvent) -> dict[str, Any]:
    return {
        "session_id": event.session_id,
        "item_id": event.item_id,
        "melody_id": event.melody_id,
        "performance_id": event.performance_id,
        "completed": event.completed,
        "attempts": event.attempts,
        "created_at": event.created_at.isoformat(),
    }


def practice_completion_event_from_dict(payload: dict[str, Any]) -> PracticeCompletionEvent:
    return PracticeCompletionEvent(
        session_id=str(payload["session_id"]),
        item_id=str(payload["item_id"]),
        melody_id=str(payload["melody_id"]),
        performance_id=str(payload["performance_id"]),
        completed=bool(payload["completed"]),
        attempts=int(payload["attempts"]),
        created_at=datetime.fromisoformat(str(payload["created_at"])),
    )


def melody_progress_summary_to_dict(summary: MelodyProgressSummary) -> dict[str, Any]:
    return {
        "melody_id": summary.melody_id,
        "event_count": summary.event_count,
        "completed_count": summary.completed_count,
        "total_attempts": summary.total_attempts,
        "success_rate": summary.success_rate,
    }


def save_progress_events(path: str | Path, events: tuple[PracticeCompletionEvent, ...]) -> None:
    write_json(path, [practice_completion_event_to_dict(event) for event in events])


def load_progress_events(path: str | Path) -> tuple[PracticeCompletionEvent, ...]:
    payload = read_json(path)
    if not isinstance(payload, list):
        raise ValueError("progress events record must be a JSON array")
    return tuple(practice_completion_event_from_dict(item) for item in payload)


def save_progress_summaries(path: str | Path, summaries: tuple[MelodyProgressSummary, ...]) -> None:
    write_json(path, [melody_progress_summary_to_dict(summary) for summary in summaries])

