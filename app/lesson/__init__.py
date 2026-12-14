"""Orchestrate a selected exercise while leaving audio and speech to adapters."""

from app.api.exercise import ExerciseResult, evaluate_exercise
from app.lesson.state import LessonPhase, LessonState
from app.melody.models import Melody
from app.performance_input import PerformanceInput


class Lesson:
    def __init__(self, reference: Melody, source: PerformanceInput) -> None:
        if not reference.notes:
            raise ValueError("reference exercise must contain notes")
        self.reference = reference
        self.source = source
        self.state = LessonState()
        self.last_result: ExerciseResult | None = None

    def demonstrate(self) -> None:
        self.state.transition(LessonPhase.DEMONSTRATE)

    def begin_practice(self) -> None:
        if self.state.phase != LessonPhase.DEMONSTRATE:
            raise RuntimeError("demonstration must precede practice")
        self.last_result = None
        self.source.start()
        self.state.transition(LessonPhase.LISTEN_MUSIC)

    def finish_practice(self, performance_id: str) -> ExerciseResult:
        if self.state.phase != LessonPhase.LISTEN_MUSIC:
            raise RuntimeError("music input is not active")
        try:
            try:
                notes = tuple(self.source.events())
            except BaseException as capture_error:
                try:
                    self.source.stop()
                except Exception as cleanup_error:
                    capture_error.add_note(f"Input cleanup also failed: {cleanup_error}")
                raise
            else:
                self.source.stop()
            self.state.transition(LessonPhase.ANALYZE)
            performed = Melody.from_notes(performance_id, "performance", notes)
            self.last_result = evaluate_exercise(self.reference, performed)
            return self.last_result
        finally:
            # A failed attempt must leave capture and cannot reuse old feedback.
            if self.state.phase == LessonPhase.LISTEN_MUSIC:
                self.state.transition(LessonPhase.ANALYZE)
            if self.state.phase == LessonPhase.ANALYZE:
                self.state.transition(LessonPhase.FEEDBACK)

    def pause(self) -> None:
        if self.state.phase == LessonPhase.LISTEN_MUSIC:
            try:
                self.source.stop()
            finally:
                # A partial capture cannot safely be resumed as a complete attempt.
                self.state.transition(LessonPhase.ANALYZE)
                self.state.transition(LessonPhase.FEEDBACK)
        self.state.transition(LessonPhase.PAUSE)

    def stop(self) -> None:
        try:
            if self.state.phase == LessonPhase.LISTEN_MUSIC:
                self.source.stop()
        finally:
            self.state.transition(LessonPhase.STOPPED)
