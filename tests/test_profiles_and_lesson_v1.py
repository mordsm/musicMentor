"""Unit and persistence tests for Phase D: 2 isolated profiles, diagnosis, lesson ladder, retention."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.content import load_default_piece
from app.lesson_v1 import (
    DIAGNOSIS_MAX_SECONDS,
    build_first_lesson_steps,
    build_lesson_micro_pieces,
    evaluate_diagnosis_v1,
    evaluate_retention_v1,
)
from app.practice_v1 import PerformedNote
from app.profiles_v1 import ProfileStoreV1


def test_two_profiles_persist_across_reopen_and_stay_strictly_isolated(tmp_path: Path) -> None:
    db_file = tmp_path / "profiles.sqlite3"
    store = ProfileStoreV1(db_file)

    profiles = store.list_profiles()
    assert [p["profile_id"] for p in profiles] == ["learner_1", "learner_2"]

    # Record progress ONLY on learner_1
    store.rename_profile("learner_1", "משה")
    store.record_attempt(
        "learner_1",
        attempt_id="a1",
        lesson_id="lesson_mary_v1",
        lesson_version=1,
        piece_id="mary_had_a_little_lamb_c_major_rh",
        phrase_id="p1",
        step_id="step_phrase_1",
        mode="wait_for_note",
        effective_mode="wait_for_note",
        active_duration_s=45.0,
        accuracy_ratio="7/7",
        accuracy_percent=100.0,
        meets_90=True,
        hints_used=1,
        enjoyment_rating=5,
        notes_in_scope=[{"spelling": "E4", "pitch": 64, "clef": "treble"}],
    )

    # Single attempt with hints MUST NOT grant 'mastered'!
    p1 = store.get_profile("learner_1")
    assert p1["display_name"] == "משה"
    assert p1["mastered_skills"]["step_phrase_1"] == "practicing"
    assert p1["known_notes"] == [{"spelling": "E4", "pitch": 64, "clef": "treble", "stage": "practicing"}]
    assert len(p1["attempts"]) == 1
    assert p1["attempts"][0]["enjoyment_rating"] == 5

    # learner_2 must remain 100% untouched (strict isolation, zero cross-contamination!)
    p2 = store.get_profile("learner_2")
    assert p2["display_name"] == "לומד 2"
    assert p2["mastered_skills"] == {}
    assert p2["known_notes"] == []
    assert p2["attempts"] == []

    # Reopen store from disk -> persistence verified!
    reopened = ProfileStoreV1(db_file)
    p1_re = reopened.get_profile("learner_1")
    assert p1_re["display_name"] == "משה"
    assert len(p1_re["attempts"]) == 1

    # Independent block pass (0 hints) promotes to 'mastered'
    reopened.record_attempt(
        "learner_1",
        attempt_id="a2",
        lesson_id="lesson_mary_v1",
        lesson_version=1,
        piece_id="mary_had_a_little_lamb_c_major_rh",
        phrase_id="p1",
        step_id="step_phrase_1",
        mode="independent_test",
        effective_mode="independent_test",
        active_duration_s=30.0,
        accuracy_ratio="7/7",
        accuracy_percent=100.0,
        meets_90=True,
        hints_used=0,
        independent_block_passed=True,
        notes_in_scope=[{"spelling": "E4", "pitch": 64, "clef": "treble"}],
    )
    assert reopened.get_profile("learner_1")["mastered_skills"]["step_phrase_1"] == "mastered"

    # Export and isolated reset
    exported = reopened.export_profile("learner_1")
    assert exported["profile"]["id"] == "learner_1"
    assert len(exported["profile"]["attempts"]) == 2

    reopened.record_attempt(
        "learner_2",
        attempt_id="b1",
        lesson_id="lesson_mary_v1",
        lesson_version=1,
        piece_id="mary_had_a_little_lamb_c_major_rh",
        phrase_id="p1",
        step_id="step_phrase_1",
        mode="wait_for_note",
        effective_mode="wait_for_note",
    )
    reopened.reset_profile("learner_1")
    assert reopened.get_profile("learner_1")["attempts"] == []
    assert reopened.get_profile("learner_1")["mastered_skills"] == {}
    # Resetting learner_1 MUST NOT affect learner_2!
    assert len(reopened.get_profile("learner_2")["attempts"]) == 1


def test_short_diagnosis_adaptive_placement_and_skip() -> None:
    assert DIAGNOSIS_MAX_SECONDS == 180

    # Full mastery on Middle C, C-D-E (Treble clef), and short motif -> skip redundant drills & extend range!
    strong = evaluate_diagnosis_v1(
        {
            "diag_middle_c": [60],
            "diag_cde_treble": [60, 62, 64],
            "diag_short_motif": [64, 62, 60, 62],
        },
        duration_s=65.0,
    )
    assert strong["status"] == "completed"
    assert strong["recommended_step"] == "step_phrase_1"
    assert strong["extended_range"] is True
    assert any(n["spelling"] == "G4" and n["clef"] == "treble" for n in strong["observed_notes"])

    # Needs basics -> calm start at step 1
    beginner = evaluate_diagnosis_v1(
        {
            "diag_middle_c": [62],
            "diag_cde_treble": [60, 65, 67],
            "diag_short_motif": [60],
        },
        duration_s=90.0,
    )
    assert beginner["recommended_step"] == "step_single_note"
    assert beginner["extended_range"] is False

    # Skipped -> allowed anytime
    skipped = evaluate_diagnosis_v1(skipped=True)
    assert skipped["status"] == "skipped"
    assert skipped["recommended_step"] == "step_single_note"


def test_next_day_retention_requires_80_percent_zero_hints_no_prior_demo(tmp_path: Path) -> None:
    piece = load_default_piece()
    # Phrase 1 has 7 notes: 6/7 = 85.71% (>= 80%), 5/7 = 71.43% (< 80%)
    clean_pass = evaluate_retention_v1(
        piece,
        phrase_id="p1",
        performed_notes=[PerformedNote(p, i * 0.5) for i, p in enumerate([64, 62, 60, 62, 64, 64, 65])],
        hints_used=0,
        prior_demo_used=False,
    )
    assert clean_pass["passed_80"] is True
    assert clean_pass["clean_retention"] is True
    assert clean_pass["is_personal_failure"] is False

    # Prior demo invalidates clean retention!
    with_demo = evaluate_retention_v1(
        piece,
        phrase_id="p1",
        performed_notes=[PerformedNote(p, i * 0.5) for i, p in enumerate([64, 62, 60, 62, 64, 64, 64])],
        hints_used=0,
        prior_demo_used=True,
    )
    assert with_demo["passed_80"] is True
    assert with_demo["clean_retention"] is False

    # Below 80% is supportive, NOT personal failure
    below_80 = evaluate_retention_v1(
        piece,
        phrase_id="p1",
        performed_notes=[PerformedNote(p, i * 0.5) for i, p in enumerate([64, 62, 60, 62, 64, 67, 67])],
        hints_used=0,
        prior_demo_used=False,
    )
    assert below_80["passed_80"] is False
    assert below_80["clean_retention"] is False
    assert below_80["is_personal_failure"] is False

    # Recording clean retention promotes mastered -> retained and flags next-day retention_due
    store = ProfileStoreV1(tmp_path / "ret.sqlite3")
    store.record_attempt(
        "learner_1",
        attempt_id="prev_day",
        lesson_id="lesson_mary_v1",
        lesson_version=1,
        piece_id=piece.id,
        phrase_id="p1",
        step_id="step_phrase_1",
        mode="independent_test",
        effective_mode="independent_test",
        meets_90=True,
        hints_used=0,
        independent_block_passed=True,
        created_at="2026-12-13T10:00:00+00:00",
    )
    assert store.get_profile("learner_1")["retention_due"] is True

    store.record_retention_result(
        "learner_1",
        retention_id="r1",
        piece_id=piece.id,
        phrase_id="p1",
        accuracy_ratio=str(clean_pass["accuracy_ratio"]),
        accuracy_percent=float(clean_pass["accuracy_percent"]),
        passed_80=True,
        hints_used=0,
        prior_demo_used=False,
        skill_id="step_phrase_1",
        notes_in_scope=[{"spelling": "E4", "pitch": 64, "clef": "treble"}],
    )
    prof = store.get_profile("learner_1")
    assert prof["mastered_skills"]["step_phrase_1"] == "retained"
    assert prof["known_notes"][0]["stage"] == "retained"
    assert len(prof["retention_results"]) == 1


def test_lesson_ladder_and_micro_pieces_all_validate_as_piece_v1() -> None:
    micro = build_lesson_micro_pieces()
    assert len(micro) == 2
    assert all(p.schema_version == 1 and p.meter == (4, 4) for p in micro)
    steps = build_first_lesson_steps()
    assert len(steps) == 8
    assert steps[0].step_id == "step_single_note"
    assert steps[-1].step_id == "step_full_rhythm"
