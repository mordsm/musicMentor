"""Helpers for generating self-authored MIDI test fixtures."""

from __future__ import annotations

from pathlib import Path


def write_simple_midi(path: str | Path, pitches: tuple[int, ...] = (60, 62, 64, 65)) -> None:
    try:
        import mido
    except Exception as exc:  # pragma: no cover - optional dependency
        raise ImportError("mido is required to write MIDI fixtures") from exc

    midi_file = mido.MidiFile()
    track = mido.MidiTrack()
    midi_file.tracks.append(track)
    track.append(mido.Message("program_change", program=0, time=0))
    for pitch in pitches:
        track.append(mido.Message("note_on", note=pitch, velocity=64, time=0))
        track.append(mido.Message("note_off", note=pitch, velocity=0, time=480))
    midi_file.save(str(path))

