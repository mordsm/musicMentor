from app.evaluation.live_synthetic import generated_cases


def test_generated_audio_contains_only_labeled_notes():
    cases = generated_cases()
    assert [case.name for case in cases] == ["scale", "repeated", "harmonic_noise"]
    assert [len(case.expected) for case in cases] == [3, 2, 3]
