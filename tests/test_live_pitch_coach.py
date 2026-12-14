import numpy as np
from app.transcription.streaming import estimate_pitch
from app.transcription.note_tracker import StableNoteTracker
from app.lesson.live_coach import LiveCoach
from app.melody.models import Melody


def test_live_pitch_and_finalized_note():
    rate = 16000
    samples = .2 * np.sin(2 * np.pi * 440 * np.arange(2048) / rate)
    observation = estimate_pitch(samples, rate)
    assert observation[0] == 69
    tracker = StableNoteTracker(rate, 2048, "s", stable_frames=2, release_frames=2)
    assert tracker.update(observation, 0) == ()
    tracker.update(observation, .128)
    tracker.update(None, .256)
    notes = tracker.update(None, .384)
    assert len(notes) == 1 and notes[0].pitch == 69 and notes[0].session_id == "s"


def test_coach_suppresses_uncertain_and_rate_limits():
    from app.melody.models import NoteEvent
    ref = Melody.from_pitches("x", "x", [60, 62, 64])
    coach = LiveCoach(ref, min_confidence=.9, cooldown_seconds=2)
    assert coach.observe(NoteEvent(61, confidence=.3), 0) is None
    assert coach.index == 0
    assert coach.observe(NoteEvent(61, confidence=.95), 1).expected == 60
    assert coach.observe(NoteEvent(63, confidence=.95), 2) is None


def test_uncertain_note_stops_evaluation_without_advancing():
    from app.melody.models import NoteEvent
    coach = LiveCoach(Melody.from_pitches("x", "x", [60]))
    assert coach.observe(NoteEvent(61, confidence=.5), .5) is None
    assert coach.uncertain and coach.index == 0


def test_short_silence_closes_note_without_extra_release_frames():
    tracker = StableNoteTracker(16000, 1024, "s", stable_frames=2, release_frames=1)
    tracker.update((69, .95, .1), 0.0)
    tracker.update((69, .95, .1), .064)
    notes = tracker.update(None, .128)
    assert len(notes) == 1 and notes[0].duration == .128
    assert tracker.update((69, .95, .1), .192) == ()
    assert tracker.update((69, .95, .1), .256) == ()
    assert tracker.update(None, .320)[0].start_time == .192
