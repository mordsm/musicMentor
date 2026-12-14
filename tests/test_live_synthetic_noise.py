from app.evaluation.live_synthetic import evaluate_live_case, generated_cases


def test_stream_handles_generated_harmonic_and_background_noise():
    report = evaluate_live_case(generated_cases()[2])
    assert report["pitches"] == [60, 62, 64]
    assert report["matched"] == 3
    assert report["processing_p95_seconds"] >= report["processing_p50_seconds"] >= 0
