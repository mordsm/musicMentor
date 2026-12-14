from app.audio.devices import AudioDevice
from tools import exercise_lesson


def test_one_shot_device_listing_does_not_start_lesson(monkeypatch, capsys):
    monkeypatch.setattr(exercise_lesson, "list_audio_devices", lambda: (AudioDevice(4, "Mic", 1, 0, True, False),))
    assert exercise_lesson.main(["--list-devices"]) == 0
    assert "4: Mic" in capsys.readouterr().out
