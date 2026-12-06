"""Learning observations derived from performance analysis."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.performance.alignment import AlignmentEvent, AlignmentEventType, PerformanceAlignment

TIMING_DEVIATION_THRESHOLD = 0.2


class LearningProblemType(StrEnum):
    PITCH_ERROR = "pitch_error"
    MISSING_NOTE = "missing_note"
    EXTRA_NOTE = "extra_note"
    TIMING_DEVIATION = "timing_deviation"


@dataclass(frozen=True)
class LearningObservation:
    melody_id: str
    performance_id: str
    problem_type: LearningProblemType
    location: str
    severity: float
    source_event_type: str
    details: dict[str, object]


def observations_from_alignment(alignment: PerformanceAlignment) -> tuple[LearningObservation, ...]:
    observations: list[LearningObservation] = []
    for event in alignment.events:
        observations.extend(_observations_from_event(alignment, event))
    return tuple(observations)


def _observations_from_event(
    alignment: PerformanceAlignment,
    event: AlignmentEvent,
) -> tuple[LearningObservation, ...]:
    if event.event_type == AlignmentEventType.CORRECT:
        timing_observation = _timing_observation(alignment, event)
        return (timing_observation,) if timing_observation is not None else ()

    if event.event_type == AlignmentEventType.WRONG:
        observations = [
            LearningObservation(
                melody_id=alignment.reference_melody_id,
                performance_id=alignment.performed_melody_id,
                problem_type=LearningProblemType.PITCH_ERROR,
                location=_location(event),
                severity=_pitch_severity(event.pitch_delta),
                source_event_type=event.event_type.value,
                details={
                    "reference_pitch": event.reference_note.pitch if event.reference_note else None,
                    "performed_pitch": event.performed_note.pitch if event.performed_note else None,
                    "pitch_delta": event.pitch_delta,
                },
            )
        ]
        timing_observation = _timing_observation(alignment, event)
        if timing_observation is not None:
            observations.append(timing_observation)
        return tuple(observations)

    if event.event_type == AlignmentEventType.MISSING:
        return (
            LearningObservation(
                melody_id=alignment.reference_melody_id,
                performance_id=alignment.performed_melody_id,
                problem_type=LearningProblemType.MISSING_NOTE,
                location=_location(event),
                severity=0.8,
                source_event_type=event.event_type.value,
                details={"reference_pitch": event.reference_note.pitch if event.reference_note else None},
            ),
        )

    return (
        LearningObservation(
            melody_id=alignment.reference_melody_id,
            performance_id=alignment.performed_melody_id,
            problem_type=LearningProblemType.EXTRA_NOTE,
            location=_location(event),
            severity=0.6,
            source_event_type=event.event_type.value,
            details={"performed_pitch": event.performed_note.pitch if event.performed_note else None},
        ),
    )


def _timing_observation(
    alignment: PerformanceAlignment,
    event: AlignmentEvent,
) -> LearningObservation | None:
    if event.timing_delta is None or abs(event.timing_delta) < TIMING_DEVIATION_THRESHOLD:
        return None
    return LearningObservation(
        melody_id=alignment.reference_melody_id,
        performance_id=alignment.performed_melody_id,
        problem_type=LearningProblemType.TIMING_DEVIATION,
        location=_location(event),
        severity=min(1.0, round(abs(event.timing_delta), 4)),
        source_event_type=event.event_type.value,
        details={"timing_delta": event.timing_delta},
    )


def _pitch_severity(pitch_delta: int | None) -> float:
    if pitch_delta is None:
        return 0.5
    return min(1.0, round(abs(pitch_delta) / 12, 4))


def _location(event: AlignmentEvent) -> str:
    if event.reference_index is not None:
        return f"note_{event.reference_index + 1}"
    if event.performed_index is not None:
        return f"performed_note_{event.performed_index + 1}"
    return "unknown"

