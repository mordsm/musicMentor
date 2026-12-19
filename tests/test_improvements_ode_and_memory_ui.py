"""Tests for Ode to Joy PieceV1, hands-free MIDI Pulse routing, and Teacher Memory UI panel."""

from __future__ import annotations

from http.client import HTTPConnection
import json
from pathlib import Path
import threading

from app.content import list_content_pieces
from app.midi import MidiBridgeService
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import LessonState, TeacherOrchestrator
from app.web.server import create_mentor_web_server


def test_ode_to_joy_validates_as_piece_v1_and_preserves_mary_as_index_zero() -> None:
    pieces = list_content_pieces()
    ids = [p.id for p in pieces]
    assert ids[0] == "mary_had_a_little_lamb_c_major_rh"
    assert "ode_to_joy_c_major_rh" in ids

    ode = next(p for p in pieces if p.id == "ode_to_joy_c_major_rh")
    assert ode.schema_version == 1
    assert ode.bar_count == 8
    assert ode.total_beats == 32.0
    assert len(ode.note_events) == 30
    assert len(ode.phrases) == 4
    # Introduces F4 (pitch 65, finger 4) smoothly in five-finger C4-G4 range
    assert any(n.pitch == 65 and n.spelling == "F4" and n.fingering == 4 for n in ode.note_events)


def test_private_lesson_on_ode_to_joy_and_hands_free_midi_pulse_warmup(tmp_path: Path) -> None:
    store = ProfileStoreV1(tmp_path / "ode.sqlite3")
    pieces = {p.id: p for p in list_content_pieces()}
    orch = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store)

    # Start Private Lesson directly on Ode to Joy -> phrase 1..4 + full
    s = orch.start_lesson("learner_1", piece_id="ode_to_joy_c_major_rh")
    assert s["current_unit_id"] == "ode_to_joy_c_major_rh:p1"
    assert s["unit_count"] == 5
    assert "Ode to Joy" in s["active_segment"]["label"]

    s = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    s = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    assert s["state"] == LessonState.GUIDED_PLAY.value

    # Play Phrase 1 of Ode to Joy cleanly: E E F G G F E D
    for p in (64, 64, 65, 67, 67, 65, 64, 62):
        s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    assert s["state"] == LessonState.REVIEW.value
    assert s["last_guided_metrics"]["completion_percent"] == 100.0
    assert s["last_guided_metrics"]["first_pass_percent"] == 100.0

    # Hands-free MIDI note_on during pulse_warmup automatically evaluates steady pulse!
    s = orch.handle_event("learner_1", {"event_type": "start_rhythm_pulse"})
    assert s["rhythm_stage"] == "pulse_warmup"
    # Ode to Joy is 84 BPM -> 0.75x = 63 BPM -> 0.9524s/beat
    for onset in (0.0, 0.95, 1.90, 2.86):
        s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60, "onset_s": onset})
    assert s["state"] == LessonState.REVIEW.value
    assert s["rhythm_stage"] == "slow_phrase"
    assert s["last_pulse_evidence"]["within_tolerance"] is True


def test_http_catalog_and_teacher_memory_ui_elements_served(tmp_path: Path) -> None:
    store = ProfileStoreV1(tmp_path / "ui.sqlite3")
    bridge = MidiBridgeService()
    server = create_mentor_web_server(host="127.0.0.1", port=0, midi_bridge=bridge, profile_store=store)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/api/lesson/first")
            resp = conn.getresponse()
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            cat_ids = [c["id"] for c in data["lesson"]["catalog"]]
            assert cat_ids[0] == "mary_had_a_little_lamb_c_major_rh"
            assert "ode_to_joy_c_major_rh" in cat_ids
            assert "yonatan_hakatan_c_major_rh" in cat_ids
            assert "twinkle_twinkle_c_major_rh" in cat_ids
            assert "ode_to_joy_c_major_rh" in data["lesson"]["pieces"]
            assert "yonatan_hakatan_c_major_rh" in data["lesson"]["pieces"]
            assert "twinkle_twinkle_c_major_rh" in data["lesson"]["pieces"]

            conn.request("GET", "/")
            resp2 = conn.getresponse()
            assert resp2.status == 200
            html = resp2.read().decode("utf-8")
            assert 'id="piece-catalog-select"' in html
            assert 'id="prof-teacher-memory-section"' in html
            assert 'id="btn-pl-pulse"' in html
            assert 'id="btn-pl-voice"' in html
        finally:
            conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_yonatan_hakatan_and_twinkle_twinkle_validate_and_progress_in_private_lesson(tmp_path: Path) -> None:
    pieces_list = list_content_pieces()
    pieces = {p.id: p for p in pieces_list}
    assert "yonatan_hakatan_c_major_rh" in pieces
    assert "twinkle_twinkle_c_major_rh" in pieces

    yonatan = pieces["yonatan_hakatan_c_major_rh"]
    assert yonatan.bar_count == 8
    assert yonatan.total_beats == 32.0
    assert len(yonatan.phrases) == 4
    assert len(yonatan.note_events) == 24

    twinkle = pieces["twinkle_twinkle_c_major_rh"]
    assert twinkle.bar_count == 12
    assert twinkle.total_beats == 48.0
    assert len(twinkle.phrases) == 6
    assert len(twinkle.note_events) == 42
    # Extends gently up to A4 (La, MIDI 69)
    assert any(n.pitch == 69 and n.spelling == "A4" for n in twinkle.note_events)

    store = ProfileStoreV1(tmp_path / "new_pieces.sqlite3")
    orch = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store)
    s = orch.start_lesson("learner_1", piece_id="yonatan_hakatan_c_major_rh", start_step_id="yonatan_hakatan_c_major_rh:full")
    assert "Yonatan HaKatan" in s["active_segment"]["label"]
    s = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    s = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    for note in yonatan.note_events:
        s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": note.pitch})
    assert s["state"] == LessonState.REVIEW.value
    assert s["pending_auto_action"] == "next_piece:twinkle_twinkle_c_major_rh"

    nxt = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    assert nxt["current_unit_id"] == "twinkle_twinkle_c_major_rh:p1"
    assert "Twinkle Twinkle Little Star" in nxt["active_segment"]["label"]

