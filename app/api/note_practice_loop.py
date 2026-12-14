"""Facade for the note-based MusicMentor product loop."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.api.identify_notes import identify_notes, request_to_melody
from app.api.models import IdentifyMatch, IdentifyNotesRequest, IdentifyNotesResponse
from app.learning import LearningObservation, observations_from_alignment
from app.melody.models import Melody
from app.performance import PerformanceAnalysisGate, PerformanceAnalysisStatus, align_performance, prepare_performance_analysis
from app.performance.alignment import AlignmentEvent, PerformanceAlignment
from app.practice import (
    PracticeReadinessDecision,
    PracticeSession,
    create_practice_session,
    decide_practice_readiness,
    recommendations_from_observations,
)


class NotePracticeLoopStatus(StrEnum):
    READY = "ready"
    NEEDS_CONFIRMATION = "needs_confirmation"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class NotePracticeLoopResult:
    status: NotePracticeLoopStatus
    identify_response: IdentifyNotesResponse
    readiness: PracticeReadinessDecision
    performance_gate: PerformanceAnalysisGate
    alignment: PerformanceAlignment | None
    observations: tuple[LearningObservation, ...]
    practice_session: PracticeSession | None


def run_note_practice_loop(
    request: IdentifyNotesRequest,
    *,
    melodies: list[Melody],
) -> NotePracticeLoopResult:
    identify_response = identify_notes(request, melodies=melodies)
    readiness = decide_practice_readiness(identify_response)
    performance_gate = prepare_performance_analysis(readiness)

    if performance_gate.status == PerformanceAnalysisStatus.NEEDS_MELODY_CONFIRMATION:
        return _stopped_result(NotePracticeLoopStatus.NEEDS_CONFIRMATION, identify_response, readiness, performance_gate)
    if performance_gate.status == PerformanceAnalysisStatus.NO_MATCH:
        return _stopped_result(NotePracticeLoopStatus.NO_MATCH, identify_response, readiness, performance_gate)

    reference = _find_reference_melody(melodies, performance_gate.melody_id)
    performed = request_to_melody(request, query_id=identify_response.query_id)
    alignment = align_performance(reference, performed)
    observations = observations_from_alignment(alignment)
    recommendations = recommendations_from_observations(observations)
    session = create_practice_session(
        recommendations,
        melody_id=reference.melody_id,
        performance_id=performed.melody_id,
    )

    return NotePracticeLoopResult(
        status=NotePracticeLoopStatus.READY,
        identify_response=identify_response,
        readiness=readiness,
        performance_gate=performance_gate,
        observations=observations,
        alignment=alignment,
        practice_session=session,
    )


def note_practice_loop_result_to_dict(result: NotePracticeLoopResult) -> dict[str, object]:
    return {
        "status": result.status.value,
        "identify": {
            "query_id": result.identify_response.query_id,
            "retrieved_count": result.identify_response.retrieved_count,
            "latency_ms": result.identify_response.latency_ms,
            "needs_confirmation": result.identify_response.needs_confirmation,
            "search_strategy": result.identify_response.search_strategy,
            "fallback_used": result.identify_response.fallback_used,
            "window_note_count": result.identify_response.window_note_count,
            "window_start_index": result.identify_response.window_start_index,
            "matches": [_match_to_dict(match) for match in result.identify_response.matches],
            "ambiguity_group": [_match_to_dict(match) for match in result.identify_response.ambiguity_group],
        },
        "readiness": {
            "action": result.readiness.action.value,
            "reason": result.readiness.reason,
            "selected_match": _match_to_dict(result.readiness.selected_match)
            if result.readiness.selected_match is not None
            else None,
            "confirmation_options": [_match_to_dict(match) for match in result.readiness.confirmation_options],
        },
        "performance_gate": {
            "status": result.performance_gate.status.value,
            "melody_id": result.performance_gate.melody_id,
            "reason": result.performance_gate.reason,
        },
        "observations": [
            {
                "melody_id": observation.melody_id,
                "performance_id": observation.performance_id,
                "problem_type": observation.problem_type.value,
                "location": observation.location,
                "severity": observation.severity,
                "source_event_type": observation.source_event_type,
                "details": observation.details,
            }
            for observation in result.observations
        ],
        "alignment": _alignment_to_dict(result.alignment),
        "practice_session": _practice_session_to_dict(result.practice_session)
        if result.practice_session is not None
        else None,
    }


def _match_to_dict(match: IdentifyMatch) -> dict[str, object]:
    return {
        "melody_id": match.melody_id,
        "title": match.title,
        "score": match.score,
        "rank": match.rank,
        "interval_score": match.interval_score,
        "contour_score": match.contour_score,
        "rhythm_score": match.rhythm_score,
        "alignment_score": match.alignment_score,
        "pitch_score": match.pitch_score,
        "pitch_class_score": match.pitch_class_score,
        "location_score": match.location_score,
    }


def _alignment_to_dict(alignment: PerformanceAlignment | None) -> dict[str, object] | None:
    if alignment is None:
        return None
    return {
        "reference_melody_id": alignment.reference_melody_id,
        "performed_melody_id": alignment.performed_melody_id,
        "correct_count": alignment.correct_count,
        "wrong_count": alignment.wrong_count,
        "missing_count": alignment.missing_count,
        "extra_count": alignment.extra_count,
        "events": [_alignment_event_to_dict(event) for event in alignment.events],
    }


def _alignment_event_to_dict(event: AlignmentEvent) -> dict[str, object]:
    return {
        "event_type": event.event_type.value,
        "reference_index": event.reference_index,
        "performed_index": event.performed_index,
        "reference_note": _note_to_dict(event.reference_note),
        "performed_note": _note_to_dict(event.performed_note),
        "pitch_delta": event.pitch_delta,
        "timing_delta": event.timing_delta,
        "onset_delta": event.onset_delta,
    }


def _note_to_dict(note: object | None) -> dict[str, object] | None:
    if note is None:
        return None
    return {
        "pitch": note.pitch,
        "start_time": note.start_time,
        "duration": note.duration,
        "confidence": note.confidence,
    }


def _practice_session_to_dict(session: PracticeSession) -> dict[str, object]:
    return {
        "session_id": session.session_id,
        "melody_id": session.melody_id,
        "performance_id": session.performance_id,
        "items": [
            {
                "item_id": item.item_id,
                "order": item.order,
                "success_goal": item.success_goal,
                "recommendation": {
                    "mode": item.recommendation.mode.value,
                    "target": item.recommendation.target,
                    "priority": item.recommendation.priority,
                    "instruction": item.recommendation.instruction,
                    "reason": item.recommendation.reason,
                    "source_problem_type": item.recommendation.source_problem_type.value,
                },
            }
            for item in session.items
        ],
    }


def _stopped_result(
    status: NotePracticeLoopStatus,
    identify_response: IdentifyNotesResponse,
    readiness: PracticeReadinessDecision,
    performance_gate: PerformanceAnalysisGate,
) -> NotePracticeLoopResult:
    return NotePracticeLoopResult(
        status=status,
        identify_response=identify_response,
        readiness=readiness,
        performance_gate=performance_gate,
        alignment=None,
        observations=(),
        practice_session=None,
    )


def _find_reference_melody(melodies: list[Melody], melody_id: str | None) -> Melody:
    for melody in melodies:
        if melody.melody_id == melody_id:
            return melody
    raise ValueError(f"reference melody not found: {melody_id}")
