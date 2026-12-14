"""V1.3 Deterministic unit-cost sequence alignment, M/(N+I) scoring, and beat-relative rhythm."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, sqrt
from typing import Sequence

from app.content.schema import NoteContentEvent

# Fixed deterministic operation priority when (edit_cost, -matches) tie:
# 0: match, 1: substitute, 2: delete (missing), 3: insert (extra)
OP_PRIORITY = {
    "match": 0,
    "substitute": 1,
    "delete": 2,
    "insert": 3,
}

DEFAULT_PASS_THRESHOLD = Fraction(9, 10)  # 90%
DEFAULT_RETENTION_THRESHOLD = Fraction(8, 10)  # 80%
DEFAULT_RHYTHM_TOLERANCE_BEATS = 0.25


@dataclass(frozen=True)
class PerformedNote:
    """Single performed Note On (with optional Note Off duration & overlap metadata)."""

    pitch: int
    onset_s: float
    duration_s: float | None = None
    velocity: int | None = None
    channel: int | None = None
    overlapped: bool = False


@dataclass(frozen=True)
class AlignedStep:
    op: str  # "match" | "substitute" | "delete" | "insert"
    target_index: int | None
    performed_index: int | None
    target_note: NoteContentEvent | None
    performed_note: PerformedNote | None


@dataclass(frozen=True)
class SequenceAlignmentV1:
    steps: tuple[AlignedStep, ...]
    target_count: int  # N
    performed_count: int
    matches: int  # M
    substitutions: int
    deletions: int  # missing
    insertions: int  # I (extra)
    edit_distance: int
    accuracy_exact: Fraction  # M / (N + I), never rounded before threshold comparison

    @property
    def accuracy_float(self) -> float:
        return float(self.accuracy_exact)

    @property
    def accuracy_percent_display(self) -> float:
        return round(self.accuracy_float * 100.0, 2)

    def meets_threshold(self, threshold: Fraction = DEFAULT_PASS_THRESHOLD) -> bool:
        """Exact comparison without rounding before threshold check."""
        return self.accuracy_exact >= threshold

    def to_dict(self) -> dict[str, object]:
        return {
            "target_count": self.target_count,
            "performed_count": self.performed_count,
            "matches": self.matches,
            "substitutions": self.substitutions,
            "deletions": self.deletions,
            "insertions": self.insertions,
            "edit_distance": self.edit_distance,
            "accuracy_ratio": f"{self.matches}/{self.target_count + self.insertions}",
            "accuracy_float": self.accuracy_float,
            "accuracy_percent": self.accuracy_percent_display,
            "meets_90_percent": self.meets_threshold(DEFAULT_PASS_THRESHOLD),
            "steps": [
                {
                    "op": s.op,
                    "target_index": s.target_index,
                    "performed_index": s.performed_index,
                    "expected_pitch": s.target_note.pitch if s.target_note else None,
                    "expected_spelling": s.target_note.spelling if s.target_note else None,
                    "played_pitch": s.performed_note.pitch if s.performed_note else None,
                }
                for s in self.steps
            ],
        }


def align_sequences_v1(
    target: Sequence[NoteContentEvent],
    performed: Sequence[PerformedNote],
) -> SequenceAlignmentV1:
    """Unit-cost Levenshtein alignment with V1.3 deterministic tie-breaking.

    Tie-break rule (explicitly documented per V1.3):
    1. Minimum unit edit cost (match=0, substitute=1, delete=1, insert=1).
    2. Maximum number of matches M.
    3. Fixed operation order: match < substitute < delete < insert.

    Accuracy formula: M / (N + I), kept as exact Fraction (no rounding before threshold check).
    """
    n = len(target)
    m = len(performed)
    if n == 0:
        raise ValueError("target sequence cannot be empty for evaluation")

    # dp[i][j] = (min_cost, -max_matches)
    dp: list[list[tuple[int, int]]] = [[(0, 0)] * (m + 1) for _ in range(n + 1)]
    back: list[list[str]] = [[""] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        dp[i][0] = (i, 0)
        back[i][0] = "delete"
    for j in range(1, m + 1):
        dp[0][j] = (j, 0)
        back[0][j] = "insert"

    for i in range(1, n + 1):
        ref_pitch = target[i - 1].pitch
        for j in range(1, m + 1):
            play_pitch = performed[j - 1].pitch
            candidates: list[tuple[int, int, int, str]] = []

            if ref_pitch == play_pitch:
                prev_cost, prev_neg_m = dp[i - 1][j - 1]
                candidates.append((prev_cost, prev_neg_m - 1, OP_PRIORITY["match"], "match"))
            else:
                prev_cost, prev_neg_m = dp[i - 1][j - 1]
                candidates.append((prev_cost + 1, prev_neg_m, OP_PRIORITY["substitute"], "substitute"))

            del_cost, del_neg_m = dp[i - 1][j]
            candidates.append((del_cost + 1, del_neg_m, OP_PRIORITY["delete"], "delete"))

            ins_cost, ins_neg_m = dp[i][j - 1]
            candidates.append((ins_cost + 1, ins_neg_m, OP_PRIORITY["insert"], "insert"))

            best_cost, best_neg_m, _, best_op = min(candidates)
            dp[i][j] = (best_cost, best_neg_m)
            back[i][j] = best_op

    steps_rev: list[AlignedStep] = []
    i, j = n, m
    while i > 0 or j > 0:
        op = back[i][j]
        if op in {"match", "substitute"}:
            steps_rev.append(
                AlignedStep(
                    op=op,
                    target_index=i - 1,
                    performed_index=j - 1,
                    target_note=target[i - 1],
                    performed_note=performed[j - 1],
                )
            )
            i -= 1
            j -= 1
        elif op == "delete":
            steps_rev.append(
                AlignedStep(
                    op="delete",
                    target_index=i - 1,
                    performed_index=None,
                    target_note=target[i - 1],
                    performed_note=None,
                )
            )
            i -= 1
        else:
            steps_rev.append(
                AlignedStep(
                    op="insert",
                    target_index=None,
                    performed_index=j - 1,
                    target_note=None,
                    performed_note=performed[j - 1],
                )
            )
            j -= 1

    steps = tuple(reversed(steps_rev))
    matches = sum(1 for s in steps if s.op == "match")
    substitutions = sum(1 for s in steps if s.op == "substitute")
    deletions = sum(1 for s in steps if s.op == "delete")
    insertions = sum(1 for s in steps if s.op == "insert")
    accuracy = Fraction(matches, n + insertions)

    return SequenceAlignmentV1(
        steps=steps,
        target_count=n,
        performed_count=m,
        matches=matches,
        substitutions=substitutions,
        deletions=deletions,
        insertions=insertions,
        edit_distance=dp[n][m][0],
        accuracy_exact=accuracy,
    )


@dataclass(frozen=True)
class RhythmNoteMetric:
    target_index: int
    expected_beat: float
    deviation_beats: float  # positive = late, negative = early
    on_beat: bool


@dataclass(frozen=True)
class RhythmEvaluationV1:
    evaluated_notes: int
    on_beat_notes: int
    rhythm_accuracy: float
    tolerance_beats: float
    latency_offset_s: float
    mean_abs_deviation_beats: float
    max_abs_deviation_beats: float
    jitter_std_beats: float
    note_metrics: tuple[RhythmNoteMetric, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "evaluated_notes": self.evaluated_notes,
            "on_beat_notes": self.on_beat_notes,
            "rhythm_accuracy_percent": round(self.rhythm_accuracy * 100.0, 2),
            "tolerance_beats": self.tolerance_beats,
            "latency_offset_s": self.latency_offset_s,
            "mean_abs_deviation_beats": round(self.mean_abs_deviation_beats, 4),
            "max_abs_deviation_beats": round(self.max_abs_deviation_beats, 4),
            "jitter_std_beats": round(self.jitter_std_beats, 4),
            "note_metrics": [
                {
                    "target_index": m.target_index,
                    "expected_beat": m.expected_beat,
                    "deviation_beats": round(m.deviation_beats, 4),
                    "on_beat": m.on_beat,
                }
                for m in self.note_metrics
            ],
        }


def evaluate_rhythm_v1(
    alignment: SequenceAlignmentV1,
    *,
    tempo_bpm: float,
    speed_scale: float = 1.0,
    phrase_start_beat: float = 0.0,
    count_in_end_s: float = 0.0,
    tolerance_beats: float = DEFAULT_RHYTHM_TOLERANCE_BEATS,
    latency_offset_s: float = 0.0,
) -> RhythmEvaluationV1:
    """Measure beat-relative onset deviations after count-in (ONLY for rhythm mode).

    Fixed latency_offset_s is subtracted transparently without hiding jitter (jitter_std_beats).
    """
    if not isfinite(tempo_bpm) or tempo_bpm <= 0:
        raise ValueError("tempo_bpm must be positive")
    if not isfinite(speed_scale) or speed_scale <= 0:
        raise ValueError("speed_scale must be positive")
    if not isfinite(tolerance_beats) or tolerance_beats <= 0:
        raise ValueError("tolerance_beats must be positive")

    seconds_per_beat = 60.0 / (tempo_bpm * speed_scale)
    metrics: list[RhythmNoteMetric] = []

    for step in alignment.steps:
        if step.op in {"match", "substitute"} and step.target_note is not None and step.performed_note is not None:
            assert step.target_index is not None
            rel_beat = step.target_note.onset_beats - phrase_start_beat
            expected_s = count_in_end_s + rel_beat * seconds_per_beat
            actual_s = step.performed_note.onset_s - latency_offset_s
            dev_beats = (actual_s - expected_s) / seconds_per_beat
            metrics.append(
                RhythmNoteMetric(
                    target_index=step.target_index,
                    expected_beat=step.target_note.onset_beats,
                    deviation_beats=dev_beats,
                    on_beat=abs(dev_beats) <= tolerance_beats,
                )
            )

    if not metrics:
        return RhythmEvaluationV1(
            evaluated_notes=0,
            on_beat_notes=0,
            rhythm_accuracy=0.0,
            tolerance_beats=tolerance_beats,
            latency_offset_s=latency_offset_s,
            mean_abs_deviation_beats=0.0,
            max_abs_deviation_beats=0.0,
            jitter_std_beats=0.0,
            note_metrics=(),
        )

    devs = [m.deviation_beats for m in metrics]
    abs_devs = [abs(d) for d in devs]
    mean_dev = sum(devs) / len(devs)
    variance = sum((d - mean_dev) ** 2 for d in devs) / len(devs)
    on_beat_count = sum(1 for m in metrics if m.on_beat)

    return RhythmEvaluationV1(
        evaluated_notes=len(metrics),
        on_beat_notes=on_beat_count,
        rhythm_accuracy=on_beat_count / len(metrics),
        tolerance_beats=tolerance_beats,
        latency_offset_s=latency_offset_s,
        mean_abs_deviation_beats=sum(abs_devs) / len(abs_devs),
        max_abs_deviation_beats=max(abs_devs),
        jitter_std_beats=sqrt(variance),
        note_metrics=tuple(metrics),
    )


def summarize_overlap_and_duration(performed: Sequence[PerformedNote]) -> dict[str, object]:
    """Track overlap & duration metrics separately from pitch accuracy (per V1.3)."""
    overlap_count = sum(1 for n in performed if n.overlapped)
    durations = [n.duration_s for n in performed if n.duration_s is not None and isfinite(n.duration_s)]
    return {
        "overlap_count": overlap_count,
        "notes_with_duration": len(durations),
        "mean_duration_s": round(sum(durations) / len(durations), 3) if durations else None,
    }
