"""Automated acceptance & regression tests for MusicMentor Teacher Upgrade Phase 3 (Spec v1.0 §9, §11, §14, §15)."""

from __future__ import annotations

from pathlib import Path

from app.content import load_default_piece
from app.lesson_v1 import build_lesson_micro_pieces
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import HintLevel, LessonState, TeacherOrchestrator, parse_english_voice_command


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _setup(tmp_path: Path) -> tuple[TeacherOrchestrator, FakeClock]:
    clk = FakeClock()
    store = ProfileStoreV1(tmp_path / "phase3.sqlite3", local_date_fn=lambda: "2026-12-16")
    store.rename_profile("learner_1", "Alex")
    pieces = {p.id: p for p in [load_default_piece(), *build_lesson_micro_pieces()]}
    orch = TeacherOrchestrator(pieces_by_id=pieces, profile_store=store, clock=clk)
    return orch, clk


def _advance_to_play(orch: TeacherOrchestrator, profile_id: str = "learner_1") -> dict:
    s = orch.get_state(profile_id)
    if s["state"] == LessonState.GREETING.value:
        s = orch.handle_event(profile_id, {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    if s["state"] == LessonState.DEMONSTRATE.value:
        s = orch.handle_event(profile_id, {"event_type": "demo_complete", "generation_token": s["generation_token"]})
    return s


def test_all_ten_english_voice_commands_parse_and_ambiguity_clarifies() -> None:
    """§11: All 10 documented English voice commands parse deterministically; ambiguous phrases clarify safely."""
    expected = [
        ("Play it again", "repeat_demo"),
        ("Slower please", "slower_demo"),
        ("I don't understand", "explain_again"),
        ("Let me try alone", "start_independent"),
        ("Which finger?", "ask_finger"),
        ("Give me a moment", "extend_hesitation"),
        ("This is too easy", "increase_challenge"),
        ("That's enough for today", "stop"),
        ("Pause", "pause"),
        ("Resume", "resume"),
    ]
    for phrase, action in expected:
        res = parse_english_voice_command(phrase)
        assert res.status == "matched", f"Failed on {phrase!r}: {res}"
        assert res.action == action

    # Conflicting two commands -> ambiguous, never guesses destructively
    conflict = parse_english_voice_command("play it again or stop the lesson")
    assert conflict.status == "ambiguous"
    assert conflict.action is None
    assert conflict.clarification_text is not None

    # Unclear single word -> asks calmly
    vague = parse_english_voice_command("slow")
    assert vague.status == "ambiguous"
    assert vague.action is None
    assert vague.clarification_text is not None


def test_voice_commands_blocked_during_teacher_speech_and_demo(tmp_path: Path) -> None:
    """§11 & §14: Teacher TTS / demonstration NEVER triggers voice commands (acoustic feedback guard)."""
    orch, _ = _setup(tmp_path)
    s = orch.start_lesson("learner_1", start_step_id="step_short_seq")
    assert s["state"] == LessonState.GREETING.value

    # During GREETING (teacher speaking) -> voice command strictly ignored!
    blocked1 = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "That's enough for today"})
    assert blocked1["ignored"] is True
    assert blocked1["ignore_reason"] == "voice_blocked_during_teacher_audio"
    assert orch.get_state("learner_1")["state"] == LessonState.GREETING.value

    # During DEMONSTRATE -> voice command strictly ignored!
    s = orch.handle_event("learner_1", {"event_type": "speech_complete", "generation_token": s["generation_token"]})
    assert s["state"] == LessonState.DEMONSTRATE.value
    blocked2 = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Pause"})
    assert blocked2["ignored"] is True
    assert orch.get_state("learner_1")["state"] == LessonState.DEMONSTRATE.value

    # Even in GUIDED_PLAY, explicit during_teacher_speech=True flag blocks acoustic feedback!
    s = _advance_to_play(orch)
    assert s["state"] == LessonState.GUIDED_PLAY.value
    blocked3 = orch.handle_event(
        "learner_1",
        {"event_type": "voice_command", "transcript": "Stop", "during_teacher_speech": True},
    )
    assert blocked3["ignored"] is True
    assert orch.get_state("learner_1")["state"] == LessonState.GUIDED_PLAY.value


def test_voice_commands_execute_full_actions_with_button_equivalents(tmp_path: Path) -> None:
    """§11: Voice commands execute identical handlers as UI buttons, including finger check, challenge, pause/resume, and H0 protection."""
    orch, clk = _setup(tmp_path)
    orch.start_lesson("learner_1", start_step_id="step_short_seq")
    s = _advance_to_play(orch)
    assert s["hint_level"] == HintLevel.H3.value

    # "Which finger?" -> suggests finger strictly as instruction, never claims observation
    f_state = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Which finger?"})
    cap = f_state["decision"]["directive"]["caption_text"].lower()
    assert "finger 3" in cap
    assert "i see" not in cap and "saw your finger" not in cap

    # "Give me a moment" -> extends hesitation grace past 8s without nagging
    orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Give me a moment"})
    clk.advance(10.0)
    h_state = orch.handle_event("learner_1", {"event_type": "hesitation_tick"})
    assert h_state["decision"]["utterance_intent"] != "hesitation"

    # "I don't understand" -> calm alternative explanation + slow demo
    exp = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "I don't understand"})
    assert exp["state"] == LessonState.DEMONSTRATE.value
    assert exp["decision"]["action"] == "explain_again_and_slow_demo"
    s = _advance_to_play(orch)

    # "This is too easy" -> reduces hints H3 -> H2 -> H1 -> independent check!
    ch1 = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "This is too easy"})
    assert ch1["hint_level"] == HintLevel.H2.value
    ch2 = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "This is too easy"})
    assert ch2["hint_level"] == HintLevel.H1.value

    # "Pause" and "Resume" work seamlessly via voice!
    p_st = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Pause"})
    assert p_st["state"] == LessonState.PAUSED.value
    r_st = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Resume"})
    assert r_st["state"] == LessonState.GUIDED_PLAY.value

    # "Let me try alone" -> INDEPENDENT_CHECK (H0), where "Which finger?" MUST NOT leak fingering!
    ind = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Let me try alone"})
    assert ind["state"] == LessonState.INDEPENDENT_CHECK.value
    assert ind["decision"]["hint_level"] == HintLevel.H0.value
    blocked_finger = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "Which finger?"})
    assert blocked_finger["decision"]["action"] == "finger_hint_blocked_independent"
    assert "finger 3" not in blocked_finger["decision"]["directive"]["caption_text"].lower()

    # "That's enough for today" -> clean stop + summary
    end = orch.handle_event("learner_1", {"event_type": "voice_command", "transcript": "That's enough for today"})
    assert end["state"] == LessonState.END.value
    assert end["active"] is False


def test_gradual_rhythm_pulse_and_strict_duration_evidence_honesty(tmp_path: Path) -> None:
    """§9 & T17: Gradual 4-beat pulse warm-up uses 0.25-beat tolerance, never claims timing mastery from untimed/pulse play, and marks missing note-off unavailable."""
    orch, clk = _setup(tmp_path)
    orch.start_lesson("learner_1", start_step_id="step_full_rhythm")
    _advance_to_play(orch)

    # Start gradual rhythm stage 1: key-based 4-beat steady pulse at 0.75x (60 BPM = 1.0s/beat)
    pulse_intro = orch.handle_event("learner_1", {"event_type": "start_rhythm_pulse"})
    assert pulse_intro["rhythm_stage"] == "pulse_warmup"
    assert pulse_intro["timing_mastery_claimed"] is False

    # Steady 1.0s taps (0.0, 1.02, 2.01, 3.03) -> within 0.25 beat tolerance -> advances to slow_phrase!
    for t_s in (0.0, 1.02, 2.01, 3.03):
        st = orch.handle_event("learner_1", {"event_type": "pulse_tap", "onset_s": t_s})
    assert st["state"] == LessonState.REVIEW.value
    assert st["rhythm_stage"] == "slow_phrase"
    ev = st["last_pulse_evidence"]
    assert ev["within_tolerance"] is True
    assert ev["tolerance_beats"] == 0.25
    assert ev["timing_mastery_claimed"] is False

    # T17 check: untimed guided play with note_duration_s omitted -> duration_available=False, note_hold_metric_status='unavailable'
    orch.start_lesson("learner_1", start_step_id="step_single_note")
    _advance_to_play(orch)
    for p in (60, 62, 64, 67):
        st = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p})
    assert st["last_guided_metrics"]["duration_available"] is False
    assert st["last_guided_metrics"]["note_hold_metric_status"] == "unavailable"
    assert st["timing_mastery_claimed"] is False

    # When reliable note_duration_s IS provided on all notes -> duration_available=True
    orch.handle_event("learner_1", {"event_type": "continue_guided"})
    for p in (60, 62, 64, 67):
        st = orch.handle_event("learner_1", {"event_type": "note_on", "pitch": p, "duration_s": 0.45})
    assert st["last_guided_metrics"]["duration_available"] is True
    assert st["last_guided_metrics"]["note_hold_metric_status"] == "measured"
