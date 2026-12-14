"""Unit & simulation tests for V1.3 scoring, tie-breaks, hints, practice modes, and feedback."""

from __future__ import annotations

from fractions import Fraction

import pytest

from app.content import NoteContentEvent, load_default_piece
from app.practice_v1 import (
    DEFAULT_PASS_THRESHOLD,
    HintLedger,
    IndependentTestBlock,
    PerformedNote,
    WaitForNoteSession,
    align_sequences_v1,
    evaluate_practice_attempt,
    evaluate_rhythm_v1,
)


def _target_notes(pitches: list[int]) -> list[NoteContentEvent]:
    names = {60: "C4", 62: "D4", 64: "E4", 65: "F4", 67: "G4", 69: "A4", 71: "B4", 72: "C5"}
    return [
        NoteContentEvent("note", p, names[p], float(i), 1.0)
        for i, p in enumerate(pitches)
    ]


def _played(pitches: list[int], *, step_s: float = 0.5, start_s: float = 0.0) -> list[PerformedNote]:
    return [PerformedNote(pitch=p, onset_s=start_s + i * step_s, duration_s=step_s * 0.8) for i, p in enumerate(pitches)]


def test_v13_spec_scoring_examples_exact_m_over_n_plus_i() -> None:
    target = _target_notes([60, 62, 64, 65, 67, 69, 71, 72, 60, 62])  # N = 10

    # 1 substitution: M=9, I=0 => 9/10 = 90%
    sub_res = align_sequences_v1(target, _played([60, 62, 65, 65, 67, 69, 71, 72, 60, 62]))
    assert sub_res.matches == 9 and sub_res.insertions == 0 and sub_res.substitutions == 1
    assert sub_res.accuracy_exact == Fraction(9, 10)
    assert sub_res.meets_threshold(DEFAULT_PASS_THRESHOLD) is True

    # 1 deletion (missing): M=9, I=0 => 9/10 = 90%
    del_res = align_sequences_v1(target, _played([60, 62, 64, 65, 67, 69, 71, 72, 60]))
    assert del_res.matches == 9 and del_res.deletions == 1 and del_res.insertions == 0
    assert del_res.accuracy_exact == Fraction(9, 10)
    assert del_res.meets_threshold(DEFAULT_PASS_THRESHOLD) is True

    # 1 insertion (extra): M=10, I=1 => 10/11 = 90.91%
    ins_res = align_sequences_v1(target, _played([60, 62, 64, 65, 67, 69, 71, 72, 60, 62, 67]))
    assert ins_res.matches == 10 and ins_res.insertions == 1 and ins_res.deletions == 0
    assert ins_res.accuracy_exact == Fraction(10, 11)
    assert ins_res.accuracy_percent_display == pytest.approx(90.91, abs=0.01)
    assert ins_res.meets_threshold(DEFAULT_PASS_THRESHOLD) is True

    # Empty performed sequence => 0%
    empty_res = align_sequences_v1(target, [])
    assert empty_res.matches == 0 and empty_res.accuracy_exact == Fraction(0, 10)
    assert empty_res.meets_threshold(DEFAULT_PASS_THRESHOLD) is False

    # Empty target rejected
    with pytest.raises(ValueError, match="target sequence cannot be empty"):
        align_sequences_v1([], _played([60]))


def test_no_rounding_before_threshold_comparison() -> None:
    # 999 notes with 100 wrong => 899/1000 = 89.9% (would round to 90% if rounded carelessly!)
    target = _target_notes([60] * 1000)
    played_pitches = [60] * 899 + [62] * 101
    res = align_sequences_v1(target, _played(played_pitches))
    assert res.accuracy_exact == Fraction(899, 1000)
    assert res.meets_threshold(Fraction(9, 10)) is False


def test_deterministic_tie_break_prefers_more_matches_and_repeated_notes() -> None:
    # Target [E, E, E], played [E, E] => must match 2, delete 1 (deterministic)
    res_rep = align_sequences_v1(_target_notes([64, 64, 64]), _played([64, 64]))
    assert res_rep.matches == 2 and res_rep.deletions == 1 and res_rep.insertions == 0

    # Tie-break prefers more matches over substitution when edit cost is equal:
    # Target [C, D], played [C, E, D] -> cost=1, matches=2 (insert E) rather than lower matches
    res_tie = align_sequences_v1(_target_notes([60, 62]), _played([60, 64, 62]))
    assert res_tie.matches == 2 and res_tie.insertions == 1


def test_free_tempo_invariance_gives_identical_pitch_score_without_rhythm_penalty() -> None:
    piece = load_default_piece()
    # Phrase 1: E4 D4 C4 D4 E4 E4 E4
    pitches = [64, 62, 60, 62, 64, 64, 64]
    fast = [PerformedNote(p, onset_s=i * 0.3) for i, p in enumerate(pitches)]
    slow_irregular = [PerformedNote(p, onset_s=t) for p, t in zip(pitches, [0.0, 2.5, 4.1, 8.0, 9.2, 13.7, 15.0])]

    r_fast = evaluate_practice_attempt(piece, mode="independent_test", phrase_id="p1", performed_notes=fast)
    r_slow = evaluate_practice_attempt(piece, mode="independent_test", phrase_id="p1", performed_notes=slow_irregular)
    assert r_fast["alignment"]["accuracy_ratio"] == "7/7"
    assert r_slow["alignment"]["accuracy_ratio"] == "7/7"
    assert r_fast["rhythm"] is None
    assert r_slow["rhythm"] is None


def test_rhythm_mode_beat_relative_tolerance_and_latency_calibration() -> None:
    # 60 BPM => 1 beat = 1.0s => 0.25 beat tolerance = 250ms
    # 100 BPM => 1 beat = 0.6s => 0.25 beat tolerance = 150ms
    target = _target_notes([64, 62, 60, 62])  # beats 0, 1, 2, 3

    # Played 200ms late on every note relative to beat grid:
    # At 60 BPM (tol 250ms) => ALL on beat; at 100 BPM (tol 150ms) => ALL off beat!
    played_60 = [PerformedNote(p, onset_s=10.0 + i * 1.0 + 0.20) for i, p in enumerate([64, 62, 60, 62])]
    align_60 = align_sequences_v1(target, played_60)
    r60 = evaluate_rhythm_v1(align_60, tempo_bpm=60, count_in_end_s=10.0, tolerance_beats=0.25)
    assert r60.on_beat_notes == 4

    played_100 = [PerformedNote(p, onset_s=10.0 + i * 0.6 + 0.20) for i, p in enumerate([64, 62, 60, 62])]
    align_100 = align_sequences_v1(target, played_100)
    r100 = evaluate_rhythm_v1(align_100, tempo_bpm=100, count_in_end_s=10.0, tolerance_beats=0.25)
    assert r100.on_beat_notes == 0

    # Fixed latency calibration offset (0.20s) corrects constant bias but preserves jitter
    played_jitter = [
        PerformedNote(64, onset_s=10.0 + 0.0 * 0.6 + 0.20),
        PerformedNote(62, onset_s=10.0 + 1.0 * 0.6 + 0.26),
        PerformedNote(60, onset_s=10.0 + 2.0 * 0.6 + 0.14),
        PerformedNote(62, onset_s=10.0 + 3.0 * 0.6 + 0.20),
    ]
    r_cal = evaluate_rhythm_v1(
        align_sequences_v1(target, played_jitter),
        tempo_bpm=100,
        count_in_end_s=10.0,
        tolerance_beats=0.25,
        latency_offset_s=0.20,
    )
    assert r_cal.on_beat_notes == 4
    assert r_cal.jitter_std_beats > 0.0  # Jitter is NEVER hidden by offset calibration


def test_hint_ledger_weights_and_multimodal_single_count() -> None:
    ledger = HintLedger()
    ledger.record_request(["show_note_name", "highlight_key_or_note"], note_index=0)  # multi-modal = 1
    assert ledger.total_hints == 1
    ledger.record_request("show_note_name", note_index=0)  # repeated request = +1
    assert ledger.total_hints == 2
    ledger.record_request("replay_note_or_phrase")
    ledger.record_request("extra_full_demo")
    assert ledger.total_hints == 4


def test_wait_for_note_session_logs_wrong_attempts_and_handles_disconnect() -> None:
    target = _target_notes([64, 62, 60])
    session = WaitForNoteSession(target)

    # Wrong note is logged and does NOT advance cursor
    r1 = session.on_note_on(65, 1.0)
    assert r1["status"] == "wrong" and r1["advanced"] is False and session.cursor == 0
    assert len(session.wrong_attempts) == 1
    assert "פה 4" in r1["feedback"]["headline"] and "מי 4" in r1["feedback"]["headline"]

    # Correct notes advance
    assert session.on_note_on(64, 2.0)["advanced"] is True
    assert session.on_note_on(62, 3.0)["advanced"] is True
    final = session.on_note_on(60, 4.0)
    assert final["completed"] is True
    summary = final["summary"]
    # 3 matched / (3 target + 1 logged wrong attempt) = 3/4 = 75% (wrong attempt NOT hidden!)
    assert summary["accuracy_ratio"] == "3/4"
    assert summary["wrong_attempts_count"] == 1
    assert summary["rhythm"] is None

    # Disconnect invalidates an active session
    s2 = WaitForNoteSession(target)
    s2.on_note_on(64, 1.0)
    disc = s2.on_disconnect()
    assert disc["status"] == "invalid_disconnected"
    assert s2.summary()["invalidated_by_disconnect"] is True
    assert s2.summary()["guided_passed"] is False


def test_independent_test_block_2_of_2_and_2_of_3_and_hint_conversion() -> None:
    target = _target_notes([60] * 10)
    pass_align = align_sequences_v1(target, _played([60] * 10))
    fail_align = align_sequences_v1(target, _played([60] * 8 + [62, 62]))  # 80%

    # 2/2 pass with 0 hints -> INDEPENDENT_PASSED
    b1 = IndependentTestBlock("mary", "p1")
    assert b1.record_attempt(pass_align, hints_used=0)["block_status"] == "IN_PROGRESS"
    assert b1.record_attempt(pass_align, hints_used=0)["block_status"] == "INDEPENDENT_PASSED"

    # 0/2 pass -> RETURN_TO_PRACTICE (no 3rd try!)
    b2 = IndependentTestBlock("mary", "p1")
    b2.record_attempt(fail_align, hints_used=0)
    assert b2.record_attempt(fail_align, hints_used=0)["block_status"] == "RETURN_TO_PRACTICE"

    # 1/2 pass -> ALLOW_THIRD_TRY -> try 3 pass -> INDEPENDENT_PASSED
    b3 = IndependentTestBlock("mary", "p1")
    b3.record_attempt(pass_align, hints_used=0)
    assert b3.record_attempt(fail_align, hints_used=0)["block_status"] == "ALLOW_THIRD_TRY"
    assert b3.record_attempt(pass_align, hints_used=0)["block_status"] == "INDEPENDENT_PASSED"

    # Hint turns independent try into guided (does NOT count as independent pass)
    b4 = IndependentTestBlock("mary", "p1")
    out_hint = b4.record_attempt(pass_align, hints_used=1)
    assert out_hint["converted_to_guided"] is True
    assert out_hint["independent_passes"] == 0

    # Disconnect does not consume a try
    b5 = IndependentTestBlock("mary", "p1")
    b5.record_attempt(pass_align, hints_used=0)
    out_disc = b5.record_attempt(fail_align, hints_used=0, disconnected=True)
    assert out_disc["attempt_outcome"] == "INVALID_DISCONNECTED"
    assert out_disc["valid_tries"] == 1

    # Demo intervention resets block
    b5.on_demo_or_coaching_intervened()
    assert b5.status == "RESET_BY_INTERVENTION"
    assert len(b5.tries) == 0


def test_free_practice_and_disconnect_via_evaluate_practice_attempt() -> None:
    piece = load_default_piece()
    free = evaluate_practice_attempt(piece, mode="free_practice", phrase_id="p1", performed_notes=_played([60, 67]))
    assert free["scored"] is False
    assert free["alignment"] is None

    disc = evaluate_practice_attempt(
        piece,
        mode="independent_test",
        phrase_id="p1",
        performed_notes=_played([64, 62]),
        disconnected=True,
    )
    assert disc["scored"] is False
    assert disc["disconnected"] is True
    assert disc["feedback"]["focus_type"] == "disconnected"
