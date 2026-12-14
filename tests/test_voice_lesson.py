from app.lesson.voice_lesson import VoiceLesson, LiveAttempt
from app.lesson.live_coach import LiveFeedback
from app.melody.models import Melody


def test_voice_lesson_intake_demonstration_correction_and_stop():
    ref = Melody.from_pitches("x", "x", [60, 62])
    spoken, demonstrations = [], []
    answers = iter(["מתחיל", "כן", "קצב", "כן", "עשר דקות", "כן"])
    correction = LiveFeedback(1, 62, 63, .95, 1.2)
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: next(answers),
                         demonstrate=lambda notes, tempo: demonstrations.append((notes, tempo)),
                         capture=lambda coach: LiveAttempt((object(),), correction, 1.2))
    lesson.intake()
    assert lesson.level == "מתחיל" and lesson.goal == "קצב"
    lesson.dispatch("הדגם")
    lesson.dispatch("תרגל")
    assert demonstrations and "62" in lesson.last_feedback and "63" in lesson.last_feedback
    assert lesson.dispatch("עצור") is False


def test_voice_lesson_no_notes_does_not_blame_student():
    ref = Melody.from_pitches("x", "x", [60])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "", demonstrate=lambda *a: None,
                         capture=lambda coach: LiveAttempt((), None, 1))
    lesson.practice()
    assert "לא זוהו" in lesson.last_feedback


def test_voice_unknown_command_is_not_executed():
    ref = Melody.from_pitches("x", "x", [60])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "", demonstrate=lambda *a: None, capture=lambda *a: None)
    assert lesson.dispatch("פקודה לא ידועה") is True
    assert "לא הבנתי" in spoken[-1]


def test_uncertain_attempt_requests_retry_without_a_correction():
    ref = Melody.from_pitches("x", "x", [60])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "", demonstrate=lambda *a: None,
                         capture=lambda coach: LiveAttempt((object(),), None, .5, True))
    lesson.practice()
    assert "לא בטוח" in lesson.last_feedback


def test_voice_attempt_keeps_distinct_detection_times():
    attempt = LiveAttempt((), None, 1.0, False, ())
    assert attempt.detection_times == ()


def test_correction_demonstrates_and_practices_focused_phrase():
    from app.melody.models import NoteEvent
    ref = Melody.from_pitches("x", "x", [60, 62, 64, 65])
    played, exercised = [], []
    attempts = iter([LiveAttempt((NoteEvent(63),), LiveFeedback(1, 62, 63, .96, .5), .5),
                     LiveAttempt((NoteEvent(60),), None, 1)])
    def capture(coach):
        exercised.append(coach.reference.pitches)
        return next(attempts)
    lesson = VoiceLesson(ref, say=lambda text: None, listen=lambda: "", demonstrate=lambda notes, tempo: played.append(tuple(n.pitch for n in notes)), capture=capture)
    lesson.practice()
    assert "זוהה" in lesson.last_feedback and "MIDI 62" in lesson.last_feedback
    assert played == [(60, 62, 64)]
    lesson.dispatch("הדגם")
    assert played == [(60, 62, 64), (60, 62, 64)]
    lesson.practice()
    assert exercised == [(60, 62, 64, 65), (60, 62, 64)]
    lesson.dispatch("תרגיל מלא")
    assert lesson.focus is None


def test_repeat_command_repeats_last_feedback_without_starting_practice():
    ref = Melody.from_pitches("x", "x", [60])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "", demonstrate=lambda *a: None,
                         capture=lambda coach: (_ for _ in ()).throw(AssertionError("unexpected capture")))
    lesson.last_feedback = "נסה שוב"
    assert lesson.dispatch("חזור.") is True
    assert spoken[-1] == "נסה שוב"


def test_segment_analysis_is_spoken_after_capture():
    from app.api.exercise import evaluate_exercise
    ref = Melody.from_pitches("x", "x", [60, 62])
    played = Melody.from_pitches("p", "p", [60, 63])
    result = evaluate_exercise(ref, played)
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "", demonstrate=lambda *a: None,
                         capture=lambda coach: LiveAttempt(played.notes, None, 1.0, analysis=result))
    lesson.practice()
    assert "63" in lesson.last_feedback and "62" in lesson.last_feedback


def test_hebrew_note_names_include_octave_and_midi():
    from app.lesson.note_names import hebrew_note_name
    assert "דו" in hebrew_note_name(60) and "MIDI 60" in hebrew_note_name(60)
    import pytest
    with pytest.raises(ValueError):
        hebrew_note_name(128)


def test_stop_during_intake_does_not_start_demonstration():
    ref = Melody.from_pitches("x", "x", [60])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: "עצור.", demonstrate=lambda *a: None, capture=lambda *a: None)
    assert lesson.intake() is False
    assert "השיעור הסתיים" in spoken[-1]


def test_segment_error_demonstrates_focused_phrase():
    from app.api.exercise import evaluate_exercise
    ref = Melody.from_pitches("x", "x", [60, 62, 64])
    played = Melody.from_pitches("p", "p", [60, 63, 64])
    shown = []
    lesson = VoiceLesson(ref, say=lambda text: None, listen=lambda: "", demonstrate=lambda notes, scale: shown.append(tuple(n.pitch for n in notes)),
                         capture=lambda coach: LiveAttempt(played.notes, None, 1, analysis=evaluate_exercise(ref, played)))
    lesson.practice()
    assert shown == [(60, 62, 64)] and lesson.focus is not None


def test_paused_lesson_does_not_practice_until_resume():
    ref = Melody.from_pitches("x", "x", [60])
    calls = []
    lesson = VoiceLesson(ref, say=lambda x: None, listen=lambda: "", demonstrate=lambda *a: None,
                         capture=lambda coach: calls.append(True) or LiveAttempt((), None, 1))
    lesson.dispatch("השהה")
    lesson.dispatch("תרגל")
    assert not calls
    lesson.dispatch("המשך")
    lesson.dispatch("תרגל")
    assert calls == [True]


def test_uncertain_segment_does_not_demonstrate_or_blame():
    from app.api.exercise import evaluate_exercise
    from app.melody.models import NoteEvent
    ref = Melody.from_pitches("x", "x", [60])
    low = Melody.from_notes("p", "p", (NoteEvent(61, confidence=.2),))
    shown = []
    lesson = VoiceLesson(ref, say=lambda text: None, listen=lambda: "", demonstrate=lambda *args: shown.append(True),
                         capture=lambda coach: LiveAttempt(low.notes, None, 1, analysis=evaluate_exercise(ref, low)))
    lesson.practice()
    assert not shown and lesson.focus is None
    assert "בביטחון" in lesson.last_feedback


def test_intake_does_not_store_unconfirmed_answers():
    ref = Melody.from_pitches("x", "x", [60])
    answers = iter(["מתחיל", "כן", "טובים", "לא", "טובים", "לא", "עשר דקות", "כן"])
    spoken = []
    lesson = VoiceLesson(ref, say=spoken.append, listen=lambda: next(answers), demonstrate=lambda *a: None, capture=lambda *a: None)
    assert lesson.intake() is True
    assert lesson.level == "מתחיל" and lesson.goal == "לא אומת" and lesson.available_time == "עשר דקות"


def test_stop_during_intake_confirmation():
    ref = Melody.from_pitches("x", "x", [60])
    answers = iter(["מתחיל", "עצור"])
    lesson = VoiceLesson(ref, say=lambda x: None, listen=lambda: next(answers), demonstrate=lambda *a: None, capture=lambda *a: None)
    assert lesson.intake() is False


def test_intake_unknown_confirmation_does_not_count_as_yes():
    ref = Melody.from_pitches("x", "x", [60])
    answers = iter(["מתחיל", "אולי", "מתחיל", "אולי", "קצב", "כן", "דקה", "כן"])
    lesson = VoiceLesson(ref, say=lambda x: None, listen=lambda: next(answers), demonstrate=lambda *a: None, capture=lambda *a: None)
    lesson.intake()
    assert lesson.level == "לא אומת"


def test_intake_allows_explicit_typed_correction():
    ref = Melody.from_pitches("x", "x", [60])
    answers = iter(["מתחיל", "כן", "טובים", "תקן", "דקה", "כן"])
    lesson = VoiceLesson(ref, say=lambda x: None, listen=lambda: next(answers), demonstrate=lambda *a: None,
                         capture=lambda *a: None, correct=lambda: "תווים")
    assert lesson.intake() is True
    assert lesson.goal == "תווים"
