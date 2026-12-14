"""Stable finalized note events from consecutive pitch observations."""
from dataclasses import dataclass
from app.melody.models import NoteEvent


@dataclass
class StableNoteTracker:
    sample_rate: int
    hop_samples: int
    session_id: str
    stable_frames: int = 3
    release_frames: int = 1

    def __post_init__(self):
        if self.sample_rate <= 0 or self.hop_samples <= 0 or self.stable_frames < 1 or self.release_frames < 1:
            raise ValueError("invalid tracker settings")
        self._candidate = None
        self._count = 0
        self._active = None
        self._start = 0.0
        self._confidence = []
        self._candidate_start = 0.0
        self._last_time = -1.0

    def update(self, observation, timestamp):
        if timestamp < self._last_time:
            raise ValueError("timestamps must be monotonic")
        self._last_time = timestamp
        pitch = observation[0] if observation is not None else None
        if pitch != self._candidate:
            self._candidate = pitch
            self._candidate_start = timestamp
            self._count = 1
        else:
            self._count += 1
        events = []
        if pitch == self._active and pitch is not None:
            self._confidence.append(float(observation[1]))
        required = self.release_frames if pitch is None else self.stable_frames
        if self._count >= required and pitch != self._active:
            if self._active is not None:
                duration = max(0.0, self._candidate_start - self._start)
                events.append(NoteEvent(self._active, self._start, duration,
                                        sum(self._confidence) / len(self._confidence),
                                        "microphone", self.session_id))
            self._active = pitch
            self._start = self._candidate_start
            self._confidence = [float(observation[1])] if observation is not None else []
        return tuple(events)

    def finish(self, timestamp):
        if timestamp < self._last_time:
            raise ValueError("timestamps must be monotonic")
        if self._active is None:
            return ()
        note = NoteEvent(self._active, self._start, max(0.0, timestamp - self._start),
                         sum(self._confidence) / len(self._confidence), "microphone", self.session_id)
        self._active = None
        return (note,)
