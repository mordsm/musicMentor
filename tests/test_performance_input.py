from app.melody.models import Melody, NoteEvent
from app.performance.alignment import align_performance
from app.performance_input import RecordedAudioInput, SimulatedMidiInput


class FakeTranscriber:
    def transcribe_audio_file(self, path):
        return Melody.from_notes("recording", "recording", (NoteEvent(60, 0, .5), NoteEvent(62, .6, .5)))


def test_audio_and_midi_produce_same_analysis_for_same_notes():
    notes = (NoteEvent(60, 0, .5), NoteEvent(62, .6, .5))
    reference = Melody.from_notes("exercise", "exercise", notes)
    audio = RecordedAudioInput("unused", FakeTranscriber(), "session")
    midi = SimulatedMidiInput(notes, "session")
    audio.start()
    midi.start()
    a = Melody.from_notes("attempt", "attempt", tuple(audio.events()))
    b = Melody.from_notes("attempt", "attempt", tuple(midi.events()))
    assert [e.event_type for e in align_performance(reference, a).events] == [e.event_type for e in align_performance(reference, b).events]
    assert a.notes[0].velocity is None
    assert b.notes[0].session_id == "session"


def test_stop_prevents_remaining_events():
    adapter = SimulatedMidiInput((NoteEvent(60), NoteEvent(62)), "session")
    adapter.start()
    events = adapter.events()
    next(events)
    adapter.stop()
    assert list(events) == []
