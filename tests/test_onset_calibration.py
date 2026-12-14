from app.evaluation.onset_calibration import score_notes, synthetic_cases
from app.melody.models import NoteEvent


def test_matching_is_one_to_one_and_penalizes_false_splits():
    expected = (NoteEvent(69, .1), NoteEvent(69, .5))
    actual = (NoteEvent(69, .11), NoteEvent(69, .12), NoteEvent(69, .51))
    score = score_notes(expected, actual, onset_tolerance=.1)
    assert score["matched"] == 2 and score["precision"] == 2 / 3
    assert score["recall"] == 1 and score["f1"] == .8


def test_synthetic_cases_have_distinct_expected_note_counts():
    cases = synthetic_cases(sample_rate=1000)
    assert [len(case.expected) for case in cases] == [1, 1, 2]
    assert all(len(case.samples) > 0 for case in cases)


def test_onset_error_percentiles_and_unmatched_counts():
    result = score_notes((NoteEvent(69, 0), NoteEvent(69, 1)), (NoteEvent(69, .1), NoteEvent(69, 1.2), NoteEvent(70, 2)), onset_tolerance=.3)
    assert result["false_positives"] == 1 and result["false_negatives"] == 0
    assert abs(result["onset_error_p50_seconds"] - .15) < 1e-9
    assert abs(result["onset_error_p95_seconds"] - .195) < 1e-9
    empty = score_notes((NoteEvent(69, 0),), ())
    assert empty["onset_error_p95_seconds"] is None
