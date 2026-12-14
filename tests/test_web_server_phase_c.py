"""Integration tests for Phase C loopback MIDI bridge (SSE), evaluation, and test blocks."""

from __future__ import annotations

from http.client import HTTPConnection
import json
import threading

from app.midi import MidiBridgeService
from app.web.server import create_mentor_web_server


def _request(port: int, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        headers = {}
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=headers)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8")
        return resp.status, json.loads(data) if data else {}
    finally:
        conn.close()


def test_phase_c_midi_simulate_sse_and_evaluation_endpoints() -> None:
    bridge = MidiBridgeService()
    server = create_mentor_web_server(host="127.0.0.1", port=0, midi_bridge=bridge)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # 1. Device discovery endpoint
        status, devices_payload = _request(port, "GET", "/api/midi/devices")
        assert status == 200
        assert devices_payload["hardware_gate_0b"] == "OPEN"
        assert "devices" in devices_payload

        # 2. SSE stream receives real-time simulated MIDI and disconnect frames
        sse_frames: list[dict] = []

        def _read_sse() -> None:
            conn = HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("GET", "/api/midi/stream")
                resp = conn.getresponse()
                while len(sse_frames) < 3:
                    line = resp.fp.readline().decode("utf-8")
                    if line.startswith("data: "):
                        sse_frames.append(json.loads(line[6:]))
            finally:
                conn.close()

        sse_thread = threading.Thread(target=_read_sse, daemon=True)
        sse_thread.start()

        # Wait briefly for initial status frame, then inject Active Sensing (ignored) + Note On + Disconnect
        threading.Event().wait(0.15)
        st_as, res_as = _request(port, "POST", "/api/midi/simulate", {"action": "packet", "data": [0xFE, 0, 0, 0]})
        assert st_as == 200 and res_as["event"] is None

        st_on, res_on = _request(port, "POST", "/api/midi/simulate", {"action": "note_on", "pitch": 64, "velocity": 100})
        assert st_on == 200 and res_on["event"]["pitch"] == 64 and res_on["simulated"] is True

        st_disc, res_disc = _request(port, "POST", "/api/midi/simulate", {"action": "disconnect"})
        assert st_disc == 200 and res_disc["disconnected"] is True

        sse_thread.join(timeout=3)
        frame_types = [f["type"] for f in sse_frames]
        assert "midi_status" in frame_types
        assert any(f.get("type") == "midi_event" and f["event"]["pitch"] == 64 for f in sse_frames)

        # 3. Practice evaluation endpoint (Phrase 1 of Mary: E4 D4 C4 D4 E4 E4 E4)
        p1_pitches = [64, 62, 60, 62, 64, 64, 64]
        p1_beats = [0, 1, 2, 3, 4, 5, 6]
        spb = 60.0 / 80.0  # 0.75s/beat

        st_ev, ev_data = _request(
            port,
            "POST",
            "/api/practice/evaluate",
            {
                "piece_id": "mary_had_a_little_lamb_c_major_rh",
                "phrase_id": "p1",
                "mode": "rhythm_practice",
                "performed_notes": [
                    {"pitch": p, "onset_s": 10.0 + b * spb, "duration_s": 0.5}
                    for p, b in zip(p1_pitches, p1_beats, strict=True)
                ],
                "count_in_end_s": 10.0,
                "tolerance_beats": 0.25,
            },
        )
        assert st_ev == 200
        ev = ev_data["evaluation"]
        assert ev["alignment"]["accuracy_ratio"] == "7/7"
        assert ev["rhythm"]["rhythm_accuracy_percent"] == 100.0
        assert ev["guided_passed"] is True

        # 4. Independent test block endpoint (2/2 passes -> INDEPENDENT_PASSED)
        indep_body = {
            "action": "record",
            "piece_id": "mary_had_a_little_lamb_c_major_rh",
            "phrase_id": "p1",
            "performed_notes": [{"pitch": p, "onset_s": i * 0.5} for i, p in enumerate(p1_pitches)],
            "hints_used": 0,
        }
        st1, b1 = _request(port, "POST", "/api/practice/independent-block", indep_body)
        assert st1 == 200 and b1["block"]["block_status"] == "IN_PROGRESS"
        st2, b2 = _request(port, "POST", "/api/practice/independent-block", indep_body)
        assert st2 == 200 and b2["block"]["block_status"] == "INDEPENDENT_PASSED"

        # Hint turns independent attempt into guided
        st_h, bh = _request(
            port,
            "POST",
            "/api/practice/independent-block",
            {**indep_body, "hints_used": 1},
        )
        assert st_h == 200 and bh["evaluation"]["converted_to_guided"] is True
        assert bh["block"]["independent_passes"] == 0
    finally:
        bridge.disconnect()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
