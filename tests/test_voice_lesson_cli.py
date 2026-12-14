from app.melody.models import NoteEvent
from tools import voice_lesson


def test_voice_lesson_entrypoint_integrates_speech_capture_and_correction(monkeypatch, capsys):
    recognized = iter(["מתחיל", "כן", "תווים", "כן", "עשר דקות", "כן", "תרגל", "הדגם", "תרגל", "עצור"])
    spoken, played, attempts = [], [], []
    class Recognizer:
        def __init__(self, *args, **kwargs):
            pass
        def listen(self):
            return next(recognized)
    def capture(session, on_note, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            on_note(NoteEvent(61, 0, .2, .96), .4)
        else:
            on_note(NoteEvent(60, 0, .2, .96), .4)
        return .5
    monkeypatch.setattr(voice_lesson, "LocalHebrewSpeechInput", Recognizer)
    monkeypatch.setattr(voice_lesson, "speak_hebrew_winrt", lambda text, **kwargs: spoken.append(text))
    monkeypatch.setattr(voice_lesson, "play_demonstration", lambda notes, **kwargs: played.append(tuple(n.pitch for n in notes)))
    monkeypatch.setattr(voice_lesson, "run_live_capture", capture)
    assert voice_lesson.main(["--model", "fake", "--feedback-mode", "immediate", "--allow-unverified-live"]) == 0
    assert len(attempts) == 2 and len(played) == 3
    assert any("MIDI 60" in text for text in spoken)
    assert "Finalized note timing" in capsys.readouterr().out


def test_segment_mode_waits_for_all_notes_before_feedback(monkeypatch, capsys):
    recognized = iter(["מתחיל", "כן", "תווים", "כן", "עשר דקות", "כן", "תרגל", "עצור"])
    spoken, responses = [], []
    class Recognizer:
        def __init__(self, *args, **kwargs):
            pass
        def listen(self):
            return next(recognized)
    def capture(session, on_note, **kwargs):
        responses.append(on_note(NoteEvent(61, 0, .2, .96), .4))
        responses.append(on_note(NoteEvent(62, .4, .2, .96), .7))
        return 1.0
    monkeypatch.setattr(voice_lesson, "LocalHebrewSpeechInput", Recognizer)
    monkeypatch.setattr(voice_lesson, "speak_hebrew_winrt", lambda text, **kwargs: spoken.append(text))
    monkeypatch.setattr(voice_lesson, "play_demonstration", lambda *args, **kwargs: None)
    monkeypatch.setattr(voice_lesson, "run_live_capture", capture)
    assert voice_lesson.main(["--model", "fake", "--feedback-mode", "segment"]) == 0
    assert responses == [False, False]
    assert any("61" in text and "60" in text for text in spoken)


def test_immediate_mode_requires_explicit_experimental_opt_in():
    import pytest
    with pytest.raises(SystemExit) as exc:
        voice_lesson.main(["--model", "fake", "--feedback-mode", "immediate"])
    assert exc.value.code == 2


def test_unrecognized_voice_command_can_retry_without_keyboard(monkeypatch):
    recognized = iter(["מתחיל", "כן", "תווים", "כן", "דקה", "כן", "לא הבנתי", "עצור"])
    class Recognizer:
        def __init__(self, *args, **kwargs):
            pass
        def listen(self):
            return next(recognized)
    monkeypatch.setattr(voice_lesson, "LocalHebrewSpeechInput", Recognizer)
    monkeypatch.setattr(voice_lesson, "speak_hebrew_winrt", lambda *args, **kwargs: None)
    monkeypatch.setattr(voice_lesson, "play_demonstration", lambda *args, **kwargs: None)
    monkeypatch.setattr("builtins.input", lambda *args: (_ for _ in ()).throw(AssertionError("unexpected keyboard input")))
    assert voice_lesson.main(["--model", "fake"]) == 0


def test_voice_stop_exits_after_capture_without_saving(monkeypatch, capsys):
    from threading import Event
    recognized = iter(["מתחיל", "כן", "תווים", "כן", "דקה", "כן", "תרגל"])
    class Recognizer:
        def __init__(self, *args, **kwargs):
            pass
        def listen(self):
            return next(recognized)
    class Monitor:
        def __init__(self, recognizer):
            self.stop_requested = Event()
            self.failure = None
            self.dropped = 0
        def start(self):
            pass
        def feed(self, samples):
            pass
        def close(self):
            pass
    def capture(session, on_note, **kwargs):
        kwargs["stop_event"].set()
        return .5
    monkeypatch.setattr(voice_lesson, "LocalHebrewSpeechInput", Recognizer)
    monkeypatch.setattr(voice_lesson, "VoiceStopMonitor", Monitor)
    monkeypatch.setattr(voice_lesson, "speak_hebrew_winrt", lambda *a, **k: None)
    monkeypatch.setattr(voice_lesson, "play_demonstration", lambda *a, **k: None)
    monkeypatch.setattr(voice_lesson, "run_live_capture", capture)
    assert voice_lesson.main(["--model", "fake", "--voice-stop"]) == 0
    assert "stopped by voice command" in capsys.readouterr().out
