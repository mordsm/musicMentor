from tools import exercise_lesson
from app.performance_input import SimulatedMidiInput


def test_timed_cli_finishes_without_second_enter(monkeypatch, capsys):
    inputs = []
    waits = []
    monkeypatch.setattr("builtins.input", lambda *args: inputs.append(True) or "")
    monkeypatch.setattr(exercise_lesson, "MicrophoneInput", lambda transcriber, session_id, device=None: SimulatedMidiInput(tuple(exercise_lesson.FixtureMelodySource().load()[0].notes), session_id))
    monkeypatch.setattr(exercise_lesson, "wait_for_capture", waits.append)
    assert exercise_lesson.main(["--input", "microphone", "--seconds", "2"]) == 0
    assert len(inputs) == 1 and waits == [2]
    assert "Correct: 8" in capsys.readouterr().out
