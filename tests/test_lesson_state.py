import pytest
from app.lesson.state import LessonPhase, LessonState


def test_phase_order_pause_resume_and_stop():
    state = LessonState()
    with pytest.raises(ValueError):
        state.transition(LessonPhase.LISTEN_MUSIC)
    state.transition(LessonPhase.DEMONSTRATE)
    state.transition(LessonPhase.PAUSE)
    with pytest.raises(RuntimeError):
        state.transition(LessonPhase.LISTEN_MUSIC)
    state.resume()
    assert state.phase == LessonPhase.DEMONSTRATE
    state.transition(LessonPhase.LISTEN_MUSIC)
    state.transition(LessonPhase.STOPPED)
    with pytest.raises(RuntimeError):
        state.resume()
