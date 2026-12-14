"""Conservative signal checks; thresholds require real-device calibration."""

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class SignalQuality:
    usable: bool
    reason: str
    rms: float
    clipped_fraction: float


def assess_signal(samples, *, minimum_rms=0.005, maximum_clipped_fraction=0.01):
    if not 0 <= minimum_rms <= 1 or not 0 <= maximum_clipped_fraction <= 1:
        raise ValueError("signal thresholds must be between 0 and 1")
    values = np.asarray(samples, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError("signal must be mono")
    if not values.size:
        return SignalQuality(False, "no audio captured", 0.0, 0.0)
    if not np.isfinite(values).all():
        return SignalQuality(False, "invalid audio samples", 0.0, 0.0)
    rms = float(np.sqrt(np.mean(values * values)))
    clipped = float(np.mean(np.abs(values) >= 0.999))
    if clipped > maximum_clipped_fraction:
        return SignalQuality(False, "audio is clipped", rms, clipped)
    if rms < minimum_rms:
        return SignalQuality(False, "audio is too quiet", rms, clipped)
    return SignalQuality(True, "signal level accepted", rms, clipped)
