"""Summarize measured local finalized-note event delays, not spoken-output latency."""
import math
import numpy as np


def summarize_detection_delays(notes, detection_times):
    if len(notes) != len(detection_times):
        raise ValueError("each note needs a corresponding detection time")
    delays = []
    for note, timestamp in zip(notes, detection_times, strict=True):
        if not math.isfinite(timestamp):
            raise ValueError("detection time must be finite")
        delay = timestamp - (note.start_time + note.duration)
        if delay < -1e-6:
            raise ValueError("detection cannot precede the finalized note")
        delays.append(max(0.0, delay))
    if not delays:
        return {"count": 0, "p50_seconds": None, "p95_seconds": None}
    return {"count": len(delays), "p50_seconds": float(np.percentile(delays, 50)),
            "p95_seconds": float(np.percentile(delays, 95))}
