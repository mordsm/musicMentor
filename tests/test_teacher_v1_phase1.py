"""Automated acceptance & regression tests for MusicMentor Teacher Upgrade Phase 1 (Spec v1.0 §15)."""

from __future__ import annotations

from http.client import HTTPConnection
import json
from pathlib import Path
import threading

from app.content import SegmentRef, load_default_piece, slice_segment_notes
from app.lesson_v1 import build_lesson_micro_pieces
from app.midi import MidiBridgeService
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import HintLevel, LessonState, TeacherConfig, TeacherOrchestrator
from app.web.server import create_mentor_web_server


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _build_orchestrator(tmp_path: Path, clock: FakeClock | None = None) -> tuple[TeacherOrchestrator, ProfileStoreV1, FakeClock]:
    clk = clock or FakeClock()
    store = ProfileStoreV1(tmp_path / "teacher_p1.sqlite3")
    mary = load_default_piece()
    micros = build_lesson_micro_pieces()
    pieces = {p.id: p for p in (mary, *micros)}
    orch = TeacherOrchestrator(
        pieces_by_id=pieces,
        profile_store=store,
        config=TeacherConfig(teacher_name="Emma"),
        clock=clk,
    )
    return orch, store, clk


def _advance_to_guided_play(orch: TeacherOrchestrator, profile_id: str) -> dict:
    st = orch.get_state(profile_id)
    tok = st["generation_token"]
    st = orch.handle_event(profile_id, {"event_type": "speech_complete", "generation_token": tok})
    assert st["state"] == LessonState.DEMONSTRATE.value
    tok2 = st["generation_token"]
    st = orch.handle_event(profile_id, {"event_type": "demo_complete", "generation_token": tok2})
    assert st["state"] == LessonState.GUIDED_PLAY.value
    return st


def test_t02_segment_ref_derives_exact_piece_v1_subsegment() -> None:
    mary = load_default_piece()
    seg = SegmentRef(
        piece_id=mary.id,
        piece_revision=mary.revision,
        phrase_id="p1",
        start_note_index=1,
        end_note_index=4,
    )
    notes, start_beat, end_beat = slice_segment_notes(mary, seg)
    assert [n.spelling for _, n in notes] == ["D4", "C4", "D4"]
    assert [ev_idx for ev_idx, _ in notes] == [1, 2, 3]
    assert start_beat == 1.0 and end_beat == 4.0
    assert seg.is_targeted_subsegment is True


def test_t03_and_t04_guided_completion_without_90_gate_vs_exact_independent_scoring(tmp_path: Path) -> None:
    orch, _, _ = _build_orchestrator(tmp_path)
    orch.start_lesson("learner_1", unit_ids=("step_single_note", "step_short_seq"))
    st = _advance_to_guided_play(orch, "learner_1")

    # Step 1 notes: C4 (60), D4 (62), E4 (64), G4 (67)
    # T03: Play C4, wrong E4 (corrected to D4), E4, G4 -> 100% completion, 75% first-pass, NO forced restart!
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60})
    st_err = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64})  # wrong instead of D4
    assert st_err["decision"]["utterance_intent"] == "correction_first"
    assert "left" in st_err["decision"]["directive"]["caption_text"].lower()
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 62})  # corrected D4
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64})  # E4
    st_done = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67})  # G4

    assert st_done["state"] == LessonState.REVIEW.value
    gm = st_done["last_guided_metrics"]
    assert gm["completion_percent"] == 100.0
    assert gm["completion_ratio"] == "4/4"
    assert gm["first_pass_percent"] == 75.0
    assert gm["first_pass_ratio"] == "3/4"
    assert gm["note_hold_metric_status"] == "unavailable"  # T17: no duration supplied
    assert "step_single_note" in st_done["completed_units"]

    # T04: Same input in Independent Check preserves exact M/(N+I) = 4/5 = 80% (< 90%) and HintLevel H0!
    st_ind = orch.handle_event("learner_1", {"event_type": "start_independent"})
    assert st_ind["state"] == LessonState.INDEPENDENT_CHECK.value
    assert st_ind["decision"]["hint_level"] == HintLevel.H0.value
    for p in (60, 64, 62, 64, 67):
        orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    st_res = orch.handle_event("learner_1", {"event_type": "finish_independent"})
    assert st_res["state"] == LessonState.REVIEW.value
    ind = st_res["last_independent_result"]
    assert ind["alignment"]["accuracy_ratio"] == "4/5"
    assert ind["alignment"]["accuracy_percent"] == 80.0
    assert ind["passed_90"] is False


def test_t05_and_t06_three_errors_isolate_micro_segment_then_fade_hints_and_bound_retries(tmp_path: Path) -> None:
    orch, _, _ = _build_orchestrator(tmp_path)
    orch.start_lesson("learner_1", unit_ids=("step_single_note", "step_short_seq"))
    _advance_to_guided_play(orch, "learner_1")

    # Play C4 correctly, then miss D4 three times -> isolates 2-3 note micro-segment [0:3] (C4, D4, E4)
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60})
    st1 = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 65})
    assert st1["decision"]["utterance_intent"] == "correction_first"
    st2 = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 65})
    assert st2["decision"]["utterance_intent"] == "correction_second"
    assert st2["decision"]["highlight_target_key"] is True
    st3 = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 65})
    assert st3["decision"]["action"] == "isolate_micro_segment"
    assert st3["state"] == LessonState.DEMONSTRATE.value
    assert st3["active_segment"]["is_targeted_subsegment"] is True
    assert st3["active_segment"]["start_note_index"] == 0
    assert st3["active_segment"]["end_note_index"] == 3

    # Finish targeted demo -> TARGETED_PRACTICE, succeed cleanly TWICE -> fades hint H3 -> H2 & reconnects!
    st_t = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": st3["generation_token"]})
    assert st_t["state"] == LessonState.TARGETED_PRACTICE.value

    for _ in range(2):
        for p in (60, 62, 64):
            st_t = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})

    assert st_t["state"] == LessonState.REVIEW.value
    assert st_t["decision"]["action"] == "fade_hints_and_reconnect"
    assert st_t["hint_level"] == HintLevel.H2.value
    assert st_t["active_segment"]["is_targeted_subsegment"] is False


def test_t07_t09_t10_stale_tokens_demo_lock_pause_skip_and_disconnect(tmp_path: Path) -> None:
    orch, _, _ = _build_orchestrator(tmp_path)
    st0 = orch.start_lesson("learner_1", unit_ids=("step_single_note", "step_short_seq"))
    old_token = st0["generation_token"]

    # T07: Playing during GREETING or DEMONSTRATE is ignored (never scored!)
    ignored = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60})
    assert ignored["ignored"] is True

    st_demo = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": old_token})
    assert st_demo["state"] == LessonState.DEMONSTRATE.value
    # Stale speech_complete with old token must be rejected!
    stale = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": old_token})
    assert stale["ignored"] is True and stale["ignore_reason"] == "stale_generation_token"

    # T09: Pause cancels active audio & freezes state; resume returns cleanly
    st_pause = orch.handle_event("learner_1", {"event_type": "pause"})
    assert st_pause["state"] == LessonState.PAUSED.value
    assert st_pause["decision"]["directive"]["action"] == "cancel_all"
    st_resume = orch.handle_event("learner_1", {"event_type": "resume"})
    assert st_resume["state"] == LessonState.DEMONSTRATE.value

    # Finish demo -> GUIDED_PLAY, then T10: USB disconnect freezes without false failure
    st_play = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": st_resume["generation_token"]})
    assert st_play["state"] == LessonState.GUIDED_PLAY.value
    st_disc = orch.handle_event("learner_1", {"event_type": "disconnect"})
    assert st_disc["state"] == LessonState.DISCONNECTED.value
    assert st_disc["decision"]["directive"]["action"] == "cancel_all"
    assert st_disc["checkpoint"]["reason"] == "midi_disconnected"

    # Reconnect returns safely to GUIDED_PLAY
    st_rec = orch.handle_event("learner_1", {"event_type": "reconnect"})
    assert st_rec["state"] == LessonState.GUIDED_PLAY.value

    # T09: Skip advances unit without marking skipped unit as completed/mastered
    st_skip = orch.handle_event("learner_1", {"event_type": "skip"})
    assert st_skip["current_unit_id"] == "step_short_seq"
    assert "step_single_note" in st_skip["skipped_units"]
    assert "step_single_note" not in st_skip["completed_units"]


def test_t12_and_t18_profile_isolation_hesitation_no_nagging_and_fluent_silence(tmp_path: Path) -> None:
    orch, store, clk = _build_orchestrator(tmp_path)
    store.rename_profile("learner_1", "David")
    store.rename_profile("learner_2", "Maya")

    st1 = orch.start_lesson("learner_1", unit_ids=("step_single_note", "step_short_seq"))
    st2 = orch.start_lesson("learner_2", unit_ids=("step_single_note", "step_short_seq"))
    assert "David" in st1["decision"]["directive"]["caption_text"]
    assert "Maya" in st2["decision"]["directive"]["caption_text"]
    assert st1["session_id"] != st2["session_id"]

    # T18: Hesitation fires ONCE after >= 10s idle in GUIDED_PLAY (never before 10s, never nags twice)
    _advance_to_guided_play(orch, "learner_1")
    clk.advance(5.0)
    st_no = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert st_no["decision"]["utterance_intent"] == "handoff"  # unchanged before 10s

    clk.advance(4.0)  # 9s total -> STILL < 10s!
    st_still_no = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert st_still_no["decision"]["utterance_intent"] == "handoff"

    clk.advance(2.0)  # 11s total -> >= 10s!
    st_hes = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert st_hes["decision"]["utterance_intent"] == "hesitation"
    tok_after_hes = st_hes["generation_token"]

    clk.advance(15.0)
    st_hes2 = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert st_hes2["generation_token"] == tok_after_hes  # zero repeated nagging!

    # T18: Fluent playing prefers silence mid-phrase (no speech on clean notes 1..3)
    for p in (60, 62, 64):
        st_f = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p, "duration_s": 0.4, "velocity": 90})
        assert st_f["decision"]["directive"]["action"] == "none"
    st_end = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67, "duration_s": 0.4, "velocity": 90})
    assert st_end["state"] == LessonState.REVIEW.value
    assert st_end["last_guided_metrics"]["duration_available"] is True
    assert st_end["last_guided_metrics"]["note_hold_metric_status"] == "measured"


def test_http_teacher_endpoints_end_to_end_and_sample_dialogue(tmp_path: Path) -> None:
    store = ProfileStoreV1(tmp_path / "http_teacher.sqlite3")
    store.rename_profile("learner_1", "Alex")
    bridge = MidiBridgeService()
    server = create_mentor_web_server(host="127.0.0.1", port=0, midi_bridge=bridge, profile_store=store)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    def _req(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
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
            return resp.status, json.loads(resp.read().decode("utf-8"))
        finally:
            conn.close()

    try:
        st, start = _req("POST", "/api/teacher/session", {"profile_id": "learner_1", "start_step_id": "step_single_note"})
        assert st == 200
        t0 = start["teacher"]
        assert t0["state"] == "GREETING"
        assert "Emma" in t0["decision"]["directive"]["caption_text"]

        st, demo = _req(
            "POST",
            "/api/teacher/event",
            {"profile_id": "learner_1", "event_type": "speech_complete", "generation_token": t0["generation_token"]},
        )
        assert st == 200 and demo["teacher"]["state"] == "DEMONSTRATE"

        st, ready = _req(
            "POST",
            "/api/teacher/event",
            {"profile_id": "learner_1", "event_type": "demo_complete", "generation_token": demo["teacher"]["generation_token"]},
        )
        assert st == 200 and ready["teacher"]["state"] == "GUIDED_PLAY"

        # Play C4, wrong E4, corrected D4, E4, G4
        for p in (60, 64, 62, 64, 67):
            st, res = _req("POST", "/api/teacher/event", {"profile_id": "learner_1", "event_type": "note_on", "pitch": p})
            assert st == 200
        assert res["teacher"]["state"] == "REVIEW"
        assert res["teacher"]["last_guided_metrics"]["first_pass_percent"] == 75.0
        assert res["teacher"]["last_guided_metrics"]["completion_percent"] == 100.0
        assert len(res["teacher"]["dialogue_log"]) >= 4
    finally:
        bridge.disconnect()
        server.shutdown()
        server.server_close()
        t.join(timeout=2)
