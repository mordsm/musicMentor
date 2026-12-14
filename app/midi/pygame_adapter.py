"""Real Windows pygame.midi input adapter with name-based selection and reconnect."""

from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass
from typing import Any, Iterator

from app.melody.models import NoteEvent
from app.midi.normalizer import MidiStreamNormalizer, NormalizedMidiEvent
from app.performance_input import InputCapabilities, PerformanceInput


@dataclass(frozen=True)
class MidiDeviceInfo:
    """Discovered MIDI device metadata (device selection always uses `name`, never hardcoded `device_id`)."""

    device_id: int
    name: str
    interface: str
    is_input: bool
    is_output: bool
    is_opened: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "device_id": self.device_id,
            "name": self.name,
            "interface": self.interface,
            "is_input": self.is_input,
            "is_output": self.is_output,
            "is_opened": self.is_opened,
        }


def find_input_device_by_name(
    devices: list[MidiDeviceInfo] | tuple[MidiDeviceInfo, ...],
    target_name: str,
) -> MidiDeviceInfo | None:
    """Select an input MIDI device by exact or case-insensitive substring name match."""
    cleaned = target_name.strip()
    if not cleaned:
        return None
    inputs = [d for d in devices if d.is_input]
    for dev in inputs:
        if dev.name == cleaned:
            return dev
    lowered = cleaned.lower()
    for dev in inputs:
        if lowered in dev.name.lower():
            return dev
    return None


def _list_winmm_input_devices() -> list[MidiDeviceInfo]:
    """Read-only Windows WinMM fallback enumeration when pygame is not installed."""
    if sys.platform != "win32":
        return []

    class MIDIINCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_uint16),
            ("wPid", ctypes.c_uint16),
            ("vDriverVersion", ctypes.c_uint32),
            ("szPname", ctypes.c_wchar * 32),
            ("dwSupport", ctypes.c_uint32),
        ]

    try:
        winmm = ctypes.windll.winmm
        count = int(winmm.midiInGetNumDevs())
    except Exception:
        return []

    devices: list[MidiDeviceInfo] = []
    for idx in range(count):
        caps = MIDIINCAPSW()
        if winmm.midiInGetDevCapsW(idx, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            devices.append(
                MidiDeviceInfo(
                    device_id=idx,
                    name=str(caps.szPname),
                    interface="WinMM",
                    is_input=True,
                    is_output=False,
                    is_opened=False,
                )
            )
    return devices


def list_midi_input_devices(*, refresh: bool = True, midi_backend: Any | None = None) -> tuple[list[MidiDeviceInfo], str]:
    """List physical MIDI input devices. Returns (devices, backend_name)."""
    backend = midi_backend
    if backend is None:
        try:
            import pygame.midi as pmidi  # type: ignore[import-not-found]
            backend = pmidi
        except ImportError:
            return _list_winmm_input_devices(), "winmm_readonly"

    if refresh:
        try:
            if backend.get_init():
                backend.quit()
        except Exception:
            pass
    if not backend.get_init():
        backend.init()

    devices: list[MidiDeviceInfo] = []
    for idx in range(int(backend.get_count())):
        interf, name, is_input, is_output, is_opened = backend.get_device_info(idx)
        devices.append(
            MidiDeviceInfo(
                device_id=idx,
                name=name.decode("utf-8", errors="replace") if isinstance(name, bytes) else str(name),
                interface=interf.decode("utf-8", errors="replace") if isinstance(interf, bytes) else str(interf),
                is_input=bool(is_input),
                is_output=bool(is_output),
                is_opened=bool(is_opened),
            )
        )
    return [d for d in devices if d.is_input], "pygame.midi"


class PygameMidiInput(PerformanceInput):
    """Live MIDI input adapter backed by pygame.midi (PortMidi) with name-based reconnect."""

    capabilities = InputCapabilities(
        polyphonic=True,
        velocity=True,
        latency="low_hardware_unverified_until_0b",
        reliability="hardware_usb_midi",
    )

    def __init__(
        self,
        device_name: str,
        *,
        session_id: str = "midi-session",
        allowed_channels: set[int] | None = None,
        midi_backend: Any | None = None,
        clock=time.perf_counter,
    ) -> None:
        if not device_name or not device_name.strip():
            raise ValueError("device_name must be a non-empty string (never hardcode numeric IDs)")
        self.device_name = device_name.strip()
        self.session_id = session_id
        self._backend = midi_backend
        self._clock = clock
        self.normalizer = MidiStreamNormalizer(
            allowed_channels=allowed_channels,
            source="pygame_midi",
            simulated=False,
        )
        self._input_handle: Any | None = None
        self._resolved_device: MidiDeviceInfo | None = None
        self._running = False
        self._session_start_s: float = 0.0
        self._disconnected = False

    @property
    def is_running(self) -> bool:
        return self._running and not self._disconnected

    @property
    def resolved_device(self) -> MidiDeviceInfo | None:
        return self._resolved_device

    def _get_backend(self) -> Any:
        if self._backend is not None:
            return self._backend
        try:
            import pygame.midi as pmidi  # type: ignore[import-not-found]
            self._backend = pmidi
            return pmidi
        except ImportError as exc:
            raise RuntimeError(
                "pygame.midi is not installed in this environment; install optional extra 'midi' (pygame>=2.6)"
            ) from exc

    def start(self) -> None:
        backend = self._get_backend()
        devices, _ = list_midi_input_devices(refresh=True, midi_backend=backend)
        selected = find_input_device_by_name(devices, self.device_name)
        if selected is None:
            available = [d.name for d in devices]
            raise RuntimeError(
                f"MIDI input device {self.device_name!r} not found. Available inputs: {available}"
            )
        self._input_handle = backend.Input(selected.device_id)
        self._resolved_device = selected
        self._session_start_s = float(self._clock())
        self._running = True
        self._disconnected = False

    def stop(self) -> list[NormalizedMidiEvent]:
        released = self.normalizer.release_all_active_notes(float(self._clock()) - self._session_start_s)
        self._running = False
        if self._input_handle is not None:
            try:
                self._input_handle.close()
            except Exception:
                pass
            self._input_handle = None
        return released

    def poll_raw_events(self, max_events: int = 64) -> list[NormalizedMidiEvent]:
        """Non-blocking poll returning normalized MIDI note events; detects disconnect cleanly."""
        if not self._running or self._input_handle is None:
            return []
        try:
            if not self._input_handle.poll():
                return []
            raw_packets = self._input_handle.read(max_events)
        except Exception as exc:
            self._disconnected = True
            self.stop()
            raise ConnectionError(f"MIDI device {self.device_name!r} disconnected: {exc}") from exc

        host_rel_s = float(self._clock()) - self._session_start_s
        out: list[NormalizedMidiEvent] = []
        for packet in raw_packets:
            data, ts_ms = packet
            ev = self.normalizer.process_packet(data, int(ts_ms), host_rel_s)
            if ev is not None:
                out.append(ev)
        return out

    def reconnect(self) -> MidiDeviceInfo:
        """Close dead handle, re-initialize PortMidi device list, and re-bind by device name."""
        self.stop()
        self.start()
        assert self._resolved_device is not None
        return self._resolved_device

    def events(self) -> Iterator[NoteEvent]:
        """Yield PerformanceInput NoteEvent objects from live MIDI Note On events."""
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
                        source="pygame_midi",
                        session_id=self.session_id,
                        velocity=ev.velocity,
                        channel=ev.channel,
                    )
            time.sleep(0.002)
