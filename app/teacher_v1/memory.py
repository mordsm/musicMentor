"""Phase 2 Learner Memory Planner & Crash-Safe Checkpoint Restoration (§10)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1.models import HintLevel


@dataclass(frozen=True)
class LessonPlan:
    profile_id: str
    is_returning: bool
    has_resumable_checkpoint: bool
    checkpoint_unit_id: str | None
    checkpoint_hint_level: str | None
    primary_reason: str  # checkpoint_resume | retention_review | unresolved_difficulty | next_curriculum_goal | first_lesson
    planned_units: tuple[str, ...]
    recommended_start_unit: str
    review_unit_id: str | None
    next_new_unit_id: str | None
    initial_hint_level: HintLevel
    last_goal_label: str | None
    plan_summary_en: str
    teacher_name: str
    preferred_tempo_scale: float
    lesson_length_min: int
    energy_mode: str = "calm"
    communication_style: str = "balanced"
    zero_waste_trimmed: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_id": self.profile_id,
            "is_returning": self.is_returning,
            "has_resumable_checkpoint": self.has_resumable_checkpoint,
            "checkpoint_unit_id": self.checkpoint_unit_id,
            "checkpoint_hint_level": self.checkpoint_hint_level,
            "primary_reason": self.primary_reason,
            "planned_units": list(self.planned_units),
            "recommended_start_unit": self.recommended_start_unit,
            "review_unit_id": self.review_unit_id,
            "next_new_unit_id": self.next_new_unit_id,
            "initial_hint_level": self.initial_hint_level.value,
            "last_goal_label": self.last_goal_label,
            "plan_summary_en": self.plan_summary_en,
            "teacher_name": self.teacher_name,
            "preferred_tempo_scale": self.preferred_tempo_scale,
            "lesson_length_min": self.lesson_length_min,
            "energy_mode": self.energy_mode,
            "communication_style": self.communication_style,
            "zero_waste_trimmed": self.zero_waste_trimmed,
        }


def _safe_hint(value: str | None, fallback: HintLevel = HintLevel.H3) -> HintLevel:
    if not value:
        return fallback
    try:
        return HintLevel(str(value).upper())
    except ValueError:
        return fallback


def plan_next_lesson(
    store: ProfileStoreV1,
    profile_id: str,
    all_unit_ids: Sequence[str],
    unit_labels: dict[str, str],
) -> LessonPlan:
    """Build a deterministic, strictly profile-isolated lesson plan (§10).

    Priority:
    1. Active crash/interrupted checkpoint (offered cleanly for resume without replaying stale cues).
    2. Due retention review (local-date consistent; learner may skip review).
    3. Previous unresolved difficulty (highest transition error aggregate or needs_review skill).
    4. One achievable next new curriculum goal across all 8 stages.
    """
    units = tuple(all_unit_ids)
    if not units:
        raise ValueError("all_unit_ids must not be empty")
    unit_set = set(units)

    profile = store.get_profile(profile_id)
    memory = store.get_teacher_memory(profile_id)
    prefs = memory["preferences"]
    latest_session = memory["latest_session"]
    skill_evidence = memory["skill_evidence"]
    error_aggregates = memory["error_aggregates"]

    mastered_skills: dict[str, str] = dict(profile.get("mastered_skills") or {})
    attempts = profile.get("attempts") or []
    is_returning = bool(attempts or latest_session or skill_evidence)

    # Map segment/step_id -> latest skill_evidence row
    ev_by_unit: dict[str, dict[str, object]] = {}
    for row in skill_evidence:
        seg_id = str(row.get("segment_id") or "")
        if seg_id in unit_set and seg_id not in ev_by_unit:
            ev_by_unit[seg_id] = row

    def _is_verified_mastered(uid: str) -> bool:
        if mastered_skills.get(uid) in {"mastered", "retained"}:
            return True
        ev = ev_by_unit.get(uid)
        return bool(ev and str(ev.get("mastery_status")) in {"independent", "retained"})

    # Compute next achievable unmastered unit
    next_new_unit: str = units[0]
    for uid in units:
        if not _is_verified_mastered(uid):
            next_new_unit = uid
            break
    else:
        next_new_unit = units[-1]

    # Check active crash/interrupted checkpoint
    has_checkpoint = False
    cp_unit: str | None = None
    cp_hint: str | None = None
    if latest_session and latest_session.get("is_active") and isinstance(latest_session.get("checkpoint"), dict):
        cp = latest_session["checkpoint"]
        candidate_unit = str(cp.get("unit_id") or "")
        if candidate_unit in unit_set:
            has_checkpoint = True
            cp_unit = candidate_unit
            cp_hint = str(cp.get("hint_level") or prefs.get("hint_preference") or "H3")

    # Priority 2: Due retention review
    due_review_unit: str | None = None
    if profile.get("retention_due"):
        for cand in profile.get("retention_due_skills") or []:
            if str(cand) in unit_set:
                due_review_unit = str(cand)
                break
        if due_review_unit is None:
            for uid in units:
                if mastered_skills.get(uid) in {"mastered", "retained"}:
                    due_review_unit = uid
                    break

    # Priority 3: Previous unresolved difficulty (error aggregate or unresolved skill)
    unresolved_unit: str | None = None
    if latest_session and latest_session.get("unresolved_skill_id") in unit_set:
        cand = str(latest_session["unresolved_skill_id"])
        if not _is_verified_mastered(cand):
            unresolved_unit = cand
    if unresolved_unit is None:
        for err in error_aggregates:
            seg_id = str(err.get("segment_id") or "")
            if seg_id in unit_set and int(err.get("error_count", 0)) >= 2 and not _is_verified_mastered(seg_id):
                unresolved_unit = seg_id
                break
    if unresolved_unit is None:
        for row in skill_evidence:
            seg_id = str(row.get("segment_id") or "")
            if seg_id in unit_set and str(row.get("mastery_status")) == "needs_review":
                unresolved_unit = seg_id
                break

    # Determine starting HintLevel from learner history (§9)
    mastered_count = sum(1 for uid in units if _is_verified_mastered(uid))
    pref_hint = _safe_hint(str(prefs.get("hint_preference") or "H3"), HintLevel.H3)

    def _hint_for_unit(uid: str, *, is_review: bool = False) -> HintLevel:
        if is_review:
            return HintLevel.H1
        ev = ev_by_unit.get(uid)
        if ev and ev.get("last_hint_level"):
            h = _safe_hint(str(ev["last_hint_level"]), pref_hint)
            return h if h != HintLevel.H0 else HintLevel.H1
        if mastered_count >= 2 and pref_hint == HintLevel.H3:
            return HintLevel.H2
        return pref_hint

    # Build ordered planned sequence + primary reason
    review_unit_id: str | None = None
    if has_checkpoint and cp_unit is not None:
        primary_reason = "checkpoint_resume"
        start_unit = cp_unit
        initial_hint = _safe_hint(cp_hint, _hint_for_unit(cp_unit))
        start_idx = units.index(cp_unit)
        planned = units[start_idx:]
        label = unit_labels.get(cp_unit, cp_unit)
        summary = f"Pick up where we left off on {label}."
    elif due_review_unit is not None:
        primary_reason = "retention_review"
        review_unit_id = due_review_unit
        start_unit = due_review_unit
        initial_hint = _hint_for_unit(due_review_unit, is_review=True)
        tail = tuple(u for u in units[units.index(next_new_unit) :] if u != due_review_unit)
        planned = (due_review_unit,) + tail
        rev_label = unit_labels.get(due_review_unit, due_review_unit)
        new_label = unit_labels.get(next_new_unit, next_new_unit)
        summary = (
            f"Start with a quick review of {rev_label}, then move on to {new_label}."
            if due_review_unit != next_new_unit
            else f"Start with a quick retention check of {rev_label}."
        )
    elif unresolved_unit is not None:
        primary_reason = "unresolved_difficulty"
        review_unit_id = unresolved_unit
        start_unit = unresolved_unit
        initial_hint = _hint_for_unit(unresolved_unit)
        tail = tuple(u for u in units[units.index(next_new_unit) :] if u != unresolved_unit)
        planned = (unresolved_unit,) + tail
        unres_label = unit_labels.get(unresolved_unit, unresolved_unit)
        summary = f"Revisit {unres_label} where a transition needed extra focus, then continue forward."
    elif is_returning:
        primary_reason = "next_curriculum_goal"
        if latest_session and latest_session.get("next_goal_unit_id") in unit_set:
            start_unit = str(latest_session["next_goal_unit_id"])
        else:
            start_unit = next_new_unit
        initial_hint = _hint_for_unit(start_unit)
        planned = units[units.index(start_unit) :]
        summary = f"Today's goal is {unit_labels.get(start_unit, start_unit)}."
    else:
        primary_reason = "first_lesson"
        start_unit = str(profile.get("current_step_id") or units[0])
        if start_unit not in unit_set:
            start_unit = units[0]
        initial_hint = pref_hint
        planned = units[units.index(start_unit) :]
        summary = f"Start calmly with {unit_labels.get(start_unit, start_unit)}."

    last_goal_label: str | None = None
    if latest_session:
        last_uid = latest_session.get("unresolved_skill_id") or (
            latest_session["completed_units"][-1] if latest_session.get("completed_units") else None
        )
        if last_uid and str(last_uid) in unit_labels:
            last_goal_label = unit_labels[str(last_uid)]
    if last_goal_label is None and due_review_unit:
        last_goal_label = unit_labels.get(due_review_unit)

    energy_mode = str(prefs.get("energy_mode") or "calm")
    comm_style = str(prefs.get("communication_style") or "balanced")
    zero_waste_trimmed = False

    # Zero-waste short-session optimization: skip already mastered filler units
    # and cap the active plan to at most 2 highest-impact goals so a 5-min session counts!
    if energy_mode == "short" and len(planned) > 2:
        unmastered_tail = tuple(u for u in planned[1:] if not _is_verified_mastered(u))
        focused_second = unmastered_tail[:1] if unmastered_tail else planned[1:2]
        planned = (planned[0],) + focused_second
        zero_waste_trimmed = True
        summary = f"Short 5-minute focus: {unit_labels.get(planned[0], planned[0])} (zero-waste plan)."

    return LessonPlan(
        profile_id=profile_id,
        is_returning=is_returning,
        has_resumable_checkpoint=has_checkpoint,
        checkpoint_unit_id=cp_unit,
        checkpoint_hint_level=cp_hint,
        primary_reason=primary_reason,
        planned_units=planned,
        recommended_start_unit=start_unit,
        review_unit_id=review_unit_id,
        next_new_unit_id=next_new_unit,
        initial_hint_level=initial_hint,
        last_goal_label=last_goal_label,
        plan_summary_en=summary,
        teacher_name=str(prefs.get("teacher_name") or "Emma"),
        preferred_tempo_scale=float(prefs.get("preferred_tempo_scale") or 1.0),
        lesson_length_min=5 if energy_mode == "short" else int(prefs.get("lesson_length_min") or 12),
        energy_mode=energy_mode,
        communication_style=comm_style,
        zero_waste_trimmed=zero_waste_trimmed,
    )
