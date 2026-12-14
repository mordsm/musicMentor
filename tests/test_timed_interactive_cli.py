from tools import interactive_lesson
from app.performance_input import SimulatedMidiInput


def test_interactive_timed_capture_uses_one_start_confirmation(monkeypatch, capsys):
    inputs = iter(["תרגל", "", "עצור"])
    waits = []
    monkeypatch.setattr("builtins.input", lambda *args: next(inputs))
    monkeypatch.setattr(interactive_lesson, "MicrophoneInput", lambda transcriber, session_id, device=None: SimulatedMidiInput(tuple(interactive_lesson.FixtureMelodySource().load()[0].notes), session_id))
    monkeypatch.setattr(interactive_lesson, "wait_for_capture", waits.append)
    assert interactive_lesson.main(["--input", "microphone", "--seconds", "2"]) == 0
    assert waits == [2]
    assert "כל התווים" in capsys.readouterr().out
