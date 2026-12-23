"""Unit and deterministic simulation tests for V1.3 MIDI normalizer, adapter, and bridge."""

from __future__ import annotations

import pytest

from app.midi import (
    MidiBridgeService,
    MidiDeviceInfo,
    MidiStreamNormalizer,
    PygameMidiInput,
    find_input_device_by_name,
)


class _FakeMidiInputHandle:
    def __init__(self, packets_batches: list[list[tuple[list[int], int]]], *, fail_after: int | None = None) -> None:
        self._batches = list(packets_batches)
        self._fail_after = fail_after
        self._polls = 0
        self.closed = False

    def poll(self) -> bool:
        self._polls += 1
        if self._fail_after is not None and self._polls >= self._fail_after:
            raise OSError("USB device unplugged")
        return bool(self._batches)

    def read(self, _max_events: int):
        return self._batches.pop(0) if self._batches else []

    def close(self) -> None:
        self.closed = True


class _FakePygameMidiBackend:
    def __init__(self, devices_by_epoch: list[list[tuple[bytes, bytes, int, int, int]]], handles: list[_FakeMidiInputHandle]) -> None:
        self._epochs = devices_by_epoch
        self._epoch = 0
        self._handles = list(handles)
        self._inited = False
        self.opened_ids: list[int] = []

    def get_init(self) -> bool:
        return self._inited

    def init(self) -> None:
        self._inited = True

    def quit(self) -> None:
        self._inited = False
        if self._epoch + 1 < len(self._epochs):
            self._epoch += 1

    def get_count(self) -> int:
        return len(self._epochs[self._epoch])

    def get_device_info(self, idx: int):
        return self._epochs[self._epoch][idx]

    def Input(self, device_id: int):
        self.opened_ids.append(device_id)
        return self._handles.pop(0)


def test_normalizer_filters_realtime_control_and_normalizes_vel0_to_note_off() -> None:
    norm = MidiStreamNormalizer(allowed_channels={0})
    assert norm.process_packet([0xFE, 0, 0, 0], 10, 0.01) is None  # Active Sensing
    assert norm.process_packet([0xF8, 0, 0, 0], 20, 0.02) is None  # Clock
    assert norm.process_packet([0xC0, 12, 0, 0], 30, 0.03) is None  # Program Change
    assert norm.process_packet([0xB0, 64, 127, 0], 40, 0.04) is None  # CC64 sustain down
    assert norm.sustain_pedal_down is True

    on = norm.process_packet([0x90, 60, 100, 0], 100, 0.10)
    assert on is not None and on.kind == "note_on" and on.pitch == 60 and on.velocity == 100

    # Physical Note Off via Note On velocity=0 happens while sustain pedal is still held:
    # per V1.3, sustain pedal MUST NOT extend physical key-press duration.
    off = norm.process_packet([0x90, 60, 0, 0], 350, 0.35)
    assert off is not None and off.kind == "note_off" and off.pitch == 60
    assert off.duration_s == pytest.approx(0.25, abs=1e-5)

    assert norm.process_packet([0xB0, 64, 0, 0], 900, 0.90) is None  # CC64 up
    assert norm.process_packet([0x91, 64, 90, 0], 910, 0.91) is None  # Channel 1 filtered
    assert norm.filtered_realtime_count == 2
    assert norm.filtered_control_count == 3
    assert norm.filtered_channel_count == 1

    # Default normalizer (all channels) MUST ignore GM percussion channel 10 (0-indexed 9)
    # so organ drum/rhythm packets (e.g. MIDI 60 = C4 Bongo) never inject phantom "Do" notes!
    norm_all = MidiStreamNormalizer()
    assert norm_all.process_packet([0x99, 60, 100, 0], 100, 0.10) is None
    assert norm_all.filtered_channel_count == 1
    assert norm_all.process_packet([0x90, 65, 95, 0], 120, 0.12) is not None


def test_normalizer_handles_overlap_rapid_repeat_within_80ms_and_same_timestamp() -> None:
    norm = MidiStreamNormalizer()

    # Overlapping notes: C4 on, then D4 on before C4 released
    ev1 = norm.process_packet([0x90, 60, 90, 0], 100, 0.100)
    ev2 = norm.process_packet([0x90, 62, 85, 0], 130, 0.130)
    assert ev1 is not None and ev1.overlapped is False
    assert ev2 is not None and ev2.overlapped is True
    assert norm.active_note_count == 2

    # Late release of C4 and D4
    off1 = norm.process_packet([0x80, 60, 0, 0], 200, 0.200)
    off2 = norm.process_packet([0x80, 62, 0, 0], 220, 0.220)
    assert off1 is not None and off1.kind == "note_off"
    assert off2 is not None and off2.kind == "note_off"

    # Repeat same note C4 within 40ms (<80ms) after Note Off MUST count
    rep = norm.process_packet([0x90, 60, 95, 0], 240, 0.240)
    assert rep is not None and rep.kind == "note_on" and rep.pitch == 60

    # Two valid events with identical timestamp+channel+pitch WITHOUT duplicate source_event_id MUST both count
    same_ts = norm.process_packet([0x90, 60, 95, 0], 240, 0.240)
    assert same_ts is not None and same_ts.kind == "note_on"

    # Explicit duplicate proof (same source_event_id) IS filtered
    first_id = norm.process_packet([0x90, 64, 90, 0], 300, 0.300, source_event_id="pkt-42")
    dup_id = norm.process_packet([0x90, 64, 90, 0], 300, 0.300, source_event_id="pkt-42")
    assert first_id is not None
    assert dup_id is None
    assert norm.duplicate_event_id_count == 1


def test_pygame_adapter_selects_by_name_and_reconnects_after_id_shift() -> None:
    epoch_0 = [
        (b"MMSystem", b"Microsoft MIDI Mapper", 0, 1, 0),
        (b"MMSystem", b"Yamaha Digital Organ", 1, 0, 0),
    ]
    epoch_1 = [
        (b"MMSystem", b"Microsoft MIDI Mapper", 0, 1, 0),
        (b"MMSystem", b"Other USB Synth", 1, 0, 0),
        (b"MMSystem", b"Yamaha Digital Organ", 1, 0, 0),
    ]
    h0 = _FakeMidiInputHandle(
        [[([0x90, 60, 100, 0], 100)]],  # C4 Note On held when disconnect happens on poll #2
        fail_after=2,
    )
    h1 = _FakeMidiInputHandle([[([0x90, 64, 95, 0], 500)]])
    backend = _FakePygameMidiBackend([epoch_0, epoch_1], [h0, h1])

    ticks = iter([10.0, 10.1, 10.2, 10.3, 10.4, 10.5])
    adapter = PygameMidiInput("Yamaha Digital Organ", midi_backend=backend, clock=lambda: next(ticks, 11.0))
    adapter.start()
    assert adapter.resolved_device is not None
    assert adapter.resolved_device.device_id == 1

    ev_list = adapter.poll_raw_events()
    assert len(ev_list) == 1 and ev_list[0].pitch == 60
    assert adapter.normalizer.active_note_count == 1

    # Next poll simulates physical USB unplug -> ConnectionError + active notes cleared!
    with pytest.raises(ConnectionError, match="disconnected"):
        adapter.poll_raw_events()
    assert adapter.normalizer.active_note_count == 0
    assert h0.closed is True

    # Reconnect resolves by name even though PortMidi numeric ID moved from 1 -> 2
    reconnected = adapter.reconnect()
    assert reconnected.device_id == 2
    assert reconnected.name == "Yamaha Digital Organ"
    assert backend.opened_ids == [1, 2]
    ev_after = adapter.poll_raw_events()
    assert len(ev_after) == 1 and ev_after[0].pitch == 64
    adapter.stop()


def test_find_input_device_by_name_matches_exact_then_substring() -> None:
    devices = [
        MidiDeviceInfo(0, "USB MIDI Out", "MMSystem", False, True),
        MidiDeviceInfo(1, "Casio Organ USB", "MMSystem", True, False),
    ]
    assert find_input_device_by_name(devices, "Casio Organ USB") == devices[1]
    assert find_input_device_by_name(devices, "casio") == devices[1]
    assert find_input_device_by_name(devices, "USB MIDI Out") is None


def test_midi_bridge_simulated_events_and_disconnect_release_notes() -> None:
    bridge = MidiBridgeService()
    sub = bridge.subscribe()
    initial = sub.get_nowait()
    assert initial["type"] == "midi_status"

    ev = bridge.inject_simulated_packet([0x90, 60, 100, 0], host_monotonic_s=1.0)
    assert ev is not None and ev.simulated is True

    bridge.simulate_disconnect("Simulated unplug")
    msgs = []
    while not sub.empty():
        msgs.append(sub.get_nowait())
    disconnect_msgs = [m for m in msgs if m["type"] == "midi_disconnected"]
    assert len(disconnect_msgs) == 1
    assert disconnect_msgs[0]["released_notes"] == [60]
    assert disconnect_msgs[0]["simulated"] is True
    bridge.unsubscribe(sub)


def test_midi_bridge_falls_back_to_winmm_when_pygame_unavailable(monkeypatch) -> None:
    import time
    import app.midi.bridge as bridge_mod

    class FakeWinMMInput:
        def __init__(self, device_name: str, *, allowed_channels=None, clock=None) -> None:
            self.device_name = device_name
            self.allowed_channels = allowed_channels
            self.normalizer = MidiStreamNormalizer(
                allowed_channels=allowed_channels,
                source="winmm_midi",
                simulated=False,
            )
            self.resolved_device = MidiDeviceInfo(0, device_name, "WinMM", True, False)
            self._running = False
            self._emitted = False

        @property
        def is_running(self) -> bool:
            return self._running

        def start(self) -> None:
            self._running = True

        def poll_raw_events(self, max_events: int = 64):
            if not self._emitted:
                self._emitted = True
                ev = self.normalizer.process_packet([0x90, 60, 100, 0], 10, 0.05)
                return [ev] if ev is not None else []
            return []

        def stop(self):
            self._running = False
            return []

    class MissingPygameInput:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self) -> None:
            raise RuntimeError("pygame.midi is not installed")

    monkeypatch.setattr(bridge_mod, "PygameMidiInput", MissingPygameInput)
    monkeypatch.setattr(bridge_mod, "WinMMMidiInput", FakeWinMMInput)

    bridge = MidiBridgeService()
    sub = bridge.subscribe()
    _ = sub.get_nowait()  # initial status

    status = bridge.connect_hardware("USB2.0-MIDI")
    assert status.mode == "real_hardware"
    assert status.backend == "winmm_native"
    assert status.device_name == "USB2.0-MIDI"

    # Wait briefly for poll loop to deliver the note_on event
    received = []
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        try:
            msg = sub.get(timeout=0.05)
            received.append(msg)
            if msg.get("type") == "midi_event":
                break
        except Exception:
            pass

    note_events = [m for m in received if m.get("type") == "midi_event"]
    assert len(note_events) == 1
    assert note_events[0]["event"]["pitch"] == 60
    assert note_events[0]["event"]["source"] == "winmm_midi"
    assert note_events[0]["event"]["simulated"] is False

    bridge.disconnect()
    bridge.unsubscribe(sub)
