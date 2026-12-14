from app.melody.models import Melody, NoteEvent
from app.performance.alignment import align_performance


def melody(name, times, pitches=(60, 62, 64, 65, 67)):
    return Melody.from_notes(name, name, tuple(NoteEvent(pitch, time, .5) for pitch, time in zip(pitches, times)))


def test_onsets_adjust_for_tempo_and_start_offset():
    result = align_performance(melody("ref", [0, 1, 2, 3, 4]), melody("played", [5, 7, 9, 11, 13]))
    assert [event.onset_delta for event in result.events] == [0, 0, 0, 0, 0]


def test_local_onset_deviation_and_missing_note():
    ref = melody("ref", [0, 1, 2, 3, 4])
    played = melody("played", [0, 1, 2.4, 3, 4])
    events = align_performance(ref, played).events
    assert events[2].onset_delta == .4
    missing = align_performance(ref, melody("played", [0, 1, 3, 4], (60, 62, 65, 67)))
    assert next(event for event in missing.events if event.performed_note is None).onset_delta is None


def test_too_few_matches_does_not_invent_tempo():
    events = align_performance(melody("ref", [0, 1], (60, 62)), melody("played", [0, 2], (60, 62))).events
    assert all(event.onset_delta is None for event in events)
