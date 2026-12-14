import pytest

from app.api.exercise import ExerciseStatus, evaluate_exercise
from app.melody.models import Melody, NoteEvent


def melody(name, notes):
    return Melody.from_notes(name, name, tuple(notes))


def test_known_exercise_generates_focused_practice_without_identification():
    reference = melody("selected", [NoteEvent(60), NoteEvent(62, 1)])
    performed = melody("attempt", [NoteEvent(60), NoteEvent(63, 1)])
    result = evaluate_exercise(reference, performed)
    assert result.status == ExerciseStatus.READY
    assert result.alignment.wrong_count == 1
    assert result.practice_session.melody_id == "selected"
    assert result.practice_session.items[0].recommendation.target == "note_2"


@pytest.mark.parametrize("notes", [[], [NoteEvent(60, confidence=0.2)], [NoteEvent(60, confidence=float('nan'))]])
def test_uncertain_or_empty_input_requests_retry_without_blame(notes):
    result = evaluate_exercise(melody("selected", [NoteEvent(60)]), melody("attempt", notes))
    assert result.status == ExerciseStatus.RETRY
    assert result.alignment is None
    assert result.observations == ()
    assert result.practice_session is None


def test_invalid_reference_and_threshold_are_rejected():
    with pytest.raises(ValueError):
        evaluate_exercise(melody("empty", []), melody("attempt", [NoteEvent(60)]))
    with pytest.raises(ValueError):
        evaluate_exercise(melody("selected", [NoteEvent(60)]), melody("attempt", [NoteEvent(60)]), minimum_confidence=float('nan'))
