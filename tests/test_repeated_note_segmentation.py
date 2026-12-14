from app.transcription.librosa_transcriber import notes_from_f0_track


def segment(onsets, duration=.2):
    return notes_from_f0_track([440.] * 8, [True] * 8, [.9] * 8, sample_rate=10,
                               hop_length=1, min_note_duration=duration, min_confidence=.2,
                               onset_frames=onsets)


def test_repeated_pitch_split_at_attack():
    notes = segment([4])
    assert [n.pitch for n in notes] == [69, 69]
    assert [n.duration for n in notes] == [.4, .4]
    assert [n.start_time for n in notes] == [0, .4]


def test_attack_too_close_to_edge_does_not_drop_note():
    assert len(segment([1, 7])) == 1
    assert len(segment([])) == 1


def test_repeated_segments_keep_confidence_and_duration():
    notes = segment([4])
    assert all(note.confidence == .9 for note in notes)
    assert sum(note.duration for note in notes) == .8


def test_guard_excludes_start_and_end_attacks():
    notes = notes_from_f0_track([440.] * 20, [True] * 20, [.9] * 20, sample_rate=100,
                                hop_length=1, min_note_duration=.02, min_confidence=.2,
                                onset_frames=[4, 10, 18], onset_guard_seconds=.05)
    assert [n.duration for n in notes] == [.1, .1]
