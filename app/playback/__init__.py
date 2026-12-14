"""Render a bounded monophonic practice demonstration in memory."""

from math import isfinite
import numpy as np


def render_demonstration(notes, *, tempo_scale=1.0, sample_rate=22050):
    if not isfinite(tempo_scale) or not 0.25 <= tempo_scale <= 4:
        raise ValueError("tempo_scale must be between 0.25 and 4")
    if sample_rate <= 0 or not notes:
        raise ValueError("a positive sample rate and notes are required")
    if any(not 0 <= note.pitch <= 127 or not isfinite(note.start_time) or not isfinite(note.duration)
           or note.start_time < 0 or note.duration <= 0 for note in notes):
        raise ValueError("invalid note timing or pitch")
    end = max((note.start_time + note.duration) * tempo_scale for note in notes)
    if end > 120:
        raise ValueError("demonstration exceeds 120 seconds")
    output = np.zeros(max(1, round(end * sample_rate)), dtype=np.float32)
    for note in notes:
        start = round(note.start_time * tempo_scale * sample_rate)
        length = round((note.start_time + note.duration) * tempo_scale * sample_rate) - start
        if length <= 0:
            continue
        times = np.arange(length) / sample_rate
        frequency = 440.0 * 2 ** ((note.pitch - 69) / 12)
        envelope = np.minimum(1.0, np.minimum(times / .01, (length / sample_rate - times) / .03))
        output[start:start + length] += (np.sin(2 * np.pi * frequency * times) * envelope * .2).astype(np.float32)
    peak = float(np.max(np.abs(output)))
    if peak > .8:
        output *= .8 / peak
    return output


def play_demonstration(notes, *, tempo_scale=1.0, sample_rate=22050, device=None):
    try:
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("playback requires the 'microphone' extra") from exc
    samples = render_demonstration(notes, tempo_scale=tempo_scale, sample_rate=sample_rate)
    try:
        sounddevice.play(samples, samplerate=sample_rate, device=device, blocking=True)
    finally:
        sounddevice.stop()
