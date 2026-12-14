from app.audio.devices import AudioDevice
from tools import interactive_lesson


def test_interactive_device_listing_does_not_start_lesson(monkeypatch, capsys):
    monkeypatch.setattr(interactive_lesson, "list_audio_devices", lambda: (AudioDevice(7, "Speaker", 0, 2, False, True),))
    assert interactive_lesson.main(["--list-devices"]) == 0
    assert "7: Speaker" in capsys.readouterr().out


def test_interactive_demonstration_uses_selected_output(monkeypatch):
    import app.playback
    played = []
    commands = iter(["הדגם", "עצור"])
    monkeypatch.setattr("builtins.input", lambda *args: next(commands))
    monkeypatch.setattr(app.playback, "play_demonstration", lambda notes, **kwargs: played.append(kwargs))
    assert interactive_lesson.main(["--output-device", "7"]) == 0
    assert played[0]["device"] == 7
