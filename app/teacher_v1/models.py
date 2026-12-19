"""Core data contracts for MusicMentor Private Lesson teacher engine (Spec v1.0)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from fractions import Fraction
from typing import Any

from app.content.projections import SegmentRef


class LessonState(str, Enum):
    IDLE = "IDLE"
    RESTORE = "RESTORE"
    GREETING = "GREETING"
    PLAN = "PLAN"
    EXPLAIN = "EXPLAIN"
    DEMONSTRATE = "DEMONSTRATE"
    READY = "READY"
    GUIDED_PLAY = "GUIDED_PLAY"
    TARGETED_PRACTICE = "TARGETED_PRACTICE"
    REVIEW = "REVIEW"
    INDEPENDENT_CHECK = "INDEPENDENT_CHECK"
    SUMMARY = "SUMMARY"
    SAVE = "SAVE"
    END = "END"
    PAUSED = "PAUSED"
    DISCONNECTED = "DISCONNECTED"


class HintLevel(str, Enum):
    """Explicit hint fading levels (§9). Never exposed in independent tests."""

    H3 = "H3"  # Target key + note name + suggested finger
    H2 = "H2"  # Target key or note name
    H1 = "H1"  # Score/cursor only
    H0 = "H0"  # Independent score without target cues

    def faded_one(self) -> HintLevel:
        order = (HintLevel.H3, HintLevel.H2, HintLevel.H1, HintLevel.H0)
        idx = order.index(self)
        return order[min(idx + 1, len(order) - 1)]

    def restored_one(self) -> HintLevel:
        order = (HintLevel.H3, HintLevel.H2, HintLevel.H1, HintLevel.H0)
        idx = order.index(self)
        return order[max(idx - 1, 0)]

    @property
    def exposes_target_key(self) -> bool:
        return self in {HintLevel.H3, HintLevel.H2}

    @property
    def exposes_note_names(self) -> bool:
        return self in {HintLevel.H3, HintLevel.H2}

    @property
    def exposes_fingering(self) -> bool:
        return self == HintLevel.H3


@dataclass(frozen=True)
class TeacherConfig:
    """Configurable defaults for the Private Lesson teacher engine (§1, §4, §6)."""

    teacher_name: str = "Emma"
    speech_rate: float = 0.91
    speech_pitch: float = 0.96
    speech_volume: float = 0.72
    demo_tempo_scale: float = 1.0
    slow_demo_tempo_scale: float = 0.7
    hesitation_timeout_s: float = 10.0
    max_targeted_cycles: int = 2
    targeted_successes_to_fade: int = 2
    session_target_minutes: int = 12
    default_guided_hint_level: HintLevel = HintLevel.H3

    def to_dict(self) -> dict[str, object]:
        return {
            "teacher_name": self.teacher_name,
            "speech_rate": self.speech_rate,
            "speech_pitch": self.speech_pitch,
            "speech_volume": self.speech_volume,
            "demo_tempo_scale": self.demo_tempo_scale,
            "slow_demo_tempo_scale": self.slow_demo_tempo_scale,
            "hesitation_timeout_s": self.hesitation_timeout_s,
            "max_targeted_cycles": self.max_targeted_cycles,
            "targeted_successes_to_fade": self.targeted_successes_to_fade,
            "session_target_minutes": self.session_target_minutes,
            "default_guided_hint_level": self.default_guided_hint_level.value,
        }


@dataclass(frozen=True)
class Observation:
    """Structured real-time MIDI / session observation (§6)."""

    learner_id: str
    session_id: str
    attempt_id: str
    piece_id: str
    segment_id: str
    expected_note_index: int | None
    actual_pitch: int | None
    relative_time: float
    note_duration_if_available: float | None
    hint_level: HintLevel
    event_type: str  # note_correct | note_wrong | hesitation | attempt_complete | demo_complete | speech_complete | pause | resume | skip | disconnect | reconnect | stop

    def to_dict(self) -> dict[str, object]:
        return {
            "learner_id": self.learner_id,
            "session_id": self.session_id,
            "attempt_id": self.attempt_id,
            "piece_id": self.piece_id,
            "segment_id": self.segment_id,
            "expected_note_index": self.expected_note_index,
            "actual_pitch": self.actual_pitch,
            "relative_time": round(self.relative_time, 4),
            "note_duration_if_available": self.note_duration_if_available,
            "hint_level": self.hint_level.value,
            "event_type": self.event_type,
        }


@dataclass
class GuidedAttemptMetrics:
    """Separated guided-practice metrics without conflating with independent M/(N+I) (§8)."""

    expected_count: int
    first_pass_correct_count: int = 0
    completed_count: int = 0
    independent_count: int = 0
    extra_notes_count: int = 0
    wrong_attempts_count: int = 0
    transition_errors: dict[str, int] = field(default_factory=dict)
    mistake_details: list[dict[str, object]] = field(default_factory=list)
    hint_level_used: HintLevel = HintLevel.H3
    duration_available: bool = False
    velocity_available: bool = False

    def _ratio_and_pct(self, num: int, den: int) -> tuple[str | None, float | None]:
        if den <= 0:
            return None, None
        frac = Fraction(num, den)
        return f"{num}/{den}", round(float(frac) * 100.0, 2)

    @property
    def first_pass_accuracy(self) -> Fraction | None:
        return Fraction(self.first_pass_correct_count, self.expected_count) if self.expected_count > 0 else None

    @property
    def completion_rate(self) -> Fraction | None:
        return Fraction(self.completed_count, self.expected_count) if self.expected_count > 0 else None

    @property
    def independence_rate(self) -> Fraction | None:
        return Fraction(self.independent_count, self.expected_count) if self.expected_count > 0 else None

    def to_dict(self) -> dict[str, object]:
        fp_ratio, fp_pct = self._ratio_and_pct(self.first_pass_correct_count, self.expected_count)
        comp_ratio, comp_pct = self._ratio_and_pct(self.completed_count, self.expected_count)
        ind_ratio, ind_pct = self._ratio_and_pct(self.independent_count, self.expected_count)
        return {
            "expected_count": self.expected_count,
            "first_pass_correct_count": self.first_pass_correct_count,
            "first_pass_ratio": fp_ratio,
            "first_pass_percent": fp_pct,
            "completed_count": self.completed_count,
            "completion_ratio": comp_ratio,
            "completion_percent": comp_pct,
            "independent_count": self.independent_count,
            "independence_ratio": ind_ratio,
            "independence_percent": ind_pct,
            "extra_notes_count": self.extra_notes_count,
            "wrong_attempts_count": self.wrong_attempts_count,
            "transition_errors": dict(self.transition_errors),
            "mistake_details": list(self.mistake_details),
            "hint_level": self.hint_level_used.value,
            "duration_available": self.duration_available,
            "velocity_available": self.velocity_available,
            "note_hold_metric_status": "measured" if self.duration_available else "unavailable",
        }


@dataclass(frozen=True)
class AudioDirective:
    """Explicit speech/demo execution directive for the browser audio coordinator (§7)."""

    generation_token: int
    action: str  # "none" | "speak" | "demo" | "speak_then_demo" | "cancel_all"
    caption_text: str = ""
    speech_text: str = ""
    demo_tempo_scale: float = 1.0
    demo_event_indices: tuple[int, ...] = ()
    play_single_pitch: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "generation_token": self.generation_token,
            "action": self.action,
            "caption_text": self.caption_text,
            "speech_text": self.speech_text,
            "demo_tempo_scale": self.demo_tempo_scale,
            "demo_event_indices": list(self.demo_event_indices),
            "play_single_pitch": self.play_single_pitch,
        }


@dataclass(frozen=True)
class Decision:
    """Authoritative pedagogical decision emitted by the teacher engine (§6)."""

    action: str
    target_segment: SegmentRef | None
    hint_level: HintLevel
    tempo: float
    reason_code: str
    utterance_intent: str | None
    next_state: LessonState
    directive: AudioDirective
    highlight_target_key: bool = False
    offer_actions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "action": self.action,
            "target_segment": self.target_segment.to_dict() if self.target_segment else None,
            "hint_level": self.hint_level.value,
            "tempo": self.tempo,
            "reason_code": self.reason_code,
            "utterance_intent": self.utterance_intent,
            "next_state": self.next_state.value,
            "directive": self.directive.to_dict(),
            "highlight_target_key": self.highlight_target_key,
            "offer_actions": list(self.offer_actions),
        }
