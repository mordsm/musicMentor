"""V1.3 Practice evaluation, hint accounting, modes, and focused Hebrew feedback."""

from app.practice_v1.feedback_he import format_attempt_feedback_he, format_wait_note_feedback, hebrew_name_for_midi
from app.practice_v1.hints import GUIDED_MAX_HINTS, HINT_WEIGHTS, HintEvent, HintLedger
from app.practice_v1.modes import (
    IndependentTestBlock,
    IndependentTryRecord,
    SUPPORTED_PRACTICE_MODES,
    WaitForNoteSession,
    WrongAttemptRecord,
    evaluate_practice_attempt,
)
from app.practice_v1.scoring import (
    AlignedStep,
    DEFAULT_PASS_THRESHOLD,
    DEFAULT_RETENTION_THRESHOLD,
    DEFAULT_RHYTHM_TOLERANCE_BEATS,
    OP_PRIORITY,
    PerformedNote,
    RhythmEvaluationV1,
    RhythmNoteMetric,
    SequenceAlignmentV1,
    align_sequences_v1,
    evaluate_rhythm_v1,
    summarize_overlap_and_duration,
)

__all__ = [
    "AlignedStep",
    "DEFAULT_PASS_THRESHOLD",
    "DEFAULT_RETENTION_THRESHOLD",
    "DEFAULT_RHYTHM_TOLERANCE_BEATS",
    "GUIDED_MAX_HINTS",
    "HINT_WEIGHTS",
    "HintEvent",
    "HintLedger",
    "IndependentTestBlock",
    "IndependentTryRecord",
    "OP_PRIORITY",
    "PerformedNote",
    "RhythmEvaluationV1",
    "RhythmNoteMetric",
    "SUPPORTED_PRACTICE_MODES",
    "SequenceAlignmentV1",
    "WaitForNoteSession",
    "WrongAttemptRecord",
    "align_sequences_v1",
    "evaluate_practice_attempt",
    "evaluate_rhythm_v1",
    "format_attempt_feedback_he",
    "format_wait_note_feedback",
    "hebrew_name_for_midi",
    "summarize_overlap_and_duration",
]
