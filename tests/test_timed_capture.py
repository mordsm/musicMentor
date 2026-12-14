import pytest
from app.lesson.timed_capture import wait_for_capture


def test_capture_uses_monotonic_deadline():
    now = [10.0]
    waits = []
    def sleep(duration):
        waits.append(duration)
        now[0] += duration
    wait_for_capture(.25, clock=lambda: now[0], sleep=sleep)
    assert now[0] >= 10.25
    assert all(0 < value <= .1 for value in waits)


@pytest.mark.parametrize("value", [0, -1, 29, float("nan"), float("inf")])
def test_invalid_duration_is_rejected(value):
    with pytest.raises(ValueError):
        wait_for_capture(value)
