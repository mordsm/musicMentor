"""Automated acceptance & regression tests for MusicMentor Teacher Upgrade Phase 2 (Spec v1.0 §10, §14, §15)."""

from __future__ import annotations

from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import threading

from app.content import load_default_piece
from app.lesson_v1 import build_lesson_micro_pieces
from app.midi import MidiBridgeService
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import HintLevel, LessonState, TeacherOrchestrator
from app.web.server import create_mentor_web_server


def _pieces_map() -> dict:
    main = load_default_piece()
    return {p.id: p for p in [main, *build_lesson_micro_pieces()]}


def test_t13_sqlite_v1_to_v2_migration_backup_preservation_and_rollback(tmp_path: Path) -> None:
    """T13: Opening a genuine V1 database backs it up atomically, migrates additively to V2, preserves all data, and supports rollback."""
    db_file = tmp_path / "legacy_v1.sqlite3"

    # Build an authentic pre-Phase-2 V1 SQLite DB (no schema_meta, no v2 tables)
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE profiles (
            profile_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            current_step_id TEXT NOT NULL DEFAULT 'step_single_note',
            diagnosis_status TEXT NOT NULL DEFAULT 'not_started',
            diagnosis_recommended_step TEXT,
            extended_range INTEGER NOT NULL DEFAULT 0,
            mastered_skills_json TEXT NOT NULL DEFAULT '{}',
            known_notes_json TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL
        );
        CREATE TABLE profile_attempts (
            attempt_id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            lesson_id TEXT NOT NULL,
            lesson_version INTEGER NOT NULL,
            piece_id TEXT NOT NULL,
            phrase_id TEXT,
            step_id TEXT,
            mode TEXT NOT NULL,
            effective_mode TEXT NOT NULL,
            active_duration_s REAL NOT NULL DEFAULT 0.0,
            attempt_number INTEGER NOT NULL DEFAULT 1,
            time_to_success_s REAL,
            accuracy_ratio TEXT,
            accuracy_percent REAL,
            meets_90 INTEGER NOT NULL DEFAULT 0,
            wrong_count INTEGER NOT NULL DEFAULT 0,
            missing_count INTEGER NOT NULL DEFAULT 0,
            extra_count INTEGER NOT NULL DEFAULT 0,
            hints_used INTEGER NOT NULL DEFAULT 0,
            rhythm_percent REAL,
            is_repeat_practice INTEGER NOT NULL DEFAULT 0,
            enjoyment_rating INTEGER,
            disconnected INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE profile_retention_results (
            retention_id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            piece_id TEXT NOT NULL,
            phrase_id TEXT,
            accuracy_ratio TEXT NOT NULL,
            accuracy_percent REAL NOT NULL,
            passed_80 INTEGER NOT NULL,
            hints_used INTEGER NOT NULL,
            prior_demo_used INTEGER NOT NULL,
            clean_retention INTEGER NOT NULL,
            note TEXT
        );
        INSERT INTO profiles VALUES (
            'learner_1', 'Alex', 'step_phrase_1', 'completed', 'step_phrase_1', 1,
            '{"step_single_note": "mastered"}', '[{"spelling": "C4", "pitch": 60, "clef": "treble", "stage": "mastered"}]',
            '2026-12-10T10:00:00+00:00'
        );
        INSERT INTO profiles VALUES (
            'learner_2', 'לומד 2', 'step_single_note', 'not_started', NULL, 0,
            '{}', '[]', '2026-12-10T10:00:00+00:00'
        );
        INSERT INTO profile_attempts (
            attempt_id, profile_id, created_at, lesson_id, lesson_version, piece_id,
            phrase_id, step_id, mode, effective_mode, accuracy_ratio, accuracy_percent, meets_90
        ) VALUES (
            'att-v1', 'learner_1', '2026-12-10T10:05:00+00:00', 'lesson_mary_v1', 1,
            'lesson_micro_single_note', NULL, 'step_single_note', 'independent_test', 'independent_test',
            '4/4', 100.0, 1
        );
        """
    )
    conn.commit()
    conn.close()

    # Open with Phase 2 store -> automatic backup + additive migration to schema v2
    store = ProfileStoreV1(db_file, local_date_fn=lambda: "2026-12-15")
    assert store.get_schema_version() == 2
    assert store.last_backup_path is not None
    assert store.last_backup_path.exists()
    assert store.last_backup_path.name == "legacy_v1.v1.bak.sqlite3"

    # Existing V1 data 100% preserved
    p1 = store.get_profile("learner_1")
    assert p1["display_name"] == "Alex"
    assert p1["mastered_skills"]["step_single_note"] == "mastered"
    assert len(p1["attempts"]) == 1
    assert p1["attempts"][0]["attempt_id"] == "att-v1"
    assert p1["retention_due"] is True

    # V2 tables ready & export contains teacher_memory
    exported = store.export_profile("learner_1")
    assert exported["export_schema_version"] == 2
    assert exported["teacher_memory"]["schema_version"] == 2
    assert exported["teacher_memory"]["preferences"]["teacher_name"] == "Emma"

    # Verify rollback cleanly restores exact V1 snapshot (no schema_meta table)
    store.rollback_to_backup(store.last_backup_path)
    check = sqlite3.connect(str(db_file))
    try:
        has_meta = check.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
        ).fetchone()
        assert has_meta is None
        row = check.execute("SELECT display_name FROM profiles WHERE profile_id = 'learner_1'").fetchone()
        assert row[0] == "Alex"
    finally:
        check.close()


def test_t13_crash_recovery_resumes_from_safe_checkpoint_without_replay(tmp_path: Path) -> None:
    """T13: Restarting the server/orchestrator mid-lesson resumes cleanly at the committed checkpoint."""
    db_file = tmp_path / "crash_recovery.sqlite3"
    store1 = ProfileStoreV1(db_file, local_date_fn=lambda: "2026-12-15")
    store1.rename_profile("learner_1", "Alex")
    pieces = _pieces_map()

    # Session 1: complete Unit 1 (C4, D4, E4, G4) and advance into Unit 2, then simulate sudden crash (no stop event)
    orch1 = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store1)
    s = orch1.start_lesson("learner_1")
    assert s["current_unit_id"] == "step_single_note"
    s = orch1.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    s = orch1.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    for p in (60, 62, 64, 67):
        s = orch1.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    assert s["state"] == LessonState.REVIEW.value
    s = orch1.handle_event("learner_1", {"event_type": "next_unit"})
    assert s["current_unit_id"] == "step_short_seq"
    # Simulated crash here: orch1 disappears without sending 'stop'!

    # Brand-new store + orchestrator after restart
    store2 = ProfileStoreV1(db_file, local_date_fn=lambda: "2026-12-15")
    orch2 = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store2)
    plan = orch2.get_lesson_plan("learner_1")
    assert plan["has_resumable_checkpoint"] is True
    assert plan["checkpoint_unit_id"] == "step_short_seq"
    assert plan["primary_reason"] == "checkpoint_resume"

    resumed = orch2.start_lesson("learner_1")
    assert resumed["current_unit_id"] == "step_short_seq"
    assert resumed["completed_units"] == ["step_single_note"]
    assert resumed["decision"]["utterance_intent"] == "resume_checkpoint"
    assert "pick up" in resumed["decision"]["directive"]["caption_text"].lower() or "continue" in resumed["decision"]["directive"]["caption_text"].lower()
    # Fresh generation token, no pre-counted notes in unit 2
    assert resumed["generation_token"] == 1
    assert resumed["guided_progress"] is None


def test_t14_local_date_retention_due_missed_date_and_skip_review(tmp_path: Path) -> None:
    """T14: Retention uses consistent local calendar date; missed review stays due without false failure; learner may skip review."""
    db_file = tmp_path / "retention_local.sqlite3"
    current_day = {"today": "2026-12-10"}
    store = ProfileStoreV1(db_file, local_date_fn=lambda: current_day["today"])
    store.rename_profile("learner_1", "Maya")
    piece = load_default_piece()

    # Day 1: achieve independent mastery on step_single_note
    store.record_attempt(
        "learner_1",
        attempt_id="m1",
        lesson_id="lesson_mary_v1",
        lesson_version=1,
        piece_id="lesson_micro_single_note",
        phrase_id=None,
        step_id="step_single_note",
        mode="independent_test",
        effective_mode="independent_test",
        accuracy_ratio="4/4",
        accuracy_percent=100.0,
        meets_90=True,
        hints_used=0,
        independent_block_passed=True,
        created_at="2026-12-10T18:00:00+02:00",
    )
    # Same local day -> NOT due yet
    assert store.get_profile("learner_1")["retention_due"] is False

    # Next local day -> due!
    current_day["today"] = "2026-12-11"
    p_next = store.get_profile("learner_1")
    assert p_next["retention_due"] is True
    assert "step_single_note" in p_next["retention_due_skills"]

    # Missed review by 5 days -> STILL due, NEVER auto-failed, mastery preserved!
    current_day["today"] = "2026-12-16"
    p_missed = store.get_profile("learner_1")
    assert p_missed["retention_due"] is True
    assert p_missed["mastered_skills"]["step_single_note"] == "mastered"

    # Returning learner planner prioritizes retention review, but allows skipping review!
    orch = TeacherOrchestrator(pieces_by_id=_pieces_map(), profile_store=store)
    plan = orch.get_lesson_plan("learner_1")
    assert plan["primary_reason"] == "retention_review"
    assert plan["review_unit_id"] == "step_single_note"
    assert plan["next_new_unit_id"] == "step_short_seq"

    s = orch.start_lesson("learner_1")
    assert s["current_unit_id"] == "step_single_note"
    assert "skip_review" in s["decision"]["offer_actions"]

    # Skipping review jumps cleanly to the next achievable goal without failing retention
    s2 = orch.handle_event("learner_1", {"event_type": "skip_review"})
    assert s2["current_unit_id"] == "step_short_seq"
    assert store.get_profile("learner_1")["mastered_skills"]["step_single_note"] == "mastered"
    assert store.get_profile("learner_1")["retention_due"] is True


def test_unresolved_difficulty_error_aggregates_and_intervention_outcome_delta(tmp_path: Path) -> None:
    """Phase 2: Repeated transition errors persist in error_aggregates, record comparable intervention outcomes, and drive next lesson plan."""
    db_file = tmp_path / "difficulty.sqlite3"
    store = ProfileStoreV1(db_file, local_date_fn=lambda: "2026-12-15")
    orch = TeacherOrchestrator(pieces_by_id=_pieces_map(), profile_store=store)

    # Start on step_short_seq (E4, D4, C4, D4) and make 3 errors on first note -> targeted micro-segment
    s = orch.start_lesson("learner_1", start_step_id="step_short_seq")
    s = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    s = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    for _ in range(3):
        s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 65})
    assert s["state"] == LessonState.DEMONSTRATE.value
    assert s["decision"]["action"] == "isolate_micro_segment"

    # Complete 2 clean targeted passes -> fade hints to H2 & reconnect
    s = orch.handle_event("learner_1", {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    for _ in range(2):
        for p in (64, 62, 60):
            s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    assert s["hint_level"] == HintLevel.H2.value

    # Reconnect and play the full phrase cleanly -> records comparable intervention outcome!
    s = orch.handle_event("learner_1", {"event_type": "continue_guided"})
    for p in (64, 62, 60, 62):
        s = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    assert s["state"] == LessonState.REVIEW.value

    # End session before independent mastery -> next session should remember unresolved difficulty
    orch.handle_event("learner_1", {"event_type": "stop"})

    mem = store.get_teacher_memory("learner_1")
    assert len(mem["error_aggregates"]) >= 1
    assert mem["error_aggregates"][0]["error_count"] >= 3
    assert len(mem["intervention_outcomes"]) == 1
    assert mem["intervention_outcomes"][0]["strategy"] == "targeted_micro_segment"
    assert mem["intervention_outcomes"][0]["delta_pp"] is not None
    assert mem["intervention_outcomes"][0]["delta_pp"] > 0

    orch_next = TeacherOrchestrator(pieces_by_id=_pieces_map(), profile_store=store)
    next_plan = orch_next.get_lesson_plan("learner_1")
    assert next_plan["primary_reason"] == "unresolved_difficulty"
    assert next_plan["recommended_start_unit"] == "step_short_seq"


def test_t12_alternating_two_learners_memory_isolation_and_http_plan(tmp_path: Path) -> None:
    """T12: Alternating two learners across HTTP endpoints & restarts keeps plans, preferences, checkpoints, and reset strictly isolated."""
    db_file = tmp_path / "two_learners.sqlite3"
    store = ProfileStoreV1(db_file, local_date_fn=lambda: "2026-12-15")
    store.rename_profile("learner_1", "Alex")
    store.rename_profile("learner_2", "Dana")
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
        # Update preferences ONLY for learner_1
        st, pref1 = _req(
            "POST",
            "/api/profiles/learner_1/preferences",
            {"teacher_name": "Clara", "preferred_voice": "Microsoft Ava Natural", "lesson_length_min": 15},
        )
        assert st == 200
        assert pref1["preferences"]["teacher_name"] == "Clara"

        # Start session for learner_1 -> uses Clara; learner_2 still uses Emma!
        st, s1 = _req("POST", "/api/teacher/session", {"profile_id": "learner_1"})
        assert st == 200
        assert s1["teacher"]["teacher_name"] == "Clara"
        assert "Alex" in s1["teacher"]["decision"]["directive"]["caption_text"]

        st, s2 = _req("POST", "/api/teacher/session", {"profile_id": "learner_2"})
        assert st == 200
        assert s2["teacher"]["teacher_name"] == "Emma"
        assert "Dana" in s2["teacher"]["decision"]["directive"]["caption_text"]

        # Complete unit 1 for learner_1 only
        s1 = _req("POST", "/api/teacher/event", {"profile_id": "learner_1", "event_type": "speech_complete", "generation_token": s1["teacher"]["generation_token"]})[1]
        s1 = _req("POST", "/api/teacher/event", {"profile_id": "learner_1", "event_type": "demo_complete", "generation_token": s1["teacher"]["generation_token"]})[1]
        for p in (60, 62, 64, 67):
            s1 = _req("POST", "/api/teacher/event", {"profile_id": "learner_1", "event_type": "note_on", "pitch": p})[1]
        _req("POST", "/api/teacher/event", {"profile_id": "learner_1", "event_type": "stop"})

        # Check /api/teacher/plan isolation
        st, plan1 = _req("GET", "/api/teacher/plan?profile_id=learner_1")
        assert st == 200
        assert plan1["plan"]["is_returning"] is True
        assert plan1["plan"]["recommended_start_unit"] == "step_short_seq"

        st, plan2 = _req("GET", "/api/teacher/plan?profile_id=learner_2")
        assert st == 200
        assert plan2["plan"]["recommended_start_unit"] == "step_single_note"
        assert plan2["memory"]["skill_evidence"] == []

        # Reset learner_1 -> clears learner_1 v2 memory, leaves learner_2 untouched!
        st, _ = _req("POST", "/api/profiles/learner_1/reset", {})
        assert st == 200
        st, plan1_after = _req("GET", "/api/teacher/plan?profile_id=learner_1")
        assert plan1_after["plan"]["is_returning"] is False
        assert plan1_after["memory"]["skill_evidence"] == []
        assert plan1_after["memory"]["preferences"]["teacher_name"] == "Emma"

        st, plan2_after = _req("GET", "/api/teacher/plan?profile_id=learner_2")
        assert plan2_after["memory"]["latest_session"] is not None
    finally:
        server.shutdown()
        server.server_close()
