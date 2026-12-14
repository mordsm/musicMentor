from app.evaluation.live_synthetic import generated_cases, evaluate_live_case


def test_generated_stream_separates_repeated_notes():
    report = evaluate_live_case(generated_cases()[1])
    assert report["pitches"] == [69, 69]
    assert report["matched"] == 2 and report["latency"]["count"] == 2
