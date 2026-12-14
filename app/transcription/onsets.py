"""Detect candidate note attacks for optional repeated-note segmentation."""


def detect_onset_frames(samples, sample_rate, hop_length):
    import librosa
    return tuple(int(frame) for frame in librosa.onset.onset_detect(
        y=samples, sr=sample_rate, hop_length=hop_length, units="frames", backtrack=False
    ))


def consolidate_onsets(frames, sample_rate, hop_length, *, merge_seconds=.12):
    """Use the later peak in a short attack cluster to avoid duplicate splits."""
    if sample_rate <= 0 or hop_length <= 0 or merge_seconds < 0:
        raise ValueError("invalid onset timing parameters")
    threshold = merge_seconds * sample_rate / hop_length
    ordered = sorted(set(int(frame) for frame in frames if frame >= 0))
    if not ordered:
        return ()
    result = [ordered[0]]
    for frame in ordered[1:]:
        if frame - result[-1] <= threshold:
            result[-1] = frame
        else:
            result.append(frame)
    return tuple(result)
