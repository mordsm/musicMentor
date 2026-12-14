import numpy as np
from app.transcription.streaming import estimate_pitch


def test_clipped_raw_signal_and_weak_signal_are_rejected():
    # A clipped, offset waveform can look unclipped after mean subtraction.
    clipped = np.concatenate((np.ones(512), np.full(512, .5)))
    assert estimate_pitch(clipped, 16000) is None
    assert estimate_pitch(np.zeros(1024), 16000) is None
