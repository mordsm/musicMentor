"""Integration tests for Phase D full lesson, 2 isolated profiles, diagnosis, retention, and restart persistence."""

from __future__ import annotations

from http.client import HTTPConnection
import json
from pathlib import Path
import threading

from app.midi import MidiBridgeService
from app.profiles_v1 import ProfileStoreV1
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


def test_phase_d_full_lesson_profiles_isolation_and_restart_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_d.sqlite3"
    store1 = ProfileStoreV1(db_path)
    bridge1 = MidiBridgeService()
    server1 = create_mentor_web_server(host="127.0.0.1", port=0, midi_bridge=bridge1, profile_store=store1)
    port1 = server1.server_address[1]
    t1 = threading.Thread(target=server1.serve_forever, daemon=True)
    t1.start()

    try:
        # 1. First lesson bundle & diagnosis spec
        st, lesson_data = _request(port1, "GET", "/api/lesson/first")
        assert st == 200
        lesson = lesson_data["lesson"]
        assert len(lesson["steps"]) == 8
        assert "mary_had_a_little_lamb_c_major_rh" in lesson["pieces"]
        assert "mary_step1_single_notes" in lesson["pieces"]
        assert lesson["diagnosis_spec"]["max_duration_seconds"] == 180

        # 2. Profiles list (2 isolated profiles)
        st, prof_list = _request(port1, "GET", "/api/profiles")
        assert st == 200
        assert [p["profile_id"] for p in prof_list["profiles"]] == ["learner_1", "learner_2"]

        # 3. Rename & run diagnosis for learner_1 -> adaptive placement to step_phrase_1
        st, renamed = _request(port1, "POST", "/api/profiles/learner_1/rename", {"display_name": "תלמיד א"})
        assert st == 200 and renamed["profile"]["display_name"] == "תלמיד א"

        st, diag_res = _request(
            port1,
            "POST",
            "/api/lesson/diagnosis",
            {
                "profile_id": "learner_1",
                "skipped": False,
                "duration_s": 55.0,
                "task_pitches": {
                    "diag_middle_c": [60],
                    "diag_cde_treble": [60, 62, 64],
                    "diag_short_motif": [64, 62, 60, 62],
                },
            },
        )
        assert st == 200
        assert diag_res["diagnosis"]["recommended_step"] == "step_phrase_1"
        assert diag_res["profile"]["extended_range"] is True

        # 4. Complete 2/2 independent block for learner_1 on Phrase 1 -> promoted to 'mastered' + enjoyment rating
        p1_notes = [{"pitch": p, "onset_s": i * 0.5} for i, p in enumerate([64, 62, 60, 62, 64, 64, 64])]
        indep_req = {
            "action": "record",
            "profile_id": "learner_1",
            "step_id": "step_phrase_1",
            "piece_id": "mary_had_a_little_lamb_c_major_rh",
            "phrase_id": "p1",
            "performed_notes": p1_notes,
            "hints_used": 0,
            "active_duration_s": 12.0,
        }
        st1, r1 = _request(port1, "POST", "/api/practice/independent-block", indep_req)
        assert st1 == 200 and r1["block"]["block_status"] == "IN_PROGRESS"
        assert r1["profile"]["mastered_skills"]["step_phrase_1"] == "practicing"

        st2, r2 = _request(port1, "POST", "/api/practice/independent-block", indep_req)
        assert st2 == 200 and r2["block"]["block_status"] == "INDEPENDENT_PASSED"
        assert r2["profile"]["mastered_skills"]["step_phrase_1"] == "mastered"

        attempt_id = r2["attempt_id"]
        st_en, en_res = _request(
            port1,
            "POST",
            "/api/profiles/learner_1/enjoyment",
            {"attempt_id": attempt_id, "rating": 5},
        )
        assert st_en == 200
        assert en_res["profile"]["attempts"][-1]["enjoyment_rating"] == 5

        # 5. Next-day retention check (>=80%, 0 hints, no prior demo) -> promotes to 'retained'
        st_ret, ret_res = _request(
            port1,
            "POST",
            "/api/lesson/retention",
            {
                "profile_id": "learner_1",
                "step_id": "step_phrase_1",
                "piece_id": "mary_had_a_little_lamb_c_major_rh",
                "phrase_id": "p1",
                "performed_notes": p1_notes,
                "hints_used": 0,
                "prior_demo_used": False,
            },
        )
        assert st_ret == 200
        assert ret_res["retention"]["clean_retention"] is True
        assert ret_res["profile"]["mastered_skills"]["step_phrase_1"] == "retained"

        # 6. Verify learner_2 remained 100% isolated!
        st_p2, p2_data = _request(port1, "GET", "/api/profiles/learner_2")
        assert st_p2 == 200
        assert p2_data["profile"]["attempts"] == []
        assert p2_data["profile"]["mastered_skills"] == {}
        assert p2_data["profile"]["diagnosis_status"] == "not_started"

        # 7. Export learner_1 JSON
        st_exp, exp_data = _request(port1, "GET", "/api/profiles/learner_1/export")
        assert st_exp == 200
        assert exp_data["profile"]["display_name"] == "תלמיד א"
        assert len(exp_data["profile"]["retention_results"]) == 1
    finally:
        bridge1.disconnect()
        server1.shutdown()
        server1.server_close()
        t1.join(timeout=2)

    # 8. Restart server from scratch against same SQLite DB -> progress persists across close/reopen!
    store2 = ProfileStoreV1(db_path)
    bridge2 = MidiBridgeService()
    server2 = create_mentor_web_server(host="127.0.0.1", port=0, midi_bridge=bridge2, profile_store=store2)
    port2 = server2.server_address[1]
    t2 = threading.Thread(target=server2.serve_forever, daemon=True)
    t2.start()

    try:
        st_re, re_data = _request(port2, "GET", "/api/profiles/learner_1")
        assert st_re == 200
        assert re_data["profile"]["display_name"] == "תלמיד א"
        assert re_data["profile"]["mastered_skills"]["step_phrase_1"] == "retained"
        assert len(re_data["profile"]["attempts"]) == 2

        # Reset learner_1 -> does not affect learner_2
        st_rst, rst_data = _request(port2, "POST", "/api/profiles/learner_1/reset", {})
        assert st_rst == 200
        assert rst_data["profile"]["attempts"] == []
        assert rst_data["profile"]["mastered_skills"] == {}
    finally:
        bridge2.disconnect()
        server2.shutdown()
        server2.server_close()
        t2.join(timeout=2)
