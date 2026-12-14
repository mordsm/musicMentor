"""Phase 0B real-hardware MIDI organ verification tool (Windows + pygame.midi).

Run this ONLY when a physical USB MIDI organ/keyboard is connected to Windows.
Checks:
- Device discovery & selection by name (never hardcoded numeric ID)
- Note On / Note Off / Note On velocity=0
- Active Sensing (0xFE) / Clock (0xF8) / Program Change (0xC0) / CC64 Sustain filtering
- Channel inspection & overlapping/same-timestamp events
- Disconnect & reconnect by name
- Stability soak (default 300s / 5 minutes)
- Capture latency stats (p50 / p95 / max; requires >=100 events for gate claim)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.midi.pygame_adapter import PygameMidiInput, list_midi_input_devices


def main() -> None:
    parser = argparse.ArgumentParser(description="Music Mentor V1.3 — Phase 0B Real Hardware MIDI Check")
    parser.add_argument("--list", action="store_true", help="List detected MIDI input devices and exit.")
    parser.add_argument("--device", type=str, default=None, help="MIDI input device name (exact or substring).")
    parser.add_argument("--channel", type=int, default=None, help="Optional MIDI channel 0..15 filter.")
    parser.add_argument("--duration", type=float, default=300.0, help="Soak test duration in seconds (default 300s = 5 min).")
    args = parser.parse_args()

    devices, backend = list_midi_input_devices(refresh=True)
    if args.list or not args.device:
        print(
            json.dumps(
                {
                    "backend": backend,
                    "input_device_count": len(devices),
                    "devices": [d.to_dict() for d in devices],
                    "hardware_gate_0b": "READY_TO_RUN" if devices else "OPEN_NO_PHYSICAL_MIDI_INPUT",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return

    channels = {args.channel} if args.channel is not None else None
    adapter = PygameMidiInput(args.device, allowed_channels=channels)
    adapter.start()
    print(f"Connected to {adapter.resolved_device} — listening for {args.duration:.0f}s (Ctrl+C to finish early)...")

    note_on_count = 0
    note_off_count = 0
    vel0_note_off_count = 0
    poll_intervals_ms: list[float] = []
    channels_seen: set[int] = set()
    pitches_seen: list[int] = []
    same_ts_pairs = 0
    last_ts_ms: int | None = None
    disconnect_events = 0

    start_s = time.perf_counter()
    last_poll = start_s
    try:
        while time.perf_counter() - start_s < args.duration:
            now = time.perf_counter()
            poll_intervals_ms.append((now - last_poll) * 1000.0)
            last_poll = now
            try:
                events = adapter.poll_raw_events()
            except ConnectionError as exc:
                disconnect_events += 1
                print(f"[DISCONNECT DETECTED] {exc} — attempting reconnect by name...")
                time.sleep(1.0)
                try:
                    reconnected = adapter.reconnect()
                    print(f"[RECONNECTED] {reconnected}")
                except RuntimeError:
                    pass
                continue

            for ev in events:
                channels_seen.add(ev.channel)
                if ev.kind == "note_on":
                    note_on_count += 1
                    pitches_seen.append(ev.pitch)
                    if last_ts_ms is not None and ev.device_ts_ms == last_ts_ms:
                        same_ts_pairs += 1
                    last_ts_ms = ev.device_ts_ms
                else:
                    note_off_count += 1
                    if ev.raw_status & 0xF0 == 0x90 and ev.velocity == 0:
                        vel0_note_off_count += 1
            time.sleep(0.002)
    except KeyboardInterrupt:
        pass
    finally:
        released = adapter.stop()

    elapsed_s = round(time.perf_counter() - start_s, 2)
    poll_intervals_ms.sort()
    n_samples = len(poll_intervals_ms)
    summary = {
        "device_name": args.device,
        "elapsed_s": elapsed_s,
        "note_on_count": note_on_count,
        "note_off_count": note_off_count,
        "vel0_note_off_count": vel0_note_off_count,
        "channels_seen": sorted(channels_seen),
        "pitch_range": [min(pitches_seen), max(pitches_seen)] if pitches_seen else None,
        "same_timestamp_note_ons": same_ts_pairs,
        "filtered_realtime_count": adapter.normalizer.filtered_realtime_count,
        "filtered_control_count": adapter.normalizer.filtered_control_count,
        "disconnect_events": disconnect_events,
        "released_on_stop": len(released),
        "poll_loop_ms": {
            "samples": n_samples,
            "median": round(poll_intervals_ms[n_samples // 2], 3) if n_samples else None,
            "p95": round(poll_intervals_ms[int(n_samples * 0.95)], 3) if n_samples >= 100 else None,
            "max": round(poll_intervals_ms[-1], 3) if n_samples else None,
        },
        "gate_note": "Full Gate 0B also requires verifying Local Control (no double sound) and acoustic audio latency (>=100 events).",
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
