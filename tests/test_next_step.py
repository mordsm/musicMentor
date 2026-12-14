from app.learning.next_step import next_step


def row(correct=3, wrong=0, missing=0, extra=0):
    return {"correct": correct, "wrong": wrong, "missing": missing, "extra": extra}


def test_recommendation_uses_three_recent_comparable_attempts():
    assert next_step([], source="microphone").action == "practice"
    assert next_step([row()], source="microphone").action == "repeat"
    assert next_step([row(), row(), row()], source="microphone").action == "consider_next"
    assert next_step([row(), row(wrong=1), row()], source="microphone").action == "focused_practice"
    assert next_step([row(), row(), row()], source="simulated").action == "try_real_input"
