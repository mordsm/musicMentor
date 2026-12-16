"""Authoritative Private Lesson Teacher Engine (Spec v1.0)."""

from app.teacher_v1.adaptation import SessionPaceTracker, normalize_communication_style, normalize_energy_mode
from app.teacher_v1.dialogue import DialogueGenerator, describe_melodic_contour, friendly_pitch_name
from app.teacher_v1.memory import LessonPlan, plan_next_lesson
from app.teacher_v1.models import (
    AudioDirective,
    Decision,
    GuidedAttemptMetrics,
    HintLevel,
    LessonState,
    Observation,
    TeacherConfig,
)
from app.teacher_v1.orchestrator import LessonSession, TeacherOrchestrator
from app.teacher_v1.policy import ActiveGuidedAttempt, PolicyOutcome, build_targeted_micro_segment
from app.teacher_v1.voice import VoiceCommandParseResult, parse_english_voice_command

__all__ = [
    "ActiveGuidedAttempt",
    "AudioDirective",
    "Decision",
    "DialogueGenerator",
    "GuidedAttemptMetrics",
    "HintLevel",
    "LessonPlan",
    "LessonSession",
    "LessonState",
    "Observation",
    "PolicyOutcome",
    "TeacherConfig",
    "TeacherOrchestrator",
    "VoiceCommandParseResult",
    "build_targeted_micro_segment",
    "describe_melodic_contour",
    "friendly_pitch_name",
    "parse_english_voice_command",
    "plan_next_lesson",
]
