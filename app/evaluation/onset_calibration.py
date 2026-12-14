"""Small synthetic waveform check for sustained and repeated-note attacks."""
from dataclasses import dataclass
from time import perf_counter
import numpy as np
from app.melody.models import NoteEvent
from app.evaluation.note_matching import match_notes
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber, LibrosaTranscriptionConfig


@dataclass(frozen=True)
class Case:
    name: str
    samples: np.ndarray
    expected: tuple[NoteEvent, ...]
    sample_rate: int


def synthetic_cases(sample_rate=22050):
    def tone(duration):
        t = np.arange(round(duration * sample_rate)) / sample_rate
        env = np.minimum(1, np.minimum(t / .015, (duration - t) / .04))
        return .3 * np.sin(2 * np.pi * 440 * t) * env
    silence = lambda duration: np.zeros(round(duration * sample_rate))
    return (
        Case("short_sustained", np.concatenate((silence(.15), tone(.2), silence(.2))), (NoteEvent(69, .15, .2),), sample_rate),
        Case("sustained", np.concatenate((silence(.15), tone(.85), silence(.2))), (NoteEvent(69, .15, .85),), sample_rate),
        Case("repeated_gap", np.concatenate((silence(.15), tone(.4), silence(.05), tone(.4), silence(.2))),
             (NoteEvent(69, .15, .4), NoteEvent(69, .6, .4)), sample_rate),
    )


def score_notes(expected, actual, *, onset_tolerance=.15):
    pairs = match_notes(expected, actual, onset_tolerance)
    matches = len(pairs)
    precision = matches / len(actual) if actual else 0.0
    recall = matches / len(expected) if expected else 0.0
    errors = [actual[j].start_time - expected[i].start_time for i, j in pairs]
    absolute = np.abs(errors)
    return {"matched": matches, "expected": len(expected), "detected": len(actual),
            "false_positives": len(actual) - matches, "false_negatives": len(expected) - matches,
            "precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "onset_error_p50_seconds": float(np.percentile(absolute, 50)) if errors else None,
            "onset_error_p95_seconds": float(np.percentile(absolute, 95)) if errors else None}


def evaluate_case(case, *, split, transcriber_factory=LibrosaMonophonicTranscriber):
    transcriber = transcriber_factory(LibrosaTranscriptionConfig(split_repeated_onsets=split))
    start = perf_counter()
    melody = transcriber.transcribe_samples(case.samples, case.sample_rate)
    elapsed = perf_counter() - start
    return {"case": case.name, "split_onsets": split, "seconds": elapsed,
            "pitches": list(melody.pitches), "onsets": [n.start_time for n in melody.notes],
            **score_notes(case.expected, melody.notes)}
