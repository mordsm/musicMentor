"""Wait for a bounded capture using a monotonic clock."""
import math
import time


def wait_for_capture(seconds, *, clock=time.monotonic, sleep=time.sleep):
    if not math.isfinite(seconds) or not 0 < seconds <= 28:
        raise ValueError("capture duration must be greater than 0 and at most 28 seconds")
    deadline = clock() + seconds
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return
        sleep(min(remaining, 0.1))
