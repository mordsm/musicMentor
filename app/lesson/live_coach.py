"""Feedback policy for a known, monophonic exercise."""
from dataclasses import dataclass


@dataclass(frozen=True)
class LiveFeedback:
    index: int
    expected: int
    played: int
    confidence: float
    detected_at: float


class LiveCoach:
    def __init__(self, reference, *, min_confidence=.9, cooldown_seconds=2.0):
        self.reference = reference
        self.min_confidence = min_confidence
        self.cooldown_seconds = cooldown_seconds
        self.index = 0
        self.last_feedback = float("-inf")
        self.uncertain = False

    def observe(self, note, detected_at):
        if self.index >= len(self.reference.notes):
            return None
        if note.confidence < self.min_confidence:
            self.uncertain = True
            return None
        expected = self.reference.notes[self.index].pitch
        index = self.index
        self.index += 1
        if note.pitch == expected or detected_at - self.last_feedback < self.cooldown_seconds:
            return None
        self.last_feedback = detected_at
        return LiveFeedback(index, expected, note.pitch, note.confidence, detected_at)
