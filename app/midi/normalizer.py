"""Deterministic MIDI packet normalizer conforming to Music Mentor V1.3 rules.

Key V1.3 guarantees:
- Note On with velocity == 0 is normalized to Note Off.
- System Real-Time (Clock 0xF8, Active Sensing 0xFE, Start/Stop/Continue/Reset)
  and Control/Program Change (including CC64 sustain) are filtered without
  producing notes or extending physical key-press duration.
- Overlapping notes are preserved in exact Note On arrival order; late Note Off
  is never treated as a pitch error.
- No inter-onset debounce drops valid Note On events; repeats after Note Off
  within 80ms and identical-timestamp valid events are preserved.
- Duplicate suppression occurs ONLY when explicit proof of duplicate transmission
  (same source_event_id from same source) is provided.
- release_all_active_notes() clears all held notes on stop/disconnect (zero stuck notes).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

SYSTEM_REALTIME_STATUSES = frozenset({0xF8, 0xFA, 0xFB, 0xFC, 0xFE, 0xFF})


@dataclass(frozen=True)
class NormalizedMidiEvent:
    """Normalized MIDI note event with monotonic host timestamp and overlap metadata."""

    kind: str  # "note_on" | "note_off"
    pitch: int
    velocity: int
    channel: int
    device_ts_ms: int
    host_monotonic_s: float
    raw_status: int
    overlapped: bool = False
    duration_s: float | None = None
    source: str = "midi"
    simulated: bool = False
    source_event_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "pitch": self.pitch,
            "velocity": self.velocity,
            "channel": self.channel,
            "device_ts_ms": self.device_ts_ms,
            "host_monotonic_s": self.host_monotonic_s,
            "raw_status": self.raw_status,
            "overlapped": self.overlapped,
            "duration_s": self.duration_s,
            "source": self.source,
            "simulated": self.simulated,
            "source_event_id": self.source_event_id,
        }


class MidiStreamNormalizer:
    """Stateful packet normalizer for one MIDI input session."""

    def __init__(
        self,
        *,
        allowed_channels: set[int] | None = None,
        ignore_percussion_channel: bool = True,
        source: str = "pygame_midi",
        simulated: bool = False,
    ) -> None:
        if allowed_channels is not None:
            for ch in allowed_channels:
                if not isinstance(ch, int) or isinstance(ch, bool) or not 0 <= ch <= 15:
                    raise ValueError(f"MIDI channel must be 0..15, got {ch!r}")
        self.allowed_channels = set(allowed_channels) if allowed_channels is not None else None
        self.ignore_percussion_channel = bool(ignore_percussion_channel)
        self.source = source
        self.simulated = simulated

        # Active physical key presses: (channel, pitch) -> list of onset host_monotonic_s (FIFO)
        self._active_notes: dict[tuple[int, int], list[float]] = {}
        self.filtered_realtime_count: int = 0
        self.filtered_control_count: int = 0
        self.filtered_channel_count: int = 0
        self.duplicate_event_id_count: int = 0
        self.sustain_pedal_down: bool = False
        self._seen_event_ids: set[str] = set()

    @property
    def active_note_count(self) -> int:
        return sum(len(onsets) for onsets in self._active_notes.values())

    def active_pitches(self) -> tuple[int, ...]:
        return tuple(pitch for (_, pitch), onsets in self._active_notes.items() if onsets)

    def process_packet(
        self,
        data: Sequence[int],
        device_ts_ms: int,
        host_monotonic_s: float,
        *,
        source_event_id: str | None = None,
    ) -> NormalizedMidiEvent | None:
        """Process one raw MIDI packet [status, data1, data2, ...]."""
        if len(data) < 3:
            raise ValueError("MIDI packet data must contain at least 3 bytes")

        # Duplicate filtering ONLY with explicit proof of duplicate transmission
        if source_event_id is not None:
            if source_event_id in self._seen_event_ids:
                self.duplicate_event_id_count += 1
                return None
            self._seen_event_ids.add(source_event_id)

        status = int(data[0]) & 0xFF
        data1 = int(data[1]) & 0x7F
        data2 = int(data[2]) & 0x7F

        # Filter System Real-Time & System Common messages (0xF0..0xFF)
        if status in SYSTEM_REALTIME_STATUSES or status >= 0xF0:
            self.filtered_realtime_count += 1
            return None

        msg_type = status & 0xF0
        channel = status & 0x0F

        if self.allowed_channels is not None:
            if channel not in self.allowed_channels:
                self.filtered_channel_count += 1
                return None
        elif self.ignore_percussion_channel and channel == 9:
            # General MIDI Channel 10 (0-indexed 9) is percussion/drums (e.g. note 36/48/60 = C2/C3/C4);
            # filter by default so organ rhythm/percussion never injects phantom "Do" notes!
            self.filtered_channel_count += 1
            return None

        # Note On (0x90): velocity == 0 MUST normalize to Note Off
        if msg_type == 0x90:
            if data2 == 0:
                return self._handle_note_off(
                    pitch=data1,
                    velocity=0,
                    channel=channel,
                    device_ts_ms=device_ts_ms,
                    host_monotonic_s=host_monotonic_s,
                    raw_status=status,
                    source_event_id=source_event_id,
                )
            overlapped = self.active_note_count > 0
            self._active_notes.setdefault((channel, data1), []).append(host_monotonic_s)
            return NormalizedMidiEvent(
                kind="note_on",
                pitch=data1,
                velocity=data2,
                channel=channel,
                device_ts_ms=int(device_ts_ms),
                host_monotonic_s=float(host_monotonic_s),
                raw_status=status,
                overlapped=overlapped,
                duration_s=None,
                source=self.source,
                simulated=self.simulated,
                source_event_id=source_event_id,
            )

        # Note Off (0x80)
        if msg_type == 0x80:
            return self._handle_note_off(
                pitch=data1,
                velocity=data2,
                channel=channel,
                device_ts_ms=device_ts_ms,
                host_monotonic_s=host_monotonic_s,
                raw_status=status,
                source_event_id=source_event_id,
            )

        # Control Change (0xB0): track CC64 sustain state diagnostically ONLY;
        # per V1.3, sustain pedal NEVER extends physical key-press duration or creates notes.
        if msg_type == 0xB0 and data1 == 64:
            self.sustain_pedal_down = data2 >= 64

        # Filter CC, Program Change (0xC0), Aftertouch, Pitch Bend
        self.filtered_control_count += 1
        return None

    def _handle_note_off(
        self,
        *,
        pitch: int,
        velocity: int,
        channel: int,
        device_ts_ms: int,
        host_monotonic_s: float,
        raw_status: int,
        source_event_id: str | None,
    ) -> NormalizedMidiEvent:
        key = (channel, pitch)
        onsets = self._active_notes.get(key)
        duration_s: float | None = None
        if onsets:
            started_at = onsets.pop(0)
            duration_s = round(max(0.0, float(host_monotonic_s) - started_at), 6)
            if not onsets:
                self._active_notes.pop(key, None)

        return NormalizedMidiEvent(
            kind="note_off",
            pitch=pitch,
            velocity=velocity,
            channel=channel,
            device_ts_ms=int(device_ts_ms),
            host_monotonic_s=float(host_monotonic_s),
            raw_status=raw_status,
            overlapped=self.active_note_count > 0,
            duration_s=duration_s,
            source=self.source,
            simulated=self.simulated,
            source_event_id=source_event_id,
        )

    def release_all_active_notes(self, host_monotonic_s: float) -> list[NormalizedMidiEvent]:
        """Force-release all active physical notes on stop or disconnect (no stuck notes)."""
        released: list[NormalizedMidiEvent] = []
        for (channel, pitch), onsets in list(self._active_notes.items()):
            for started_at in onsets:
                released.append(
                    NormalizedMidiEvent(
                        kind="note_off",
                        pitch=pitch,
                        velocity=0,
                        channel=channel,
                        device_ts_ms=-1,
                        host_monotonic_s=float(host_monotonic_s),
                        raw_status=0x80 | channel,
                        overlapped=False,
                        duration_s=round(max(0.0, float(host_monotonic_s) - started_at), 6),
                        source=self.source,
                        simulated=self.simulated,
                    )
                )
        self._active_notes.clear()
        return released
