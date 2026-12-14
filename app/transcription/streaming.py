"""Conservative short-window monophonic pitch estimator for experimental streaming."""
import numpy as np


def estimate_pitch(samples, sample_rate, *, min_hz=80, max_hz=1000, min_rms=.01, min_confidence=.85):
    data = np.asarray(samples, dtype=np.float64).reshape(-1)
    if len(data) < 4 or not np.isfinite(data).all():
        return None
    if np.mean(np.abs(data) >= .999) > .01:
        return None
    data = data - np.mean(data)
    rms = float(np.sqrt(np.mean(data * data)))
    if rms < min_rms:
        return None
    low = max(1, int(sample_rate / max_hz))
    high = min(len(data) // 2, int(sample_rate / min_hz))
    if high <= low:
        return None
    scores = []
    for lag in range(low, high + 1):
        a, b = data[:-lag], data[lag:]
        norm = np.sqrt(np.dot(a, a) * np.dot(b, b))
        scores.append(float(np.dot(a, b) / norm) if norm else 0.0)
    peaks = [i for i in range(1, len(scores) - 1) if scores[i] >= scores[i-1] and scores[i] > scores[i+1] and scores[i] >= min_confidence]
    if not peaks:
        return None
    # Prefer the earliest strong periodic peak to reduce octave-down errors.
    best = peaks[0]
    frequency = sample_rate / (low + best)
    pitch = round(69 + 12 * np.log2(frequency / 440.0))
    if not 0 <= pitch <= 127:
        return None
    return int(pitch), scores[best], rms
