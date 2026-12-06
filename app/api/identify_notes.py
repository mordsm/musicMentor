"""Direct note-identification workflow for testing MelodyMatch without audio."""

from __future__ import annotations

from uuid import uuid4

from app.api.models import IdentifyMatch, IdentifyNotesRequest, IdentifyNotesResponse
from app.api.query_windowing import search_with_adaptive_query_window
from app.melody.models import Melody, NoteEvent
from app.recognition.orchestration.search import SearchOrchestrator
from app.sources.fixtures import FixtureMelodySource


def identify_notes(
    request: IdentifyNotesRequest,
    *,
    melodies: list[Melody] | None = None,
) -> IdentifyNotesResponse:
    if not request.notes:
        raise ValueError("identify notes request must include at least one note")

    query_id = request.query_id or str(uuid4())
    query = request_to_melody(request, query_id=query_id)
    if melodies is None:
        melodies = FixtureMelodySource().load()

    orchestrator = SearchOrchestrator(melodies)
    if request.query_window.enabled:
        windowed = search_with_adaptive_query_window(
            orchestrator,
            query,
            max_window_notes=request.query_window.max_notes,
            min_window_trigger_notes=request.query_window.min_trigger_notes,
        )
    else:
        result = orchestrator.search(query)
        windowed = None
    if windowed is not None:
        result = windowed.result
    elif result.matches and result.matches[0].score.overall < 0.55:
        result = _search_with_transposition_retry(orchestrator, query)
    matches = tuple(
        IdentifyMatch(
            melody_id=match.melody.melody_id,
            title=match.melody.title,
            score=match.score.overall,
            rank=match.rank,
            interval_score=match.score.interval_score,
            contour_score=match.score.contour_score,
            rhythm_score=match.score.rhythm_score,
            alignment_score=match.score.alignment_score,
            pitch_score=match.score.pitch_score,
            pitch_class_score=match.score.pitch_class_score,
            location_score=match.score.location_score,
        )
        for match in result.matches
    )
    ambiguity_group = tuple(matches[match.rank - 1] for match in result.ambiguity_group)
    return IdentifyNotesResponse(
        query_id=query_id,
        matches=matches,
        retrieved_count=result.retrieved_count,
        latency_ms=result.latency_ms,
        needs_confirmation=result.is_ambiguous,
        ambiguity_group=ambiguity_group,
        search_strategy=windowed.strategy if windowed is not None else "full_query",
        fallback_used=windowed.fallback_used if windowed is not None else False,
        window_note_count=windowed.window_note_count if windowed is not None else None,
        window_start_index=windowed.window_start_index if windowed is not None else None,
    )


def identify_notes_response_to_dict(response: IdentifyNotesResponse) -> dict[str, object]:
    return {
        "query_id": response.query_id,
        "retrieved_count": response.retrieved_count,
        "latency_ms": response.latency_ms,
        "needs_confirmation": response.needs_confirmation,
        "search_strategy": response.search_strategy,
        "fallback_used": response.fallback_used,
        "window_note_count": response.window_note_count,
        "window_start_index": response.window_start_index,
        "matches": [_match_to_dict(match) for match in response.matches],
        "ambiguity_group": [_match_to_dict(match) for match in response.ambiguity_group],
    }


def request_to_melody(request: IdentifyNotesRequest, *, query_id: str) -> Melody:
    start_time = 0.0
    notes = []
    for note in request.notes:
        resolved_start = start_time if note.start_time is None else note.start_time
        notes.append(
            NoteEvent(
                pitch=note.pitch,
                start_time=resolved_start,
                duration=note.duration,
                confidence=note.confidence,
            )
        )
        start_time = resolved_start + note.duration

    return Melody.from_notes(
        melody_id=query_id,
        title="identify-notes query",
        notes=tuple(notes),
        source="identify_notes",
        metadata=dict(request.metadata),
    )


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


def _search_with_transposition_retry(orchestrator: SearchOrchestrator, query: Melody) -> object:
    best_result = orchestrator.search(query)
    best_score = best_result.matches[0].score.overall if best_result.matches else -1.0
    for shift in range(-5, 6):
        if shift == 0:
            continue
        shifted = Melody.from_notes(
            melody_id=f"{query.melody_id}_shift_{shift}",
            title=query.title,
            notes=tuple(
                NoteEvent(
                    pitch=note.pitch + shift,
                    start_time=note.start_time,
                    duration=note.duration,
                    confidence=note.confidence,
                )
                for note in query.notes
            ),
            source=query.source,
            composer=query.composer,
            metadata={**query.metadata, "transposition_shift": str(shift)},
        )
        candidate_result = orchestrator.search(shifted)
        candidate_score = candidate_result.matches[0].score.overall if candidate_result.matches else -1.0
        if candidate_score > best_score:
            best_score = candidate_score
            best_result = candidate_result
    return best_result
