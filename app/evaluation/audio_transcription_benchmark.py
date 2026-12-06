"""Benchmark synthetic monophonic pitch-track transcription."""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass

from app.common.json_store import write_json
from app.melody.models import Melody
from app.sources.fixtures import FixtureMelodySource
from app.transcription.librosa_transcriber import notes_from_f0_track


@dataclass(frozen=True)
class AudioTranscriptionBenchmarkResult:
    melody_count: int
    expected_note_count: int
    transcribed_note_count: int
    pitch_accuracy: float
    note_count_accuracy: float
    mean_note_count_delta: float
    failures: tuple["AudioTranscriptionFailure", ...]


@dataclass(frozen=True)
class AudioTranscriptionFailure:
    melody_id: str
    title: str
    expected_pitches: tuple[int, ...]
    transcribed_pitches: tuple[int, ...]
    failure_type: str

    def to_dict(self) -> dict[str, object]:
        return {
            "melody_id": self.melody_id,
            "title": self.title,
            "expected_pitches": list(self.expected_pitches),
            "transcribed_pitches": list(self.transcribed_pitches),
            "failure_type": self.failure_type,
        }


def run_audio_transcription_benchmark(
    melodies: list[Melody] | None = None,
    *,
    frame_rate: int = 100,
    note_duration: float = 0.25,
    frequency_jitter_cents: float = 6.0,
    silence_frames_between_notes: int = 1,
    seed: int = 1337,
) -> AudioTranscriptionBenchmarkResult:
    if melodies is None:
        melodies = FixtureMelodySource().load()

    rng = random.Random(seed)
    expected_note_count = 0
    transcribed_note_count = 0
    matching_positions = 0
    comparable_positions = 0
    count_accuracy_hits = 0
    count_deltas: list[int] = []
    failures: list[AudioTranscriptionFailure] = []

    for melody in melodies:
        expected_pitches = melody.pitches
        f0, voiced, confidence = synthetic_f0_track_from_melody(
            melody,
            frame_rate=frame_rate,
            note_duration=note_duration,
            frequency_jitter_cents=frequency_jitter_cents,
            silence_frames_between_notes=silence_frames_between_notes,
            rng=rng,
        )
        transcribed = notes_from_f0_track(
            f0,
            voiced,
            confidence,
            sample_rate=frame_rate,
            hop_length=1,
            min_note_duration=0.05,
            min_confidence=0.2,
        )
        transcribed_pitches = tuple(note.pitch for note in transcribed)

        expected_note_count += len(expected_pitches)
        transcribed_note_count += len(transcribed_pitches)
        comparable = min(len(expected_pitches), len(transcribed_pitches))
        comparable_positions += comparable
        matching_positions += sum(
            1
            for expected, actual in zip(expected_pitches[:comparable], transcribed_pitches[:comparable], strict=True)
            if expected == actual
        )
        count_delta = abs(len(expected_pitches) - len(transcribed_pitches))
        count_deltas.append(count_delta)
        if count_delta == 0:
            count_accuracy_hits += 1
        if transcribed_pitches != expected_pitches:
            failures.append(
                AudioTranscriptionFailure(
                    melody_id=melody.melody_id,
                    title=melody.title,
                    expected_pitches=expected_pitches,
                    transcribed_pitches=transcribed_pitches,
                    failure_type=_classify_transcription_failure(expected_pitches, transcribed_pitches),
                )
            )

    return AudioTranscriptionBenchmarkResult(
        melody_count=len(melodies),
        expected_note_count=expected_note_count,
        transcribed_note_count=transcribed_note_count,
        pitch_accuracy=round(matching_positions / comparable_positions, 4) if comparable_positions else 0.0,
        note_count_accuracy=round(count_accuracy_hits / len(melodies), 4) if melodies else 0.0,
        mean_note_count_delta=round(sum(count_deltas) / len(count_deltas), 4) if count_deltas else 0.0,
        failures=tuple(failures),
    )


def synthetic_f0_track_from_melody(
    melody: Melody,
    *,
    frame_rate: int,
    note_duration: float,
    frequency_jitter_cents: float,
    silence_frames_between_notes: int,
    rng: random.Random,
) -> tuple[tuple[float | None, ...], tuple[bool, ...], tuple[float, ...]]:
    frames_per_note = max(1, round(note_duration * frame_rate))
    f0_values: list[float | None] = []
    voiced_flags: list[bool] = []
    voiced_probs: list[float] = []

    for note in melody.notes:
        for _ in range(frames_per_note):
            jitter = rng.uniform(-frequency_jitter_cents, frequency_jitter_cents)
            f0_values.append(midi_to_frequency(note.pitch, cents_offset=jitter))
            voiced_flags.append(True)
            voiced_probs.append(round(rng.uniform(0.82, 0.98), 4))
        for _ in range(silence_frames_between_notes):
            f0_values.append(None)
            voiced_flags.append(False)
            voiced_probs.append(0.0)

    return tuple(f0_values), tuple(voiced_flags), tuple(voiced_probs)


def midi_to_frequency(pitch: int, *, cents_offset: float = 0.0) -> float:
    return 440.0 * (2 ** (((pitch - 69) + cents_offset / 100.0) / 12.0))


def audio_transcription_benchmark_result_to_dict(result: AudioTranscriptionBenchmarkResult) -> dict[str, object]:
    return {
        "melody_count": result.melody_count,
        "expected_note_count": result.expected_note_count,
        "transcribed_note_count": result.transcribed_note_count,
        "pitch_accuracy": result.pitch_accuracy,
        "note_count_accuracy": result.note_count_accuracy,
        "mean_note_count_delta": result.mean_note_count_delta,
        "failure_count": len(result.failures),
        "failures": [failure.to_dict() for failure in result.failures],
    }


def format_audio_transcription_failure_report(
    result: AudioTranscriptionBenchmarkResult,
    *,
    limit: int = 10,
) -> str:
    lines = [f"failure_count={len(result.failures)}"]
    for failure in result.failures[:limit]:
        lines.append(
            "failure "
            f"melody={failure.melody_id} "
            f"title={failure.title} "
            f"type={failure.failure_type} "
            f"expected={list(failure.expected_pitches)} "
            f"actual={list(failure.transcribed_pitches)}"
        )
    return "\n".join(lines)


def _classify_transcription_failure(expected: tuple[int, ...], actual: tuple[int, ...]) -> str:
    if len(expected) != len(actual):
        return "NOTE_COUNT_MISMATCH"
    if expected != actual:
        return "PITCH_MISMATCH"
    return "NONE"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the synthetic monophonic audio transcription benchmark.")
    parser.add_argument("--json", action="store_true", help="Print benchmark result as JSON.")
    parser.add_argument("--output", help="Write JSON benchmark result to this path. Requires --json.")
    parser.add_argument("--failures", action="store_true", help="Print transcription failures.")
    parser.add_argument("--failure-limit", type=int, default=10, help="Maximum failures to print.")
    args = parser.parse_args()

    result = run_audio_transcription_benchmark()
    if args.json:
        payload = audio_transcription_benchmark_result_to_dict(result)
        if args.output:
            write_json(args.output, payload)
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return

    if args.output:
        raise SystemExit("--output requires --json")

    print(f"melodies={result.melody_count}")
    print(f"expected_notes={result.expected_note_count}")
    print(f"transcribed_notes={result.transcribed_note_count}")
    print(f"pitch_accuracy={result.pitch_accuracy:.4f}")
    print(f"note_count_accuracy={result.note_count_accuracy:.4f}")
    print(f"mean_note_count_delta={result.mean_note_count_delta:.4f}")
    if args.failures:
        print(format_audio_transcription_failure_report(result, limit=args.failure_limit))


if __name__ == "__main__":
    main()
