import sys
from types import SimpleNamespace
import pytest
from app.audio.devices import format_audio_devices, list_audio_devices


def test_lists_direction_indices_and_defaults_without_opening_audio(monkeypatch):
    fake = SimpleNamespace(query_devices=lambda: [
        {"name": "Mic", "max_input_channels": 1, "max_output_channels": 0},
        {"name": "Speaker", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "Unavailable", "max_input_channels": 0, "max_output_channels": 0}],
        default=SimpleNamespace(device=[0, 1]))
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    devices = list_audio_devices()
    assert len(devices) == 2 and devices[0].default_input and devices[1].default_output
    assert "0: Mic" in format_audio_devices(devices)
    assert "default-output" in format_audio_devices(devices)


def test_empty_list_is_clear():
    assert "No audio" in format_audio_devices(())
