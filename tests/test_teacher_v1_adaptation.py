"""Automated tests for Dynamic Personalization & Observation-Driven Adaptation Layer."""

from __future__ import annotations

from pathlib import Path
import sqlite3

from app.content import list_content_pieces
from app.lesson_v1 import build_lesson_micro_pieces
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import LessonState, TeacherOrchestrator


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _setup(tmp_path: Path) -> tuple[TeacherOrchestrator, ProfileStoreV1, FakeClock]:
    clk = FakeClock()
    store = ProfileStoreV1(tmp_path / "adapt.sqlite3", local_date_fn=lambda: "2026-12-16")
    store.rename_profile("learner_1", "Alex")
    pieces = {p.id: p for p in [*list_content_pieces(), *build_lesson_micro_pieces()]}
    orch = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store, clock=clk)
    return orch, store, clk


def _to_play(orch: TeacherOrchestrator, profile_id: str = "learner_1") -> dict:
    s = orch.get_state(profile_id)
    if s["state"] == LessonState.GREETING.value:
        s = orch.handle_event(profile_id, {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    if s["state"] == LessonState.DEMONSTRATE.value:
        s = orch.handle_event(profile_id, {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    return s


def test_energy_mode_switching_concise_depth_and_zero_waste_short_plan(tmp_path: Path) -> None:
    orch, store, _ = _setup(tmp_path)

    # Switch learner_1 to 'short' (5m zero-waste) -> learner_2 remains 'calm'
    store.update_preferences("learner_1", energy_mode="short")
    assert store.get_preferences("learner_1")["energy_mode"] == "short"
    assert store.get_preferences("learner_2")["energy_mode"] == "calm"

    plan_short = orch.get_lesson_plan("learner_1")
    assert plan_short["energy_mode"] == "short"
    assert plan_short["zero_waste_trimmed"] is True
    assert len(plan_short["planned_units"]) <= 2
    assert plan_short["lesson_length_min"] == 5

    # Active session switch to 'focused' -> concise cues, brisk demo tempo
    orch.start_lesson("learner_1", start_step_id="step_short_seq")
    _to_play(orch)
    s_focus = orch.handle_event("learner_1", {"event_type": "set_energy_mode", "energy_mode": "focused"})
    assert s_focus["adaptation"]["energy_mode"] == "focused"
    assert s_focus["adaptation"]["communication_depth"] == "concise"
    # Wrong note in focused mode uses concise cue (no verbose fluff, no emotion diagnosis)
    w = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 65})
    cap = w["decision"]["directive"]["caption_text"].lower()
    assert len(cap) < 40
    assert "frustrated" not in cap and "tired" not in cap


def test_observation_based_adaptive_hesitation_respects_slow_deliberate_player(tmp_path: Path) -> None:
    orch, _, clk = _setup(tmp_path)
    orch.start_lesson("learner_1", start_step_id="step_phrase_1")
    _to_play(orch)

    # Learner plays 4 notes deliberately every 3.5 seconds (E4, D4, C4, D4)
    for pitch in (64, 62, 60, 62):
        clk.advance(3.5)
        st = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": pitch})

    # Median inter-note interval is 3.5s -> adaptive hesitation threshold > 12s (not rigid 8s!)
    adaptive_s = st["adaptation"]["adaptive_hesitation_s"]
    assert adaptive_s >= 12.0

    # At 9.0s idle, slow deliberate player MUST NOT be nudged prematurely!
    clk.advance(9.0)
    h_early = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert h_early["decision"]["utterance_intent"] != "hesitation"

    # Once past adaptive threshold, gentle single prompt fires cleanly
    clk.advance(6.0)
    h_due = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert h_due["decision"]["utterance_intent"] == "hesitation"


def test_natural_high_note_stop_offered_only_at_completed_phrase_boundary(tmp_path: Path) -> None:
    orch, store, clk = _setup(tmp_path)
    store.update_preferences("learner_1", energy_mode="short")
    orch.start_lesson("learner_1", start_step_id="step_single_note")
    _to_play(orch)

    # Simulate 5.5 minutes elapsed mid-phrase -> NEVER interrupts while playing notes 1-3
    clk.advance(330.0)
    for pitch in (60, 62, 64):
        mid = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": pitch})
        assert mid["state"] == LessonState.GUIDED_PLAY.value

    # Completing note 4 cleanly -> offers natural high-note stop at REVIEW boundary!
    done = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67})
    assert done["state"] == LessonState.REVIEW.value
    assert done["decision"]["utterance_intent"] == "natural_stop_offer"
    assert done["adaptation"]["natural_stop_offered"] is True


def test_idempotent_column_upgrade_on_existing_v2_database(tmp_path: Path) -> None:
    """Opening an existing Phase 2 DB without energy_mode/communication_style adds them safely."""
    db_file = tmp_path / "existing_v2.sqlite3"
    # Create a Phase 2 store then drop the new columns by recreating learner_preferences without them
    ProfileStoreV1(db_file)
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        DROP TABLE learner_preferences;
        CREATE TABLE learner_preferences (
            profile_id TEXT PRIMARY KEY REFERENCES profiles(profile_id) ON DELETE CASCADE,
            teacher_name TEXT NOT NULL DEFAULT 'Emma',
            preferred_voice TEXT NOT NULL DEFAULT '',
            preferred_tempo_scale REAL NOT NULL DEFAULT 1.0,
            lesson_length_min INTEGER NOT NULL DEFAULT 12,
            hint_preference TEXT NOT NULL DEFAULT 'H3',
            updated_at TEXT NOT NULL
        );
        INSERT INTO learner_preferences VALUES ('learner_1', 'Clara', '', 1.0, 12, 'H2', '2026-12-15T10:00:00+00:00');
        """
    )
    conn.commit()
    conn.close()

    reopened = ProfileStoreV1(db_file)
    prefs = reopened.get_preferences("learner_1")
    assert prefs["teacher_name"] == "Clara"
    assert prefs["hint_preference"] == "H2"
    assert prefs["energy_mode"] == "calm"
    assert prefs["communication_style"] == "balanced"


def test_emma_hands_free_auto_leads_from_step_to_step_and_next_piece(tmp_path: Path) -> None:
    """Completing a guided unit lets Emma automatically lead into the next step (and next piece) on speech_complete without mouse clicks."""
    orch, _, _ = _setup(tmp_path)

    # Start Step 1 (C4, D4, E4, G4)
    orch.start_lesson("learner_1", start_step_id="step_single_note")
    _to_play(orch)
    for pitch in (60, 62, 64, 67):
        rev = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": pitch})
    assert rev["state"] == LessonState.REVIEW.value
    assert rev["pending_auto_action"] == "next_unit"
    assert "four-note opening motif" in rev["decision"]["directive"]["caption_text"].lower()

    # The instant Emma finishes speaking review -> automatically advances to Step 2 and begins demo!
    step2 = orch.handle_event(
        "learner_1",
        {"event_type": "speech_complete", "generation_token": rev["generation_token"]},
    )
    assert step2["current_unit_id"] == "step_short_seq"
    assert step2["state"] == LessonState.DEMONSTRATE.value

    # Manual Pause during REVIEW cancels pending_auto_action so learner keeps full control
    orch.start_lesson("learner_1", start_step_id="step_single_note")
    _to_play(orch)
    for pitch in (60, 62, 64, 67):
        rev2 = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": pitch})
    assert rev2["pending_auto_action"] == "next_unit"
    paused = orch.handle_event("learner_1", {"event_type": "pause"})
    assert paused["state"] == LessonState.PAUSED.value
    assert paused["pending_auto_action"] is None

    # Finishing final Step 8 (step_full_rhythm) automatically leads into Ode to Joy!
    orch.start_lesson("learner_1", start_step_id="step_full_rhythm")
    s8 = _to_play(orch)
    piece_mary = orch.pieces_by_id["mary_had_a_little_lamb_c_major_rh"]
    for note in piece_mary.note_events:
        s8 = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": note.pitch})
    assert s8["state"] == LessonState.REVIEW.value
    assert s8["pending_auto_action"] == "next_piece:ode_to_joy_c_major_rh"

    ode_start = orch.handle_event(
        "learner_1",
        {"event_type": "speech_complete", "generation_token": s8["generation_token"]},
    )
    assert ode_start["current_unit_id"] == "ode_to_joy_c_major_rh:p1"
    assert ode_start["state"] == LessonState.DEMONSTRATE.value


def test_mistake_in_segment_repeats_same_segment_until_clean(tmp_path: Path) -> None:
    """If the learner makes a mistake during a segment, Emma repeats that segment instead of advancing until clean."""
    orch, _, _ = _setup(tmp_path)
    orch.start_lesson("learner_1", start_step_id="step_single_note")
    _to_play(orch)
    # Play C4, wrong E4, corrected D4, E4, G4
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60})
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64})
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 62})
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64})
    rev_err = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67})
    assert rev_err["state"] == LessonState.REVIEW.value
    assert rev_err["pending_auto_action"] == "continue_guided"
    # Review MUST specify WHERE the mistake happened (note 2, Re, played Mi)!
    cap = rev_err["decision"]["directive"]["caption_text"]
    assert "note 2" in cap.lower() and "re" in cap.lower() and "mi" in cap.lower()
    details = rev_err["last_guided_metrics"]["mistake_details"]
    assert len(details) == 1 and details[0]["note_number"] == 2 and details[0]["expected_name"] == "Re"

    # After review speech finishes, Emma stays on step_single_note (does NOT advance!)
    retry = orch.handle_event(
        "learner_1",
        {"event_type": "speech_complete", "generation_token": rev_err["generation_token"]},
    )
    assert retry["current_unit_id"] == "step_single_note"
    assert retry["state"] == LessonState.GUIDED_PLAY.value

    # Now play cleanly WITH a hardware key-bounce (35ms repeat of C4) and dual-channel echo of D4 -> STILL 100% clean!
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60, "channel": 0, "host_monotonic_s": 10.000})
    bounce = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 60, "channel": 0, "host_monotonic_s": 10.035})
    assert bounce["ignored"] is True and bounce["ignore_reason"] == "hardware_bounce_or_layer_echo"
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 62, "channel": 0, "host_monotonic_s": 10.400})
    dual = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 62, "channel": 1, "host_monotonic_s": 10.405})
    assert dual["ignored"] is True and dual["ignore_reason"] == "hardware_bounce_or_layer_echo"
    orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 64, "channel": 0, "host_monotonic_s": 10.800})
    rev_clean = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": 67, "channel": 0, "host_monotonic_s": 11.200})
    assert rev_clean["last_guided_metrics"]["wrong_attempts_count"] == 0
    assert rev_clean["pending_auto_action"] == "next_unit"


