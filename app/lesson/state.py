"""Lesson phases keep speech, playback and music capture separate."""

from enum import StrEnum


class LessonPhase(StrEnum):
    LISTEN_SPEECH = "listen_speech"
    DEMONSTRATE = "demonstrate"
    LISTEN_MUSIC = "listen_music"
    ANALYZE = "analyze"
    FEEDBACK = "feedback"
    PAUSE = "pause"
    STOPPED = "stopped"


class LessonState:
    def __init__(self) -> None:
        self.phase = LessonPhase.LISTEN_SPEECH
        self._resume_phase = None

    def transition(self, target: LessonPhase) -> None:
        if self.phase == LessonPhase.STOPPED:
            raise RuntimeError("lesson is stopped")
        if target == LessonPhase.STOPPED:
            self.phase = target
            self._resume_phase = None
            return
        if target == LessonPhase.PAUSE:
            if self.phase != LessonPhase.PAUSE:
                self._resume_phase = self.phase
                self.phase = target
            return
        if self.phase == LessonPhase.PAUSE:
            raise RuntimeError("resume the lesson before transitioning")
        allowed = {
            LessonPhase.LISTEN_SPEECH: {LessonPhase.DEMONSTRATE},
            LessonPhase.DEMONSTRATE: {LessonPhase.LISTEN_MUSIC},
            LessonPhase.LISTEN_MUSIC: {LessonPhase.ANALYZE},
            LessonPhase.ANALYZE: {LessonPhase.FEEDBACK},
            LessonPhase.FEEDBACK: {LessonPhase.LISTEN_SPEECH, LessonPhase.DEMONSTRATE},
        }
        if target not in allowed[self.phase]:
            raise ValueError(f"invalid lesson transition: {self.phase} -> {target}")
        self.phase = target

    def resume(self) -> None:
        if self.phase != LessonPhase.PAUSE or self._resume_phase is None:
            raise RuntimeError("lesson is not paused")
        self.phase = self._resume_phase
        self._resume_phase = None
