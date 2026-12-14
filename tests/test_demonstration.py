import sys
from types import SimpleNamespace
import numpy as np
import pytest
from app.melody.models import NoteEvent
from app.playback import play_demonstration, render_demonstration


def test_render_preserves_silence_and_tempo():
    notes = (NoteEvent(69, 0, .1), NoteEvent(72, .2, .1))
    data = render_demonstration(notes, tempo_scale=2, sample_rate=1000)
    assert len(data) == 600
    assert np.max(np.abs(data)) <= .8
    assert np.max(np.abs(data[210:390])) == 0
    assert np.max(np.abs(data[:190])) > 0


def test_play_waits_for_demonstration_before_return(monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(play=lambda data, **kwargs: calls.append((data, kwargs)), stop=lambda: None))
    play_demonstration((NoteEvent(69, 0, .1),), device=2)
    assert calls[0][1]["blocking"] is True
    assert calls[0][1]["device"] == 2


def test_invalid_or_excessive_render_is_rejected():
    with pytest.raises(ValueError):
        render_demonstration((NoteEvent(60, 0, 500),))
    with pytest.raises(ValueError):
        render_demonstration((NoteEvent(60),), tempo_scale=float("nan"))


def test_demonstration_stops_output_if_interrupted(monkeypatch):
    calls = []
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(play=interrupt, stop=lambda: calls.append("stopped")))
    with pytest.raises(KeyboardInterrupt):
        play_demonstration((NoteEvent(69, 0, .1),))
    assert calls == ["stopped"]
