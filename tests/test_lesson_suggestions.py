from app.api.exercise import evaluate_exercise
from app.lesson.suggestions import suggest_section
from app.melody.models import Melody


def test_suggestion_around_wrong_note_and_edges():
    ref = Melody.from_pitches("r", "r", [60, 62, 64, 65])
    for pitches, expected in [([61, 62, 64, 65], (1, 2, 1)), ([60, 62, 64, 66], (3, 4, 4))]:
        actual = Melody.from_pitches("p", "p", pitches)
        suggestion = suggest_section(evaluate_exercise(ref, actual), 4)
        assert (suggestion.first, suggestion.last, suggestion.target) == expected


def test_no_suggestion_for_correct_or_uncertain_attempt():
    ref = Melody.from_pitches("r", "r", [60, 62, 64])
    assert suggest_section(evaluate_exercise(ref, ref), 3) is None
    empty = Melody.from_pitches("p", "p", [])
    assert suggest_section(evaluate_exercise(ref, empty), 3) is None
