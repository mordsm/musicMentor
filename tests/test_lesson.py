import pytest
from app.api.exercise import ExerciseStatus
from app.lesson import Lesson
from app.lesson.state import LessonPhase
from app.melody.models import Melody, NoteEvent
from app.performance_input import SimulatedMidiInput


def lesson(notes):
    reference = Melody.from_notes("exercise", "exercise", (NoteEvent(60), NoteEvent(62, 1)))
    return Lesson(reference, SimulatedMidiInput(tuple(notes), "session"))


def test_selected_exercise_loop_and_retry():
    tutor = lesson([NoteEvent(60), NoteEvent(63, 1)])
    with pytest.raises(RuntimeError):
        tutor.begin_practice()
    tutor.demonstrate()
    tutor.begin_practice()
    result = tutor.finish_practice("attempt")
    assert result.status == ExerciseStatus.READY
    assert result.alignment.wrong_count == 1
    assert tutor.state.phase == LessonPhase.FEEDBACK
    tutor.state.transition(LessonPhase.DEMONSTRATE)
    tutor.begin_practice()
    assert tutor.finish_practice("retry").status == ExerciseStatus.READY


def test_pause_discards_partial_attempt_and_stop():
    tutor = lesson([])
    tutor.demonstrate()
    tutor.begin_practice()
    tutor.pause()
    assert tutor.state.phase == LessonPhase.PAUSE
    assert tutor.last_result is None
    tutor.state.resume()
    assert tutor.state.phase == LessonPhase.FEEDBACK
    tutor.stop()
    assert tutor.state.phase == LessonPhase.STOPPED


def test_capture_failure_stops_source_and_allows_retry():
    class Disconnected(SimulatedMidiInput):
        def events(self):
            raise OSError("device disconnected")

    tutor = lesson([])
    tutor.source = Disconnected((), "session")
    tutor.demonstrate()
    tutor.begin_practice()
    with pytest.raises(OSError, match="device disconnected"):
        tutor.finish_practice("attempt")
    assert tutor.state.phase == LessonPhase.FEEDBACK
    assert tutor.last_result is None
    with pytest.raises(RuntimeError, match="not running"):
        tuple(SimulatedMidiInput.events(tutor.source))


def test_cleanup_failure_ends_attempt_and_clears_previous_result():
    class CleanupFailure(SimulatedMidiInput):
        def stop(self):
            super().stop()
            raise OSError("cleanup failed")

    tutor = lesson([NoteEvent(60)])
    tutor.demonstrate()
    tutor.begin_practice()
    tutor.finish_practice("first")
    assert tutor.last_result is not None
    tutor.source = CleanupFailure((NoteEvent(60),), "session")
    tutor.demonstrate()
    tutor.begin_practice()
    assert tutor.last_result is None
    with pytest.raises(OSError, match="cleanup failed"):
        tutor.finish_practice("second")
    assert tutor.state.phase == LessonPhase.FEEDBACK
    assert tutor.last_result is None


def test_capture_error_is_preserved_when_cleanup_also_fails():
    class Broken(SimulatedMidiInput):
        def events(self):
            raise OSError("capture failed")
        def stop(self):
            raise RuntimeError("cleanup failed")

    tutor = lesson([])
    tutor.source = Broken((), "session")
    tutor.demonstrate()
    tutor.begin_practice()
    with pytest.raises(OSError, match="capture failed") as error:
        tutor.finish_practice("attempt")
    assert any("cleanup failed" in note for note in error.value.__notes__)
    assert tutor.state.phase == LessonPhase.FEEDBACK


def test_stop_failure_still_stops_lesson():
    class Broken(SimulatedMidiInput):
        def stop(self):
            raise OSError("device failure")
    tutor = lesson([])
    tutor.source = Broken((), "session")
    tutor.demonstrate()
    tutor.begin_practice()
    with pytest.raises(OSError):
        tutor.stop()
    assert tutor.state.phase == LessonPhase.STOPPED
