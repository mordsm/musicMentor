"""Local loopback MIDI bridge pushing real or simulated MIDI events to SSE subscribers."""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.midi.normalizer import MidiStreamNormalizer, NormalizedMidiEvent
from app.midi.pygame_adapter import MidiDeviceInfo, PygameMidiInput, list_midi_input_devices


@dataclass(frozen=True)
class MidiConnectionStatus:
    mode: str  # "disconnected" | "real_hardware" | "simulated"
    device_name: str | None
    device_id: int | None
    backend: str
    allowed_channels: list[int] | None
    hardware_verified_0b: bool = False
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "device_name": self.device_name,
            "device_id": self.device_id,
            "backend": self.backend,
            "allowed_channels": self.allowed_channels,
            "hardware_verified_0b": self.hardware_verified_0b,
            "error": self.error,
        }


class MidiBridgeService:
    """Thread-safe local MIDI session manager with SSE fan-out."""

    def __init__(self, *, midi_backend: Any | None = None, clock=time.perf_counter) -> None:
        self._lock = threading.RLock()
        self._midi_backend = midi_backend
        self._clock = clock
        self._subscribers: set[queue.Queue[dict[str, object]]] = set()

        self._adapter: PygameMidiInput | None = None
        self._poll_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self._sim_normalizer = MidiStreamNormalizer(source="simulated_midi", simulated=True)
        self._sim_origin_s = float(clock())
        self._status = MidiConnectionStatus(
            mode="disconnected",
            device_name=None,
            device_id=None,
            backend="none",
            allowed_channels=None,
            hardware_verified_0b=False,
        )

    def get_status(self) -> MidiConnectionStatus:
        with self._lock:
            return self._status

    def list_devices(self) -> dict[str, object]:
        with self._lock:
            is_active = self._adapter is not None and self._adapter.is_running
        # Never call PortMidi quit()/init() while an active Input handle is open!
        devices, backend_name = list_midi_input_devices(refresh=not is_active, midi_backend=self._midi_backend)
        with self._lock:
            return {
                "backend": backend_name,
                "devices": [d.to_dict() for d in devices],
                "hardware_device_count": len(devices),
                "status": self._status.to_dict(),
                "hardware_gate_0b": "OPEN",
            }

    def subscribe(self) -> queue.Queue[dict[str, object]]:
        q: queue.Queue[dict[str, object]] = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.add(q)
            q.put_nowait({"type": "midi_status", "status": self._status.to_dict()})
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, object]]) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def _publish(self, message: dict[str, object]) -> None:
        with self._lock:
            dead: list[queue.Queue[dict[str, object]]] = []
            for q in self._subscribers:
                try:
                    q.put_nowait(message)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(message)
                    except queue.Empty:
                        dead.append(q)
            for q in dead:
                self._subscribers.discard(q)

    def connect_hardware(
        self,
        device_name: str,
        *,
        allowed_channels: set[int] | None = None,
    ) -> MidiConnectionStatus:
        self.disconnect()
        adapter = PygameMidiInput(
            device_name,
            allowed_channels=allowed_channels,
            midi_backend=self._midi_backend,
            clock=self._clock,
        )
        adapter.start()
        assert adapter.resolved_device is not None
        with self._lock:
            self._adapter = adapter
            self._stop_event.clear()
            self._status = MidiConnectionStatus(
                mode="real_hardware",
                device_name=adapter.resolved_device.name,
                device_id=adapter.resolved_device.device_id,
                backend="pygame.midi",
                allowed_channels=sorted(allowed_channels) if allowed_channels is not None else None,
                hardware_verified_0b=False,
            )
            self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
            self._poll_thread.start()
        self._publish({"type": "midi_status", "status": self._status.to_dict()})
        return self._status

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                adapter = self._adapter
            if adapter is None or not adapter.is_running:
                break
            try:
                events = adapter.poll_raw_events()
            except ConnectionError as exc:
                self._handle_disconnect(str(exc), simulated=False)
                break
            for ev in events:
                self._publish({"type": "midi_event", "event": ev.to_dict()})
            time.sleep(0.002)

    def _handle_disconnect(self, reason: str, *, simulated: bool) -> None:
        with self._lock:
            released: list[NormalizedMidiEvent] = []
            if self._adapter is not None:
                released = self._adapter.stop()
                self._adapter = None
            elif simulated:
                released = self._sim_normalizer.release_all_active_notes(float(self._clock()) - self._sim_origin_s)
            self._status = MidiConnectionStatus(
                mode="disconnected",
                device_name=None,
                device_id=None,
                backend="simulated" if simulated else "pygame.midi",
                allowed_channels=None,
                hardware_verified_0b=False,
                error=reason,
            )
        for ev in released:
            self._publish({"type": "midi_event", "event": ev.to_dict()})
        self._publish(
            {
                "type": "midi_disconnected",
                "reason": reason,
                "simulated": simulated,
                "released_notes": [ev.pitch for ev in released],
                "status": self._status.to_dict(),
            }
        )

    def disconnect(self) -> MidiConnectionStatus:
        self._stop_event.set()
        with self._lock:
            released: list[NormalizedMidiEvent] = []
            if self._adapter is not None:
                released = self._adapter.stop()
                self._adapter = None
            thread = self._poll_thread
            self._poll_thread = None
            self._status = MidiConnectionStatus(
                mode="disconnected",
                device_name=None,
                device_id=None,
                backend="none",
                allowed_channels=None,
                hardware_verified_0b=False,
            )
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        for ev in released:
            self._publish({"type": "midi_event", "event": ev.to_dict()})
        self._publish({"type": "midi_status", "status": self._status.to_dict()})
        return self._status

    def inject_simulated_packet(
        self,
        data: list[int],
        *,
        device_ts_ms: int | None = None,
        host_monotonic_s: float | None = None,
        source_event_id: str | None = None,
    ) -> NormalizedMidiEvent | None:
        """Inject a deterministic simulated MIDI packet (explicitly marked simulated=True)."""
        now_s = float(host_monotonic_s) if host_monotonic_s is not None else (float(self._clock()) - self._sim_origin_s)
        ts_ms = int(device_ts_ms) if device_ts_ms is not None else int(now_s * 1000)
        with self._lock:
            if self._status.mode != "simulated":
                self._status = MidiConnectionStatus(
                    mode="simulated",
                    device_name="Simulated MIDI Keyboard (NOT Hardware)",
                    device_id=None,
                    backend="simulated",
                    allowed_channels=None,
                    hardware_verified_0b=False,
                )
                self._publish({"type": "midi_status", "status": self._status.to_dict()})
            ev = self._sim_normalizer.process_packet(
                data,
                ts_ms,
                now_s,
                source_event_id=source_event_id,
            )
        if ev is not None:
            self._publish({"type": "midi_event", "event": ev.to_dict()})
        return ev

    def simulate_disconnect(self, reason: str = "Simulated USB MIDI disconnect") -> None:
        """Simulate a mid-attempt disconnect, releasing active notes and invalidating attempt."""
        self._handle_disconnect(reason, simulated=True)
