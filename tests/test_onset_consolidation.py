from app.transcription.onsets import consolidate_onsets


def test_cluster_attack_peaks_and_preserve_separate_attacks():
    assert consolidate_onsets([10, 20, 50, 51], 100, 1, merge_seconds=.12) == (20, 51)
    assert consolidate_onsets([], 100, 1) == ()
