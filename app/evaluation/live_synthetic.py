"""Deterministic generated-waveform check of the streaming note path."""
from dataclasses import dataclass
from time import perf_counter
import numpy as np
from app.evaluation.onset_calibration import score_notes
from app.evaluation.live_latency import summarize_detection_delays
from app.melody.models import NoteEvent
from app.transcription.note_tracker import StableNoteTracker
from app.transcription.streaming import estimate_pitch


@dataclass(frozen=True)
class LiveCase:
    name: str
    samples: np.ndarray
    expected: tuple[NoteEvent, ...]
    sample_rate: int


def generated_cases(sample_rate=16000):
    def phrase(pitches, gap, *, harmonic=False, noise=0):
        blocks = [np.zeros(round(.2 * sample_rate))]
        notes = []
        start = .2
        for pitch in pitches:
            duration = .5
            t = np.arange(round(duration * sample_rate)) / sample_rate
            frequency = 440 * 2 ** ((pitch - 69) / 12)
            envelope = np.minimum(1, np.minimum(t / .02, (duration - t) / .03))
            signal = .2 * np.sin(2 * np.pi * frequency * t)
            if harmonic:
                signal += .08 * np.sin(4 * np.pi * frequency * t)
            blocks.append(signal * envelope)
            blocks.append(np.zeros(round(gap * sample_rate)))
            notes.append(NoteEvent(pitch, start, duration))
            start += duration + gap
        blocks.append(np.zeros(round(.25 * sample_rate)))
        audio = np.concatenate(blocks)
        if noise:
            audio += np.random.default_rng(42).normal(0, noise, len(audio))
        return audio.astype(np.float32), tuple(notes)
    return tuple(LiveCase(name, *phrase(pitches, gap, harmonic=harmonic, noise=noise), sample_rate)
                 for name, pitches, gap, harmonic, noise in (
        ("scale", (60, 62, 64), .15, False, 0),
        ("repeated", (69, 69), .15, False, 0),
        ("harmonic_noise", (60, 62, 64), .15, True, .005),
    ))


def events_from_samples(samples, sample_rate, *, block_size=1024, on_note=None, processing_times=None):
    tracker = StableNoteTracker(sample_rate, block_size, "synthetic", stable_frames=2, release_frames=1)
    notes, times = [], []
    for start in range(0, len(samples) - block_size + 1, block_size):
        timestamp = start / sample_rate
        processing_start = perf_counter()
        observation = estimate_pitch(samples[start:start + block_size], sample_rate)
        events = tracker.update(observation, timestamp)
        if processing_times is not None:
            processing_times.append(perf_counter() - processing_start)
        for note in events:
            notes.append(note)
            times.append((start + block_size) / sample_rate)
            if on_note is not None and on_note(note, times[-1]):
                return tuple(notes), tuple(times)
    for note in tracker.finish(len(samples) / sample_rate):
        notes.append(note)
        times.append(len(samples) / sample_rate)
        if on_note is not None:
            on_note(note, times[-1])
    return tuple(notes), tuple(times)


def evaluate_live_case(case, *, block_size=1024):
    processing_times = []
    notes, times = events_from_samples(case.samples, case.sample_rate, block_size=block_size,
                                       processing_times=processing_times)
    return {"case": case.name, "synthetic": True, "pitches": [n.pitch for n in notes],
            "latency": summarize_detection_delays(notes, times),
            "processing_p50_seconds": float(np.percentile(processing_times, 50)) if processing_times else None,
            "processing_p95_seconds": float(np.percentile(processing_times, 95)) if processing_times else None,
            **score_notes(case.expected, notes, onset_tolerance=.15)}
