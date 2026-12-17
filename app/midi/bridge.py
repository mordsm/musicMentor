"""Local loopback MIDI bridge pushing real or simulated MIDI events to SSE subscribers."""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.midi.normalizer import MidiStreamNormalizer, NormalizedMidiEvent
from app.midi.pygame_adapter import MidiDeviceInfo, PygameMidiInput, list_midi_input_devices
from app.midi.winmm_adapter import WinMMMidiInput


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
        self._hw_connected_since_s: float | None = None
        self._hw_stats: dict[str, Any] = {
            "device_name": None,
            "note_on_count": 0,
            "note_off_count": 0,
            "vel0_note_off_count": 0,
            "channels_seen": set(),
            "min_pitch": None,
            "max_pitch": None,
            "overlap_count": 0,
            "same_timestamp_pairs": 0,
            "rapid_repeat_le_80ms_count": 0,
            "last_note_on_ts_ms": None,
            "last_note_off_by_pitch_s": {},
            "disconnect_events": 0,
            "connect_events": 0,
            "visual_latency_ms": [],
            "audio_context_info": None,
        }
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
        adapter: PygameMidiInput | WinMMMidiInput
        backend_label = "pygame.midi"
        try:
            adapter = PygameMidiInput(
                device_name,
                allowed_channels=allowed_channels,
                midi_backend=self._midi_backend,
                clock=self._clock,
            )
            adapter.start()
        except RuntimeError as pygame_exc:
            # Seamless Windows WinMM fallback when pygame.midi is missing OR PortMidi fails on Windows
            if self._midi_backend is None and (
                "pygame.midi is not installed" in str(pygame_exc) or "WinMM" not in str(pygame_exc)
            ):
                try:
                    adapter = WinMMMidiInput(
                        device_name,
                        allowed_channels=allowed_channels,
                        clock=self._clock,
                    )
                    adapter.start()
                    backend_label = "winmm_native"
                except Exception:
                    raise pygame_exc
            else:
                raise
        assert adapter.resolved_device is not None
        with self._lock:
            self._adapter = adapter
            self._stop_event.clear()
            self._hw_connected_since_s = float(self._clock())
            self._hw_stats["device_name"] = adapter.resolved_device.name
            self._hw_stats["connect_events"] += 1
            self._status = MidiConnectionStatus(
                mode="real_hardware",
                device_name=adapter.resolved_device.name,
                device_id=adapter.resolved_device.device_id,
                backend=backend_label,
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
                payload = ev.to_dict()
                payload["server_wall_ms"] = round(time.time() * 1000.0, 2)
                self._record_hw_event(ev)
                self._publish({"type": "midi_event", "event": payload})
            time.sleep(0.002)

    def _record_hw_event(self, ev: NormalizedMidiEvent) -> None:
        if ev.simulated:
            return
        with self._lock:
            s = self._hw_stats
            s["channels_seen"].add(ev.channel)
            if s["min_pitch"] is None or ev.pitch < s["min_pitch"]:
                s["min_pitch"] = ev.pitch
            if s["max_pitch"] is None or ev.pitch > s["max_pitch"]:
                s["max_pitch"] = ev.pitch
            if ev.kind == "note_on":
                s["note_on_count"] += 1
                if ev.overlapped:
                    s["overlap_count"] += 1
                if s["last_note_on_ts_ms"] is not None and ev.device_ts_ms == s["last_note_on_ts_ms"]:
                    s["same_timestamp_pairs"] += 1
                s["last_note_on_ts_ms"] = ev.device_ts_ms
                prev_off = s["last_note_off_by_pitch_s"].get(ev.pitch)
                if prev_off is not None and 0.0 <= (ev.host_monotonic_s - prev_off) <= 0.080:
                    s["rapid_repeat_le_80ms_count"] += 1
            else:
                s["note_off_count"] += 1
                if (ev.raw_status & 0xF0) == 0x90 and ev.velocity == 0:
                    s["vel0_note_off_count"] += 1
                s["last_note_off_by_pitch_s"][ev.pitch] = ev.host_monotonic_s

    def record_visual_latency(self, latency_ms: float, *, audio_context_info: dict[str, object] | None = None) -> None:
        with self._lock:
            if 0.0 <= latency_ms <= 5000.0:
                self._hw_stats["visual_latency_ms"].append(round(float(latency_ms), 2))
            if audio_context_info is not None:
                self._hw_stats["audio_context_info"] = audio_context_info

    def get_gate_0b_stats(self) -> dict[str, object]:
        with self._lock:
            s = self._hw_stats
            norm = self._adapter.normalizer if self._adapter is not None else None
            uptime_s = (
                round(float(self._clock()) - self._hw_connected_since_s, 1)
                if self._hw_connected_since_s is not None and self._status.mode == "real_hardware"
                else 0.0
            )
            samples = sorted(s["visual_latency_ms"])
            n = len(samples)
            vis_summary = {
                "samples": n,
                "median_ms": samples[n // 2] if n else None,
                "p95_ms": samples[min(n - 1, int(n * 0.95))] if n >= 100 else None,
                "max_ms": samples[-1] if n else None,
                "target_p95_ms": 100.0,
                "gate_100_samples_met": n >= 100,
            }
            return {
                "device_name": s["device_name"],
                "mode": self._status.mode,
                "connected_duration_s": uptime_s,
                "stability_5min_met": uptime_s >= 300.0,
                "connect_events": s["connect_events"],
                "disconnect_events": s["disconnect_events"],
                "note_on_count": s["note_on_count"],
                "note_off_count": s["note_off_count"],
                "vel0_note_off_count": s["vel0_note_off_count"],
                "channels_seen": sorted(s["channels_seen"]),
                "pitch_range": [s["min_pitch"], s["max_pitch"]] if s["min_pitch"] is not None else None,
                "overlap_count": s["overlap_count"],
                "same_timestamp_pairs": s["same_timestamp_pairs"],
                "rapid_repeat_le_80ms_count": s["rapid_repeat_le_80ms_count"],
                "filtered_realtime_count": norm.filtered_realtime_count if norm else 0,
                "filtered_control_count": norm.filtered_control_count if norm else 0,
                "sustain_pedal_down": norm.sustain_pedal_down if norm else False,
                "capture_to_visual_ms": vis_summary,
                "audio_context_info": s["audio_context_info"],
            }

    def _handle_disconnect(self, reason: str, *, simulated: bool) -> None:
        with self._lock:
            released: list[NormalizedMidiEvent] = []
            if self._adapter is not None:
                released = self._adapter.stop()
                self._adapter = None
                if not simulated:
                    self._hw_stats["disconnect_events"] += 1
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
                self._hw_stats["disconnect_events"] += 1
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
