from app.progress.attempt_summary import describe_history


def test_history_empty_and_comparison_does_not_claim_improvement():
    assert "אין ניסיונות" in describe_history(())
    rows = ({"correct": 3, "wrong": 1, "missing": 0, "extra": 0},
            {"correct": 4, "wrong": 0, "missing": 0, "extra": 0})
    summary = describe_history(rows)
    assert "4 תווים תואמים" in summary and "בניסיון הקודם: 3" in summary
    assert "השתפר" not in summary
