from app.evaluation.onset_calibration import score_notes
from app.melody.models import NoteEvent


def test_wrong_pitch_and_late_onset_do_not_count():
    expected = (NoteEvent(69, .1),)
    assert score_notes(expected, (NoteEvent(70, .1),))["matched"] == 0
    assert score_notes(expected, (NoteEvent(69, .5),))["matched"] == 0


def test_invalid_tolerance_rejected():
    import pytest
    from app.evaluation.note_matching import match_notes
    for value in (0, -1, float("nan")):
        with pytest.raises(ValueError):
            match_notes((), (), value)
