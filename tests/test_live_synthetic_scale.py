from app.evaluation.live_synthetic import generated_cases, evaluate_live_case


def test_generated_stream_detects_expected_scale():
    case = generated_cases()[0]
    report = evaluate_live_case(case)
    assert report["pitches"] == [60, 62, 64]
    assert report["matched"] == 3 and report["false_positives"] == 0
    assert report["synthetic"] is True


def test_stream_callback_receives_all_events():
    from app.evaluation.live_synthetic import events_from_samples
    case = generated_cases()[0]
    seen = []
    notes, times = events_from_samples(case.samples, case.sample_rate, on_note=lambda note, t: seen.append(note.pitch) or False)
    assert seen == [60, 62, 64] and len(notes) == len(times) == 3
