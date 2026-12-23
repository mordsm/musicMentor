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


def test_four_new_melodies_and_repeated_long_note_bounce_protection(tmp_path: Path) -> None:
    pieces_list = list_content_pieces()
    # Canonical Lesson 1 piece must ALWAYS remain first in catalog order
    assert pieces_list[0].id == "mary_had_a_little_lamb_c_major_rh"
    pieces = {p.id: p for p in pieces_list}

    new_ids = (
        "jingle_bells_c_major_rh",
        "london_bridge_c_major_rh",
        "when_the_saints_c_major_rh",
        "oh_susanna_c_major_rh",
        "aura_lee_c_major_rh",
        "old_macdonald_c_major_rh",
        "row_your_boat_c_major_rh",
        "go_tell_aunt_rhody_c_major_rh",
        "new_world_symphony_c_major_rh",
        "vivaldi_spring_c_major_rh",
        "uga_uga_c_major_rh",
        "camptown_races_c_major_rh",
    )
    assert len(pieces_list) >= 16
    for pid in new_ids:
        assert pid in pieces
        piece = pieces[pid]
        assert piece.bar_count == 8
        assert piece.total_beats == 32.0
        assert len(piece.phrases) == 4
        assert all(60 <= n.pitch <= 72 for n in piece.note_events)

    # Repeated identical notes where 2nd note is long (Yonatan HaKatan bar 1: G4(1), E4(1), E4(2)):
    # A hardware dual-channel echo (4ms) or contact bounce (25ms) on the first E4 MUST NOT steal the second (long) E4!
    store = ProfileStoreV1(tmp_path / "repeat_long_note.sqlite3")
    orch = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store)
    s = orch.start_lesson("learner_1", piece_id="yonatan_hakatan_c_major_rh", start_step_id="yonatan_hakatan_c_major_rh:p1")
    s = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    s = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})

    # Note 0: G4 (67)
    s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67, "channel": 0, "host_monotonic_s": 1.000})
    assert s["guided_progress"]["cursor"] == 1
    # Note 1: first E4 (64, quarter)
    s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64, "channel": 0, "host_monotonic_s": 1.500})
    assert s["guided_progress"]["cursor"] == 2
    assert s["expected_note"]["pitch"] == 64  # Still expecting the 2nd (long) E4!
    # Dual-channel echo 4ms later on ch1 -> MUST be ignored, NOT steal the 2nd (long) E4!
    echo = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64, "channel": 1, "host_monotonic_s": 1.504})
    assert echo["ignored"] is True and echo["ignore_reason"] == "hardware_bounce_or_layer_echo"
    # Mechanical switch bounce 25ms later on ch0 -> MUST be ignored, NOT steal the 2nd (long) E4!
    bounce = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64, "channel": 0, "host_monotonic_s": 1.525})
    assert bounce["ignored"] is True and bounce["ignore_reason"] == "hardware_bounce_or_layer_echo"
    # Learner's real press on the 2nd (long) E4 350ms later -> MUST register cleanly and advance to cursor 3 (F4)!
    real_long = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64, "channel": 0, "host_monotonic_s": 1.850})
    assert not real_long.get("ignored")
    assert real_long["guided_progress"]["cursor"] == 3
    assert real_long["expected_note"]["pitch"] == 65  # F4


def test_part2_technique_and_finger_lessons_validate() -> None:
    pieces = {p.id: p for p in list_content_pieces()}
    tech_ids = (
        "tech_01_finger_independence_rh",
        "tech_02_c_major_scale_thumb_under_rh",
        "tech_03_reaching_la_stretch_shift_rh",
        "tech_04_chords_c_f_g_am_rh",
        "tech_05_rhythm_durations_rests_rh",
        "tech_06_intervals_and_f_sharp_rh",
    )
    for tid in tech_ids:
        assert tid in pieces
        piece = pieces[tid]
        assert piece.bar_count == 8
        assert piece.total_beats == 32.0
        assert len(piece.phrases) == 4
        assert all(60 <= n.pitch <= 72 for n in piece.note_events)

    # Lesson 2 teaches C4..C5 thumb-under (F4 with finger 1, C5 with finger 5)
    scale = pieces["tech_02_c_major_scale_thumb_under_rh"]
    assert any(n.spelling == "F4" and n.fingering == 1 for n in scale.note_events)
    assert any(n.spelling == "C5" and n.fingering == 5 for n in scale.note_events)

    # Lesson 5 includes both eighth-notes (0.5 beats) and rests
    rhythm = pieces["tech_05_rhythm_durations_rests_rh"]
    assert any(ev.kind == "rest" for ev in rhythm.events)
    assert any(n.duration_beats == 0.5 for n in rhythm.note_events)

    # Lesson 6 introduces first black key F#4 (MIDI 66)
    intervals = pieces["tech_06_intervals_and_f_sharp_rh"]
    assert any(n.pitch == 66 and n.spelling == "F#4" for n in intervals.note_events)



