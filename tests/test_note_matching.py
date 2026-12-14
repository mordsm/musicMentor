from app.evaluation.note_matching import match_notes
from app.melody.models import NoteEvent


def test_maximum_matching_avoids_greedy_undercount():
    expected = (NoteEvent(60, .1), NoteEvent(60, .2))
    actual = (NoteEvent(60, 0), NoteEvent(60, .11))
    assert match_notes(expected, actual, .11) == ((0, 0), (1, 1))


def test_matches_only_same_pitch_and_closest_when_count_equal():
    expected = (NoteEvent(60, 1),)
    actual = (NoteEvent(60, 1.1), NoteEvent(61, 1), NoteEvent(60, 1.01))
    assert match_notes(expected, actual, .2) == ((0, 2),)
