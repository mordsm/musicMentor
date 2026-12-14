from app.api.exercise import evaluate_exercise
from app.lesson.feedback import hebrew_feedback
from app.melody.models import Melody, NoteEvent


def test_feedback_identifies_expected_and_played_pitch():
    ref = Melody.from_notes("ref", "ref", (NoteEvent(60), NoteEvent(62, 1)))
    played = Melody.from_notes("played", "played", (NoteEvent(60), NoteEvent(63, 1)))
    text = hebrew_feedback(evaluate_exercise(ref, played))
    assert "תו 2" in text and "63" in text and "62" in text


def test_uncertain_input_does_not_blame_student():
    ref = Melody.from_notes("ref", "ref", (NoteEvent(60),))
    uncertain = Melody.from_notes("played", "played", (NoteEvent(61, confidence=.1),))
    assert "לנסות שוב" in hebrew_feedback(evaluate_exercise(ref, uncertain))


def test_speech_fallback_keeps_lesson_usable(monkeypatch, capsys):
    from app.lesson.delivery import deliver_feedback
    from app.speech import SpeechUnavailable
    def fail(_):
        raise SpeechUnavailable("no voice")
    assert not deliver_feedback("feedback", speech=True, speaker=fail)
    assert "feedback" in capsys.readouterr().out
