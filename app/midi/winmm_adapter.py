"""Zero-dependency native Windows WinMM real-time MIDI input adapter (ctypes fallback).

Used automatically on Windows when pygame.midi is unavailable (for example on a
portable PC with Python 3.13/3.14 or without internet access to install pygame).
Feeds the exact same MidiStreamNormalizer and PerformanceInput contract.
"""

from __future__ import annotations

import ctypes
import queue
import sys
import time
from typing import Iterator

from app.melody.models import NoteEvent
from app.midi.normalizer import MidiStreamNormalizer, NormalizedMidiEvent
from app.midi.pygame_adapter import MidiDeviceInfo, _list_winmm_input_devices, find_input_device_by_name
from app.performance_input import InputCapabilities, PerformanceInput

CALLBACK_FUNCTION = 0x00030000
MIM_OPEN = 0x3C1
MIM_CLOSE = 0x3C2
MIM_DATA = 0x3C3
MIM_ERROR = 0x3C5

if sys.platform == "win32":
    _MIDIINPROC = ctypes.WINFUNCTYPE(
        None,
        ctypes.c_void_p,  # hMidiIn
        ctypes.c_uint,    # wMsg
        ctypes.c_size_t,  # dwInstance
        ctypes.c_size_t,  # dwParam1
        ctypes.c_size_t,  # dwParam2
    )
else:
    _MIDIINPROC = None


class WinMMMidiInput(PerformanceInput):
    """Real-time Windows WinMM MIDI input (no third-party packages required)."""

    capabilities = InputCapabilities(
        polyphonic=True,
        velocity=True,
        latency="low_hardware_unverified_until_0b",
        reliability="hardware_usb_midi_winmm",
    )

    def __init__(
        self,
        device_name: str,
        *,
        session_id: str = "winmm-midi-session",
        allowed_channels: set[int] | None = None,
        clock=time.perf_counter,
    ) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WinMMMidiInput is only supported on Windows")
        if not device_name or not device_name.strip():
            raise ValueError("device_name must be a non-empty string")
        self.device_name = device_name.strip()
        self.session_id = session_id
        self._clock = clock
        self.normalizer = MidiStreamNormalizer(
            allowed_channels=allowed_channels,
            source="winmm_midi",
            simulated=False,
        )
        self._handle = ctypes.c_void_p(0)
        self._cb_ref = None
        self._queue: queue.Queue[tuple[int, int, int, int, float]] = queue.Queue(maxsize=2048)
        self._resolved_device: MidiDeviceInfo | None = None
        self._running = False
        self._disconnected = False
        self._session_start_s: float = 0.0
        self._last_presence_check_s: float = 0.0

    @property
    def is_running(self) -> bool:
        return self._running and not self._disconnected

    @property
    def resolved_device(self) -> MidiDeviceInfo | None:
        return self._resolved_device

    def _winmm(self):
        winmm = ctypes.windll.winmm
        winmm.midiInOpen.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_uint,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_uint32,
        ]
        winmm.midiInOpen.restype = ctypes.c_uint
        winmm.midiInStart.argtypes = [ctypes.c_void_p]
        winmm.midiInStart.restype = ctypes.c_uint
        winmm.midiInStop.argtypes = [ctypes.c_void_p]
        winmm.midiInStop.restype = ctypes.c_uint
        winmm.midiInReset.argtypes = [ctypes.c_void_p]
        winmm.midiInReset.restype = ctypes.c_uint
        winmm.midiInClose.argtypes = [ctypes.c_void_p]
        winmm.midiInClose.restype = ctypes.c_uint
        return winmm

    def start(self) -> None:
        devices = _list_winmm_input_devices()
        selected = find_input_device_by_name(devices, self.device_name)
        if selected is None:
            available = [d.name for d in devices]
            raise RuntimeError(
                f"MIDI input device {self.device_name!r} not found via WinMM. Available inputs: {available}"
            )

        self._session_start_s = float(self._clock())
        self._last_presence_check_s = self._session_start_s
        self._disconnected = False

        def _on_midi(_hmidi, wmsg, _inst, dw_param1, dw_param2):
            if wmsg == MIM_DATA:
                status = int(dw_param1) & 0xFF
                data1 = (int(dw_param1) >> 8) & 0x7F
                data2 = (int(dw_param1) >> 16) & 0x7F
                ts_ms = int(dw_param2) & 0xFFFFFFFF
                rel_s = float(self._clock()) - self._session_start_s
                try:
                    self._queue.put_nowait((status, data1, data2, ts_ms, rel_s))
                except queue.Full:
                    pass
            elif wmsg == MIM_CLOSE:
                self._disconnected = True

        assert _MIDIINPROC is not None
        self._cb_ref = _MIDIINPROC(_on_midi)
        cb_addr = ctypes.cast(self._cb_ref, ctypes.c_void_p)
        handle = ctypes.c_void_p(0)
        winmm = self._winmm()

        res = winmm.midiInOpen(ctypes.byref(handle), selected.device_id, cb_addr, 0, CALLBACK_FUNCTION)
        if res != 0:
            self._cb_ref = None
            raise RuntimeError(f"WinMM midiInOpen failed for {selected.name!r} (MMRESULT={res})")

        res_start = winmm.midiInStart(handle)
        if res_start != 0:
            winmm.midiInClose(handle)
            self._cb_ref = None
            raise RuntimeError(f"WinMM midiInStart failed for {selected.name!r} (MMRESULT={res_start})")

        self._handle = handle
        self._resolved_device = selected
        self._running = True

    def stop(self) -> list[NormalizedMidiEvent]:
        released = self.normalizer.release_all_active_notes(float(self._clock()) - self._session_start_s)
        self._running = False
        if self._handle and self._handle.value:
            winmm = self._winmm()
            try:
                winmm.midiInStop(self._handle)
                winmm.midiInReset(self._handle)
                winmm.midiInClose(self._handle)
            except Exception:
                pass
            self._handle = ctypes.c_void_p(0)
        self._cb_ref = None
        return released

    def poll_raw_events(self, max_events: int = 64) -> list[NormalizedMidiEvent]:
        if not self._running:
            return []

        now = float(self._clock())
        if self._disconnected:
            self.stop()
            raise ConnectionError(f"MIDI device {self.device_name!r} disconnected (WinMM MIM_CLOSE)")

        # Periodic presence check every 1.0s to detect silent USB unplug on Windows
        if now - self._last_presence_check_s >= 1.0:
            self._last_presence_check_s = now
            present = find_input_device_by_name(_list_winmm_input_devices(), self.device_name)
            if present is None:
                self._disconnected = True
                self.stop()
                raise ConnectionError(f"MIDI device {self.device_name!r} unplugged from Windows")

        out: list[NormalizedMidiEvent] = []
        for _ in range(max_events):
            try:
                status, d1, d2, ts_ms, rel_s = self._queue.get_nowait()
            except queue.Empty:
                break
            ev = self.normalizer.process_packet([status, d1, d2, 0], ts_ms, rel_s)
            if ev is not None:
                out.append(ev)
        return out

    def reconnect(self) -> MidiDeviceInfo:
        self.stop()
        self.start()
        assert self._resolved_device is not None
        return self._resolved_device

    def events(self) -> Iterator[NoteEvent]:
        if not self._running:
            raise RuntimeError("input is not running")
        while self._running:
            for ev in self.poll_raw_events():
                if ev.kind == "note_on":
                    yield NoteEvent(
                        pitch=ev.pitch,
                        start_time=ev.host_monotonic_s,
                        duration=0.25,
                        confidence=1.0,
                        source="winmm_midi",
                        session_id=self.session_id,
                        velocity=ev.velocity,
                        channel=ev.channel,
                    )
            time.sleep(0.002)
