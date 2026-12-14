"""Evaluate a user-supplied recording against independently annotated notes."""
import json
import math
from pathlib import Path
from time import perf_counter
from app.evaluation.onset_calibration import score_notes
from app.melody.models import NoteEvent
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber, LibrosaTranscriptionConfig


def load_annotations(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(payload, list) or not payload:
        raise ValueError("annotations must be a nonempty JSON array")
    notes = []
    for item in payload:
        if not isinstance(item, dict) or type(item.get("pitch")) is not int or not 0 <= item["pitch"] <= 127:
            raise ValueError("each annotation needs an integer MIDI pitch from 0 to 127")
        onset = item.get("start_time")
        if isinstance(onset, bool) or not isinstance(onset, (int, float)) or not math.isfinite(onset) or onset < 0:
            raise ValueError("each annotation needs a finite nonnegative start_time in seconds")
        if notes and onset < notes[-1].start_time:
            raise ValueError("annotations must be ordered by start_time")
        notes.append(NoteEvent(pitch=item["pitch"], start_time=float(onset)))
    return tuple(notes)


def evaluate_recording(audio_path, expected, *, split=False, tolerance=.15, transcriber_factory=LibrosaMonophonicTranscriber):
    if not expected:
        raise ValueError("annotations must contain at least one note")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("onset tolerance must be finite and positive")
    import librosa
    samples, rate = librosa.load(str(audio_path), sr=None, mono=True)
    transcriber = transcriber_factory(LibrosaTranscriptionConfig(split_repeated_onsets=split))
    start = perf_counter()
    melody = transcriber.transcribe_samples(samples, rate)
    elapsed = perf_counter() - start
    return {"mode": "experimental_onset_split" if split else "baseline", "onset_tolerance_seconds": tolerance,
            "processing_seconds": elapsed, "detected_notes": [{"pitch": n.pitch, "start_time": n.start_time} for n in melody.notes],
            **score_notes(expected, melody.notes, onset_tolerance=tolerance)}
