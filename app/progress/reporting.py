"""Text reports for Progress Model summaries."""

from __future__ import annotations

from app.progress.summary import MelodyProgressSummary


def format_progress_report(summaries: tuple[MelodyProgressSummary, ...]) -> str:
    if not summaries:
        return "No progress events found."

    lines = ["melody_id event_count completed_count total_attempts success_rate"]
    for summary in summaries:
        lines.append(
            f"{summary.melody_id} "
            f"{summary.event_count} "
            f"{summary.completed_count} "
            f"{summary.total_attempts} "
            f"{summary.success_rate:.4f}"
        )
    return "\n".join(lines)

