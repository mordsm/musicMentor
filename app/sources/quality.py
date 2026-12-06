"""Quality checks for canonical melody source outputs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.melody.models import Melody


class SourceQualitySeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class SourceQualityIssue:
    severity: SourceQualitySeverity
    code: str
    melody_id: str | None
    message: str


def validate_melody_source(melodies: list[Melody]) -> tuple[SourceQualityIssue, ...]:
    issues: list[SourceQualityIssue] = []
    issues.extend(_duplicate_id_issues(melodies))
    issues.extend(_duplicate_sequence_issues(melodies))

    for melody in melodies:
        issues.extend(_melody_issues(melody))

    return tuple(issues)


def format_quality_report(issues: tuple[SourceQualityIssue, ...]) -> str:
    if not issues:
        return "No source quality issues found."
    return "\n".join(
        f"{issue.severity.value} {issue.code} {issue.melody_id or '-'} {issue.message}"
        for issue in issues
    )


def has_quality_errors(issues: tuple[SourceQualityIssue, ...]) -> bool:
    return any(issue.severity == SourceQualitySeverity.ERROR for issue in issues)


def _melody_issues(melody: Melody) -> list[SourceQualityIssue]:
    issues = []
    if not melody.melody_id.strip():
        issues.append(_issue(SourceQualitySeverity.ERROR, "missing_id", melody.melody_id, "Melody id is empty."))
    if not melody.title.strip():
        issues.append(_issue(SourceQualitySeverity.WARNING, "missing_title", melody.melody_id, "Melody title is empty."))
    if not melody.source.strip():
        issues.append(_issue(SourceQualitySeverity.WARNING, "missing_source", melody.melody_id, "Melody source is empty."))
    if len(melody.notes) < 3:
        issues.append(
            _issue(
                SourceQualitySeverity.ERROR,
                "too_few_notes",
                melody.melody_id,
                "Melody must contain at least three notes for matching.",
            )
        )
    if any(note.pitch < 0 or note.pitch > 127 for note in melody.notes):
        issues.append(_issue(SourceQualitySeverity.ERROR, "pitch_out_of_range", melody.melody_id, "Pitch must be 0..127."))
    if len(melody.notes) >= 4 and not melody.ngrams:
        issues.append(_issue(SourceQualitySeverity.WARNING, "missing_ngrams", melody.melody_id, "No n-grams were generated."))
    return issues


def _duplicate_id_issues(melodies: list[Melody]) -> list[SourceQualityIssue]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for melody in melodies:
        if melody.melody_id in seen:
            duplicates.add(melody.melody_id)
        seen.add(melody.melody_id)
    return [
        _issue(SourceQualitySeverity.ERROR, "duplicate_id", melody_id, "Melody id appears more than once.")
        for melody_id in sorted(duplicates)
    ]


def _duplicate_sequence_issues(melodies: list[Melody]) -> list[SourceQualityIssue]:
    by_sequence: dict[tuple[int, ...], list[str]] = {}
    for melody in melodies:
        by_sequence.setdefault(melody.pitches, []).append(melody.melody_id)

    issues = []
    for sequence_ids in by_sequence.values():
        if len(sequence_ids) > 1:
            issues.append(
                _issue(
                    SourceQualitySeverity.WARNING,
                    "duplicate_pitch_sequence",
                    ",".join(sorted(sequence_ids)),
                    "Multiple melodies have identical pitch sequences.",
                )
            )
    return issues


def _issue(
    severity: SourceQualitySeverity,
    code: str,
    melody_id: str | None,
    message: str,
) -> SourceQualityIssue:
    return SourceQualityIssue(severity=severity, code=code, melody_id=melody_id, message=message)

