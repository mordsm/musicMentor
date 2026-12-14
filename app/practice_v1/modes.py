"""Practice mode engines (Wait-for-note, Rhythm, Independent Test Block, Free Practice)."""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Sequence

from app.content.schema import NoteContentEvent, PieceV1
from app.content.projections import slice_piece_events
from app.practice_v1.feedback_he import format_attempt_feedback_he, format_wait_note_feedback
from app.practice_v1.hints import GUIDED_MAX_HINTS, HintLedger
from app.practice_v1.scoring import (
    DEFAULT_PASS_THRESHOLD,
    DEFAULT_RHYTHM_TOLERANCE_BEATS,
    PerformedNote,
    RhythmEvaluationV1,
    SequenceAlignmentV1,
    align_sequences_v1,
    evaluate_rhythm_v1,
    summarize_overlap_and_duration,
)

SUPPORTED_PRACTICE_MODES = frozenset({"wait_for_note", "rhythm_practice", "independent_test", "free_practice"})


@dataclass(frozen=True)
class WrongAttemptRecord:
    target_index: int
    expected_pitch: int
    expected_spelling: str
    played_pitch: int
    host_monotonic_s: float


class WaitForNoteSession:
    """No-time-pressure learning mode: wrong notes are logged and do NOT advance cursor."""

    def __init__(self, target_notes: Sequence[NoteContentEvent]) -> None:
        if not target_notes:
            raise ValueError("target_notes cannot be empty")
        self.target_notes = tuple(target_notes)
        self.cursor: int = 0
        self.wrong_attempts: list[WrongAttemptRecord] = []
        self.correct_notes: list[PerformedNote] = []
        self.hint_ledger = HintLedger()
        self.invalidated_by_disconnect: bool = False

    @property
    def completed(self) -> bool:
        return self.cursor >= len(self.target_notes)

    @property
    def current_target(self) -> NoteContentEvent | None:
        return self.target_notes[self.cursor] if not self.completed else None

    def record_hint(self, hint_types: str | Sequence[str]) -> int:
        self.hint_ledger.record_request(hint_types, note_index=self.cursor)
        return self.hint_ledger.total_hints

    def on_disconnect(self) -> dict[str, object]:
        self.invalidated_by_disconnect = True
        return {
            "status": "invalid_disconnected",
            "completed": False,
            "cursor": self.cursor,
            "message": "חיבור ההתקן נותק באמצע התרגיל. הניסיון הושהה ואינו נספר.",
        }

    def on_note_on(
        self,
        pitch: int,
        host_monotonic_s: float,
        *,
        velocity: int | None = None,
        channel: int | None = None,
        overlapped: bool = False,
    ) -> dict[str, object]:
        if self.invalidated_by_disconnect:
            return {
                "status": "invalid_disconnected",
                "advanced": False,
                "completed": False,
                "cursor": self.cursor,
            }
        if self.completed:
            return {
                "status": "already_completed",
                "advanced": False,
                "completed": True,
                "cursor": self.cursor,
            }

        expected = self.target_notes[self.cursor]
        feedback = format_wait_note_feedback(expected, pitch)

        if pitch != expected.pitch:
            self.wrong_attempts.append(
                WrongAttemptRecord(
                    target_index=self.cursor,
                    expected_pitch=expected.pitch,
                    expected_spelling=expected.spelling,
                    played_pitch=pitch,
                    host_monotonic_s=float(host_monotonic_s),
                )
            )
            return {
                "status": "wrong",
                "advanced": False,
                "completed": False,
                "cursor": self.cursor,
                "wrong_attempts_count": len(self.wrong_attempts),
                "feedback": feedback,
            }

        self.correct_notes.append(
            PerformedNote(
                pitch=pitch,
                onset_s=float(host_monotonic_s),
                velocity=velocity,
                channel=channel,
                overlapped=overlapped,
            )
        )
        self.cursor += 1
        result: dict[str, object] = {
            "status": "correct",
            "advanced": True,
            "completed": self.completed,
            "cursor": self.cursor,
            "wrong_attempts_count": len(self.wrong_attempts),
            "feedback": feedback,
        }
        if self.completed:
            result["summary"] = self.summary()
        return result

    def summary(self) -> dict[str, object]:
        """Honest wait-mode summary: never hides wrong attempts; never scores rhythm."""
        n = len(self.target_notes)
        matched = len(self.correct_notes)
        wrong_count = len(self.wrong_attempts)
        # Wrong attempts logged before matching are counted in denominator (N + wrong_attempts)
        accuracy = Fraction(matched, n + wrong_count)
        hints = self.hint_ledger.total_hints
        guided_passed = (not self.invalidated_by_disconnect) and (accuracy >= DEFAULT_PASS_THRESHOLD) and (hints <= GUIDED_MAX_HINTS)
        return {
            "mode": "wait_for_note",
            "completed": self.completed,
            "invalidated_by_disconnect": self.invalidated_by_disconnect,
            "target_count": n,
            "matched_count": matched,
            "wrong_attempts_count": wrong_count,
            "accuracy_ratio": f"{matched}/{n + wrong_count}",
            "accuracy_percent": round(float(accuracy) * 100.0, 2),
            "hints_used": hints,
            "guided_passed": guided_passed,
            "rhythm": None,  # No rhythm penalty/score in wait-for-note mode
        }


@dataclass(frozen=True)
class IndependentTryRecord:
    try_number: int
    accuracy_exact: Fraction
    hints_used: int
    converted_to_guided: bool
    passed_independent: bool
    invalidated_by_disconnect: bool


@dataclass
class IndependentTestBlock:
    """Enforces V1.3 independent mastery block rules:

    - Independent success requires 2 full performances >= 90% each, 0 hints,
      same segment, same block, with NO demo or corrective coaching between tries.
    - Try 1 & Try 2 first:
      * 2/2 pass -> INDEPENDENT_PASSED
      * 0/2 pass -> RETURN_TO_PRACTICE (no 3rd try!)
      * 1/2 pass -> ALLOW_THIRD_TRY (3rd try allowed ONLY when exactly 1 passed >= 90%)
    - If a hint is requested during a try, that try becomes GUIDED and does not count
      toward independent mastery.
    - Disconnect invalidates the try without counting against the learner.
    """

    piece_id: str
    phrase_id: str | None = None
    tries: list[IndependentTryRecord] = field(default_factory=list)
    status: str = "IN_PROGRESS"  # IN_PROGRESS | ALLOW_THIRD_TRY | INDEPENDENT_PASSED | RETURN_TO_PRACTICE | RESET_BY_INTERVENTION

    def on_demo_or_coaching_intervened(self) -> None:
        """Demo or correction between tries breaks the independent block."""
        if self.tries and self.status in {"IN_PROGRESS", "ALLOW_THIRD_TRY"}:
            self.tries.clear()
            self.status = "RESET_BY_INTERVENTION"

    def record_attempt(
        self,
        alignment: SequenceAlignmentV1,
        *,
        hints_used: int = 0,
        disconnected: bool = False,
    ) -> dict[str, object]:
        if disconnected:
            return {
                "block_status": self.status,
                "attempt_outcome": "INVALID_DISCONNECTED",
                "converted_to_guided": False,
                "independent_passes": self.independent_pass_count,
                "valid_tries": len(self.tries),
            }

        if self.status in {"INDEPENDENT_PASSED", "RETURN_TO_PRACTICE", "RESET_BY_INTERVENTION"}:
            self.tries.clear()
            self.status = "IN_PROGRESS"

        converted_to_guided = hints_used > 0
        passed_indep = (not converted_to_guided) and alignment.meets_threshold(DEFAULT_PASS_THRESHOLD)
        rec = IndependentTryRecord(
            try_number=len(self.tries) + 1,
            accuracy_exact=alignment.accuracy_exact,
            hints_used=hints_used,
            converted_to_guided=converted_to_guided,
            passed_independent=passed_indep,
            invalidated_by_disconnect=False,
        )
        self.tries.append(rec)

        passes = self.independent_pass_count
        total = len(self.tries)

        if total == 1:
            self.status = "IN_PROGRESS"
        elif total == 2:
            if passes == 2:
                self.status = "INDEPENDENT_PASSED"
            elif passes == 1:
                self.status = "ALLOW_THIRD_TRY"
            else:
                self.status = "RETURN_TO_PRACTICE"
        else:  # total == 3
            self.status = "INDEPENDENT_PASSED" if passes >= 2 else "RETURN_TO_PRACTICE"

        return {
            "block_status": self.status,
            "attempt_outcome": "GUIDED_CONVERTED" if converted_to_guided else ("PASS" if passed_indep else "BELOW_THRESHOLD"),
            "converted_to_guided": converted_to_guided,
            "independent_passes": passes,
            "valid_tries": total,
            "guided_passed": alignment.meets_threshold(DEFAULT_PASS_THRESHOLD) and hints_used <= GUIDED_MAX_HINTS,
        }

    @property
    def independent_pass_count(self) -> int:
        return sum(1 for t in self.tries if t.passed_independent)


def evaluate_practice_attempt(
    piece: PieceV1,
    *,
    mode: str,
    performed_notes: Sequence[PerformedNote],
    phrase_id: str | None = None,
    hints_used: int = 0,
    speed_scale: float = 1.0,
    count_in_end_s: float = 0.0,
    tolerance_beats: float = DEFAULT_RHYTHM_TOLERANCE_BEATS,
    latency_offset_s: float = 0.0,
    disconnected: bool = False,
) -> dict[str, object]:
    """Deterministic Python evaluation entrypoint for Phase C practice & test modes."""
    if mode not in SUPPORTED_PRACTICE_MODES:
        raise ValueError(f"unsupported practice mode {mode!r}; allowed: {sorted(SUPPORTED_PRACTICE_MODES)}")
    if not isinstance(hints_used, int) or isinstance(hints_used, bool) or hints_used < 0:
        raise ValueError("hints_used must be a non-negative integer")

    events, start_beat, end_beat = slice_piece_events(piece, phrase_id)
    target_notes = tuple(ev for ev in events if isinstance(ev, NoteContentEvent))

    if mode == "free_practice":
        return {
            "mode": mode,
            "effective_mode": "free_practice",
            "piece_id": piece.id,
            "phrase_id": phrase_id,
            "scored": False,
            "disconnected": disconnected,
            "alignment": None,
            "rhythm": None,
            "overlap_and_duration": summarize_overlap_and_duration(performed_notes),
            "hints_used": 0,
            "feedback": format_attempt_feedback_he(
                align_sequences_v1(target_notes, performed_notes),
                disconnected=disconnected,
                free_practice=True,
            ),
        }

    if disconnected:
        return {
            "mode": mode,
            "effective_mode": mode,
            "piece_id": piece.id,
            "phrase_id": phrase_id,
            "scored": False,
            "disconnected": True,
            "alignment": None,
            "rhythm": None,
            "overlap_and_duration": summarize_overlap_and_duration(performed_notes),
            "hints_used": hints_used,
            "guided_passed": False,
            "independent_eligible": False,
            "feedback": {
                "focus_type": "disconnected",
                "headline": "חיבור התקן ה־MIDI נותק באמצע הניסיון.",
                "expected": None,
                "played": None,
                "action": "הניסיון הושהה ואינו נספר בציון. חבר מחדש והתחל שוב.",
            },
        }

    alignment = align_sequences_v1(target_notes, performed_notes)
    rhythm_eval: RhythmEvaluationV1 | None = None
    if mode == "rhythm_practice":
        rhythm_eval = evaluate_rhythm_v1(
            alignment,
            tempo_bpm=piece.tempo_bpm,
            speed_scale=speed_scale,
            phrase_start_beat=start_beat,
            count_in_end_s=count_in_end_s,
            tolerance_beats=tolerance_beats,
            latency_offset_s=latency_offset_s,
        )

    converted_to_guided = mode == "independent_test" and hints_used > 0
    effective_mode = "guided" if converted_to_guided else mode
    guided_passed = alignment.meets_threshold(DEFAULT_PASS_THRESHOLD) and hints_used <= GUIDED_MAX_HINTS
    independent_eligible = (mode == "independent_test") and (not converted_to_guided) and alignment.meets_threshold(DEFAULT_PASS_THRESHOLD)

    return {
        "mode": mode,
        "effective_mode": effective_mode,
        "converted_to_guided": converted_to_guided,
        "piece_id": piece.id,
        "phrase_id": phrase_id,
        "start_beat": start_beat,
        "end_beat": end_beat,
        "scored": True,
        "disconnected": False,
        "alignment": alignment.to_dict(),
        "rhythm": rhythm_eval.to_dict() if rhythm_eval is not None else None,
        "overlap_and_duration": summarize_overlap_and_duration(performed_notes),
        "hints_used": hints_used,
        "guided_passed": guided_passed,
        "independent_eligible": independent_eligible,
        "feedback": format_attempt_feedback_he(
            alignment,
            rhythm=rhythm_eval,
            disconnected=False,
            free_practice=False,
        ),
    }
