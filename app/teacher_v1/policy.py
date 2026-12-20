"""Deterministic pedagogical policy for MusicMentor Private Lesson (§6, §8, §9)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from app.content.projections import SegmentRef
from app.content.schema import NoteContentEvent, PieceV1
from app.teacher_v1.dialogue import friendly_pitch_name
from app.teacher_v1.models import GuidedAttemptMetrics, HintLevel, TeacherConfig


@dataclass
class ActiveGuidedAttempt:
    """Authoritative state for a single guided or targeted attempt."""

    attempt_id: str
    segment: SegmentRef
    indexed_notes: tuple[tuple[int, NoteContentEvent], ...]
    hint_level: HintLevel
    is_targeted: bool = False
    cursor: int = 0
    errors_at_current_pos: int = 0
    fluent_streak: int = 0
    hesitation_prompted_at_pos: int | None = None
    target_highlighted_at_pos: bool = False
    last_matched_pitch: int | None = None
    last_matched_time_s: float | None = None
    last_matched_channel: int | None = None
    metrics: GuidedAttemptMetrics = field(init=False)

    def __post_init__(self) -> None:
        self.metrics = GuidedAttemptMetrics(
            expected_count=len(self.indexed_notes),
            hint_level_used=self.hint_level,
        )

    @property
    def completed(self) -> bool:
        return self.cursor >= len(self.indexed_notes)

    @property
    def current_pair(self) -> tuple[int, NoteContentEvent] | None:
        if self.completed:
            return None
        return self.indexed_notes[self.cursor]


@dataclass(frozen=True)
class PolicyOutcome:
    """Pure policy output consumed by the orchestrator to construct a Decision."""

    action: str
    reason_code: str
    utterance_intent: str | None
    utterance_ctx: dict[str, object]
    highlight_target_key: bool = False
    trigger_targeted_segment: SegmentRef | None = None
    demo_tempo_scale: float | None = None
    completed_attempt: bool = False
    offer_actions: tuple[str, ...] = ()


def build_targeted_micro_segment(
    piece: PieceV1,
    parent_segment: SegmentRef,
    phrase_note_count: int,
    failed_local_pos: int,
) -> SegmentRef:
    """Isolate 2-3 notes including the preceding note when available (§6)."""
    base_offset = parent_segment.start_note_index or 0
    abs_pos = base_offset + failed_local_pos
    start_idx = max(0, abs_pos - 1)
    # Include preceding note + failed note (+ optional following note up to 3 notes total)
    end_idx = min(phrase_note_count, start_idx + 3)
    if end_idx - start_idx < 2 and start_idx > 0:
        start_idx = max(0, end_idx - 2)
    return SegmentRef(
        piece_id=piece.id,
        piece_revision=piece.revision,
        phrase_id=parent_segment.phrase_id,
        start_note_index=start_idx,
        end_note_index=end_idx,
        step_id=parent_segment.step_id,
        label="targeted transition",
    )


def process_guided_note(
    attempt: ActiveGuidedAttempt,
    *,
    piece: PieceV1,
    phrase_note_count: int,
    actual_pitch: int,
    note_duration_s: float | None,
    velocity: int | None,
    config: TeacherConfig,
    targeted_cycles_used: int,
) -> PolicyOutcome:
    """Deterministic step-by-step pedagogical evaluation of one played MIDI note (§6, §8)."""
    if attempt.completed or attempt.current_pair is None:
        return PolicyOutcome(
            action="ignore_after_complete",
            reason_code="attempt_already_completed",
            utterance_intent=None,
            utterance_ctx={},
            completed_attempt=True,
        )

    if note_duration_s is not None and note_duration_s > 0:
        attempt.metrics.duration_available = True
    if velocity is not None and velocity > 0:
        attempt.metrics.velocity_available = True

    ev_idx, expected = attempt.current_pair

    if actual_pitch != expected.pitch:
        attempt.errors_at_current_pos += 1
        attempt.fluent_streak = 0
        attempt.metrics.wrong_attempts_count += 1
        attempt.metrics.extra_notes_count += 1
        # Record exact mistake location on first error at this position so review ALWAYS explains WHERE
        if attempt.errors_at_current_pos == 1:
            attempt.metrics.mistake_details.append(
                {
                    "note_number": attempt.cursor + 1,
                    "event_index": ev_idx,
                    "expected_pitch": expected.pitch,
                    "expected_name": friendly_pitch_name(expected.pitch),
                    "played_pitch": actual_pitch,
                    "played_name": friendly_pitch_name(actual_pitch),
                }
            )

        prev_spelling = (
            attempt.indexed_notes[attempt.cursor - 1][1].spelling if attempt.cursor > 0 else "START"
        )
        t_key = f"{prev_spelling}->{expected.spelling}"
        attempt.metrics.transition_errors[t_key] = attempt.metrics.transition_errors.get(t_key, 0) + 1

        # 3rd consecutive error at same position -> isolate 2-3 note micro-segment (bounded!)
        if attempt.errors_at_current_pos >= 3:
            if attempt.is_targeted and targeted_cycles_used >= config.max_targeted_cycles:
                return PolicyOutcome(
                    action="offer_break_or_skip",
                    reason_code="bounded_targeted_cycles_reached",
                    utterance_intent="bounded_break_offer",
                    utterance_ctx={},
                    highlight_target_key=True,
                    offer_actions=("continue_guided", "slower_demo", "skip_unit", "pause"),
                )
            if not attempt.is_targeted and phrase_note_count >= 2:
                micro = build_targeted_micro_segment(piece, attempt.segment, phrase_note_count, attempt.cursor)
                return PolicyOutcome(
                    action="isolate_micro_segment",
                    reason_code="three_errors_same_position",
                    utterance_intent="targeted_isolation",
                    utterance_ctx={},
                    highlight_target_key=True,
                    trigger_targeted_segment=micro,
                    demo_tempo_scale=config.slow_demo_tempo_scale,
                )

        # 2nd error at same position -> highlight target key visually
        if attempt.errors_at_current_pos >= 2:
            attempt.target_highlighted_at_pos = True
            return PolicyOutcome(
                action="highlight_target",
                reason_code="second_error_same_position",
                utterance_intent="correction_second",
                utterance_ctx={
                    "expected_pitch": expected.pitch,
                    "expected_finger": expected.fingering,
                    "allow_finger": attempt.hint_level.exposes_fingering,
                },
                highlight_target_key=True,
            )

        # 1st wrong pitch -> concise specific cue, remain at expected note
        return PolicyOutcome(
            action="correct_pitch",
            reason_code="first_error_at_position",
            utterance_intent="correction_first",
            utterance_ctx={
                "played_pitch": actual_pitch,
                "expected_pitch": expected.pitch,
            },
            highlight_target_key=attempt.target_highlighted_at_pos,
        )

    # Correct pitch!
    had_error_here = attempt.errors_at_current_pos > 0
    if not had_error_here:
        attempt.metrics.first_pass_correct_count += 1
        # Independent position = first-pass correct without active target hints or corrective cues (§8)
        if not attempt.hint_level.exposes_target_key and not attempt.target_highlighted_at_pos:
            attempt.metrics.independent_count += 1
    attempt.metrics.completed_count += 1
    attempt.fluent_streak += 1
    attempt.cursor += 1
    attempt.errors_at_current_pos = 0
    attempt.target_highlighted_at_pos = False
    attempt.hesitation_prompted_at_pos = None

    if attempt.completed:
        return PolicyOutcome(
            action="complete_attempt",
            reason_code="all_expected_notes_completed",
            utterance_intent=None,
            utterance_ctx={},
            completed_attempt=True,
        )

    # §6: Prefer silence during fluent playing; after fixing an error, immediately cue the next note to continue smoothly
    if had_error_here:
        next_note = attempt.current_pair[1] if attempt.current_pair is not None else None
        return PolicyOutcome(
            action="advance_after_recovery",
            reason_code="recovered_from_error",
            utterance_intent="recovery",
            utterance_ctx={
                "next_pitch": next_note.pitch if next_note is not None else None,
                "next_finger": next_note.fingering if (next_note is not None and attempt.hint_level.exposes_fingering) else None,
            },
        )

    return PolicyOutcome(
        action="advance_silent",
        reason_code="fluent_playing_prefer_silence",
        utterance_intent=None,
        utterance_ctx={},
    )


def evaluate_hesitation(
    attempt: ActiveGuidedAttempt,
    *,
    idle_seconds: float,
    config: TeacherConfig,
    threshold_override_s: float | None = None,
) -> PolicyOutcome | None:
    """Single gentle prompt after adaptive idle threshold in READY/GUIDED_PLAY; never nags twice at same position (§6)."""
    if attempt.completed:
        return None
    threshold = float(threshold_override_s) if threshold_override_s is not None else config.hesitation_timeout_s
    if idle_seconds < threshold:
        return None
    if attempt.hesitation_prompted_at_pos == attempt.cursor:
        return None
    attempt.hesitation_prompted_at_pos = attempt.cursor
    return PolicyOutcome(
        action="gentle_hesitation_prompt",
        reason_code="idle_threshold_reached",
        utterance_intent="hesitation",
        utterance_ctx={},
        offer_actions=("repeat_demo", "slower_demo"),
    )
