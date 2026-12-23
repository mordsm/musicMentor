"""Authoritative Private Lesson state machine orchestrator (§5, §6, §7, §8)."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
import uuid
from typing import Any, Callable

from app.content import PieceV1, SegmentRef, slice_piece_events, slice_segment_notes
from app.content.schema import NoteContentEvent
from app.lesson_v1 import build_first_lesson_steps, build_lesson_micro_pieces
from app.practice_v1 import IndependentTestBlock, PerformedNote, align_sequences_v1
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1.adaptation import SessionPaceTracker, normalize_communication_style, normalize_energy_mode
from app.teacher_v1.dialogue import DialogueGenerator, describe_melodic_contour, friendly_pitch_name
from app.teacher_v1.memory import LessonPlan, plan_next_lesson
from app.teacher_v1.models import (
    AudioDirective,
    Decision,
    GuidedAttemptMetrics,
    HintLevel,
    LessonState,
    Observation,
    TeacherConfig,
)
from app.teacher_v1.policy import ActiveGuidedAttempt, evaluate_hesitation, process_guided_note
from app.teacher_v1.voice import parse_english_voice_command

_ENGLISH_UNIT_LABELS: dict[str, str] = {
    "step_single_note": "the first four notes: middle Do, Re, Mi, and Sol",
    "step_short_seq": "the four-note opening motif",
    "step_phrase_1": "the first phrase of Mary Had a Little Lamb",
    "step_phrase_2": "the second phrase with Sol",
    "step_phrase_3": "the third phrase with four steady Mi notes",
    "step_phrase_4": "the closing phrase back to middle Do",
    "step_full_no_tempo": "the complete melody at your own pace",
    "step_full_rhythm": "the complete melody with a steady beat",
}

_PIECE_ENGLISH_TITLES: dict[str, str] = {
    "mary_had_a_little_lamb_c_major_rh": "Mary Had a Little Lamb",
    "ode_to_joy_c_major_rh": "Ode to Joy",
    "yonatan_hakatan_c_major_rh": "Yonatan HaKatan",
    "twinkle_twinkle_c_major_rh": "Twinkle Twinkle Little Star",
    "jingle_bells_c_major_rh": "Jingle Bells",
    "london_bridge_c_major_rh": "London Bridge",
    "when_the_saints_c_major_rh": "When the Saints Go Marching In",
    "oh_susanna_c_major_rh": "Oh! Susanna",
    "aura_lee_c_major_rh": "Aura Lee",
    "old_macdonald_c_major_rh": "Old MacDonald",
    "row_your_boat_c_major_rh": "Row, Row, Row Your Boat",
    "go_tell_aunt_rhody_c_major_rh": "Go Tell Aunt Rhody",
    "new_world_symphony_c_major_rh": "New World Symphony",
    "vivaldi_spring_c_major_rh": "Vivaldi's Spring",
    "uga_uga_c_major_rh": "Uga Uga",
    "camptown_races_c_major_rh": "Camptown Races",
    "tech_01_finger_independence_rh": "Lesson 1: Five-Finger Independence",
    "tech_02_c_major_scale_thumb_under_rh": "Lesson 2: C Major Scale and Thumb-Under",
    "tech_03_reaching_la_stretch_shift_rh": "Lesson 3: Reaching La with Hand Shift",
    "tech_04_chords_c_f_g_am_rh": "Lesson 4: Broken Chords C, Am, F, and G",
    "tech_05_rhythm_durations_rests_rh": "Lesson 5: Rhythm, Eighth Notes, and Rests",
    "tech_06_intervals_and_f_sharp_rh": "Lesson 6: Intervals and First Black Key F Sharp",
}

_PIECE_PROGRESSION: tuple[str, ...] = (
    "mary_had_a_little_lamb_c_major_rh",
    "ode_to_joy_c_major_rh",
    "yonatan_hakatan_c_major_rh",
    "twinkle_twinkle_c_major_rh",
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
    "tech_01_finger_independence_rh",
    "tech_02_c_major_scale_thumb_under_rh",
    "tech_03_reaching_la_stretch_shift_rh",
    "tech_04_chords_c_f_g_am_rh",
    "tech_05_rhythm_durations_rests_rh",
    "tech_06_intervals_and_f_sharp_rh",
)


@dataclass
class LessonSession:
    """Authoritative in-memory session state for one learner profile."""

    session_id: str
    profile_id: str
    learner_name: str
    state: LessonState = LessonState.IDLE
    previous_state_before_interrupt: LessonState | None = None
    generation_token: int = 0
    unit_ids: tuple[str, ...] = ("step_single_note", "step_short_seq")
    unit_index: int = 0
    hint_level: HintLevel = HintLevel.H3
    active_segment: SegmentRef | None = None
    parent_segment_before_targeted: SegmentRef | None = None
    active_attempt: ActiveGuidedAttempt | None = None
    independent_notes: list[PerformedNote] = field(default_factory=list)
    independent_block: IndependentTestBlock | None = None
    targeted_cycles_used: int = 0
    targeted_clean_successes: int = 0
    fingers_explained: bool = False
    completed_units: list[str] = field(default_factory=list)
    skipped_units: list[str] = field(default_factory=list)
    last_guided_metrics: dict[str, object] | None = None
    last_independent_result: dict[str, object] | None = None
    last_decision: Decision | None = None
    last_activity_s: float = 0.0
    started_at_s: float = 0.0
    observations: list[dict[str, object]] = field(default_factory=list)
    dialogue_log: list[str] = field(default_factory=list)
    checkpoint: dict[str, object] | None = None
    plan_reason: str = "first_lesson"
    review_unit_id: str | None = None
    unresolved_skill_id: str | None = None
    pre_intervention_first_pass: float | None = None
    last_voice_parse: dict[str, object] | None = None
    rhythm_stage: str | None = None  # None | "pulse_warmup" | "slow_phrase" | "full_tempo"
    pulse_tap_times_s: list[float] = field(default_factory=list)
    last_pulse_evidence: dict[str, object] | None = None
    pace: SessionPaceTracker = field(default_factory=SessionPaceTracker)
    target_session_minutes: int = 12
    pending_auto_action: str | None = None  # Auto-advance lead by Emma after REVIEW speech finishes
    resume_cursor_after_demo: int | None = None  # Resume right at the stopped note + all following notes!


class TeacherOrchestrator:
    """Single authoritative owner of Private Lesson state across learners (§5, §12)."""

    def __init__(
        self,
        *,
        pieces_by_id: dict[str, PieceV1],
        profile_store: ProfileStoreV1 | None = None,
        config: TeacherConfig | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.pieces_by_id = dict(pieces_by_id)
        self.profile_store = profile_store
        self.config = config or TeacherConfig()
        self._clock = clock
        self._steps = build_first_lesson_steps(
            self.pieces_by_id.get("mary_had_a_little_lamb_c_major_rh")
        )
        self._steps_by_id = {s.step_id: s for s in self._steps}
        for micro in build_lesson_micro_pieces():
            self.pieces_by_id.setdefault(micro.id, micro)
        self._sessions: dict[str, LessonSession] = {}
        self._dialogues: dict[str, DialogueGenerator] = {}

    def _dialogue_for(self, profile_id: str) -> DialogueGenerator:
        if profile_id not in self._dialogues:
            self._dialogues[profile_id] = DialogueGenerator(self.config.teacher_name)
        return self._dialogues[profile_id]

    def _next_token(self, session: LessonSession) -> int:
        session.generation_token += 1
        return session.generation_token

    def _step_to_segment(self, step_id: str) -> tuple[PieceV1, SegmentRef, tuple[tuple[int, NoteContentEvent], ...]]:
        if step_id in self._steps_by_id:
            step = self._steps_by_id[step_id]
            piece = self.pieces_by_id[step.piece_id]
            seg = SegmentRef(
                piece_id=piece.id,
                piece_revision=piece.revision,
                phrase_id=step.phrase_id,
                step_id=step.step_id,
                label=_ENGLISH_UNIT_LABELS.get(step.step_id, step.title_he),
            )
            indexed_notes, _, _ = slice_segment_notes(piece, seg)
            return piece, seg, indexed_notes

        # Dynamic PieceV1 phrase/full unit IDs (e.g. "ode_to_joy_c_major_rh:p1" or "yonatan_hakatan_c_major_rh:full")
        if ":" in step_id:
            p_id, part = step_id.split(":", 1)
            if p_id in self.pieces_by_id:
                piece = self.pieces_by_id[p_id]
                phrase_id = None if part == "full" else part
                en_title = _PIECE_ENGLISH_TITLES.get(p_id, piece.id.replace("_", " "))
                if phrase_id is None:
                    label = f"the complete melody of {en_title}"
                else:
                    p_num = part.removeprefix("p")
                    label = f"phrase {p_num} of {en_title}"
                seg = SegmentRef(
                    piece_id=piece.id,
                    piece_revision=piece.revision,
                    phrase_id=phrase_id,
                    step_id=step_id,
                    label=label,
                )
                indexed_notes, _, _ = slice_segment_notes(piece, seg)
                return piece, seg, indexed_notes

        raise KeyError(f"unknown lesson unit {step_id!r}")

    def units_for_piece(self, piece_id: str) -> tuple[str, ...]:
        """Build ordered canonical phrase + full-melody teaching units for any registered PieceV1."""
        if piece_id == "mary_had_a_little_lamb_c_major_rh":
            return tuple(s.step_id for s in self._steps)
        piece = self.pieces_by_id.get(piece_id)
        if piece is None:
            raise ValueError(f"unknown piece_id {piece_id!r}")
        phrase_units = tuple(f"{piece.id}:{ph.id}" for ph in piece.phrases)
        return phrase_units + (f"{piece.id}:full",)

    def _phrase_note_count(self, piece: PieceV1, phrase_id: str | None) -> int:
        events, _, _ = slice_piece_events(piece, phrase_id)
        return sum(1 for ev in events if isinstance(ev, NoteContentEvent))

    def get_lesson_plan(self, profile_id: str) -> dict[str, object]:
        """Compute the profile-isolated lesson plan for startup / Continue Private Lesson (§10)."""
        all_units = tuple(s.step_id for s in self._steps)
        if self.profile_store is not None:
            plan = plan_next_lesson(self.profile_store, profile_id, all_units, _ENGLISH_UNIT_LABELS)
            return plan.to_dict()
        return LessonPlan(
            profile_id=profile_id,
            is_returning=False,
            has_resumable_checkpoint=False,
            checkpoint_unit_id=None,
            checkpoint_hint_level=None,
            primary_reason="first_lesson",
            planned_units=all_units,
            recommended_start_unit=all_units[0],
            review_unit_id=None,
            next_new_unit_id=all_units[0],
            initial_hint_level=self.config.default_guided_hint_level,
            last_goal_label=None,
            plan_summary_en=f"Start calmly with {_ENGLISH_UNIT_LABELS.get(all_units[0], all_units[0])}.",
            teacher_name=self.config.teacher_name,
            preferred_tempo_scale=self.config.demo_tempo_scale,
            lesson_length_min=12,
        ).to_dict()

    def _save_checkpoint(self, session: LessonSession, *, reason: str, ended: bool = False) -> None:
        current_unit_id = session.unit_ids[min(session.unit_index, len(session.unit_ids) - 1)]
        next_goal_unit_id = current_unit_id
        if current_unit_id in session.completed_units and session.unit_index + 1 < len(session.unit_ids):
            next_goal_unit_id = session.unit_ids[session.unit_index + 1]

        session.checkpoint = {
            "session_id": session.session_id,
            "profile_id": session.profile_id,
            "state": session.state.value,
            "unit_index": session.unit_index,
            "unit_id": current_unit_id,
            "hint_level": session.hint_level.value,
            "completed_units": list(session.completed_units),
            "skipped_units": list(session.skipped_units),
            "unresolved_skill_id": session.unresolved_skill_id,
            "next_goal_unit_id": next_goal_unit_id,
            "reason": reason,
        }
        if self.profile_store is not None:
            goal_label = session.active_segment.label if session.active_segment else _ENGLISH_UNIT_LABELS.get(current_unit_id, current_unit_id)
            self.profile_store.save_teacher_checkpoint(
                session.profile_id,
                session_id=session.session_id,
                goal_summary=goal_label,
                completed_units=list(session.completed_units),
                skipped_units=list(session.skipped_units),
                unresolved_skill_id=session.unresolved_skill_id,
                next_goal_unit_id=next_goal_unit_id,
                checkpoint=session.checkpoint,
                is_active=not ended,
                ended=ended,
            )
            if current_unit_id in self._steps_by_id:
                self.profile_store.set_current_step(session.profile_id, current_unit_id)

    def _record_decision(self, session: LessonSession, decision: Decision) -> dict[str, object]:
        session.state = decision.next_state
        session.last_decision = decision
        if decision.directive.caption_text:
            session.dialogue_log.append(decision.directive.caption_text)
        return self.get_state(session.profile_id)

    # -----------------------------------------------------------------------
    # Public Session Lifecycle API
    # -----------------------------------------------------------------------
    def start_lesson(
        self,
        profile_id: str,
        *,
        unit_ids: tuple[str, ...] | None = None,
        piece_id: str | None = None,
        start_step_id: str | None = None,
        is_returning: bool | None = None,
        teacher_name: str | None = None,
        resume_checkpoint: bool = True,
    ) -> dict[str, object]:
        """Start (or resume from safe checkpoint) an authoritative Private Lesson for one isolated learner."""
        if piece_id and piece_id != "mary_had_a_little_lamb_c_major_rh" and unit_ids is None:
            unit_ids = self.units_for_piece(piece_id)
        all_units = tuple(s.step_id for s in self._steps)
        learner_name = profile_id
        returning = bool(is_returning)
        plan: LessonPlan | None = None
        restored_completed: list[str] = []
        restored_skipped: list[str] = []
        initial_hint = self.config.default_guided_hint_level
        effective_teacher_name = teacher_name or self.config.teacher_name
        resumed_from_cp = False

        if self.profile_store is not None:
            prof = self.profile_store.get_profile(profile_id)
            learner_name = str(prof.get("display_name") or profile_id)
            plan = plan_next_lesson(self.profile_store, profile_id, all_units, _ENGLISH_UNIT_LABELS)
            if is_returning is None:
                returning = plan.is_returning
            if not teacher_name:
                effective_teacher_name = plan.teacher_name

        self._dialogues[profile_id] = DialogueGenerator(effective_teacher_name)
        dlg = self._dialogue_for(profile_id)

        if unit_ids is not None:
            units = unit_ids
            unit_idx = units.index(start_step_id) if (start_step_id and start_step_id in units) else 0
            plan_reason = "custom_units"
            review_unit_id = None
        elif start_step_id and start_step_id in all_units:
            units = all_units
            unit_idx = units.index(start_step_id)
            plan_reason = plan.primary_reason if plan else "first_lesson"
            review_unit_id = plan.review_unit_id if (plan and plan.review_unit_id == start_step_id) else None
            if plan is not None:
                initial_hint = plan.initial_hint_level
        elif plan is not None:
            if resume_checkpoint and plan.has_resumable_checkpoint and plan.checkpoint_unit_id:
                resumed_from_cp = True
                units = plan.planned_units
                unit_idx = 0
                initial_hint = plan.initial_hint_level
                plan_reason = "checkpoint_resume"
                review_unit_id = None
                latest_sess = self.profile_store.get_latest_teacher_session(profile_id) if self.profile_store else None
                if latest_sess and isinstance(latest_sess.get("checkpoint"), dict):
                    restored_completed = list(latest_sess["checkpoint"].get("completed_units") or [])
                    restored_skipped = list(latest_sess["checkpoint"].get("skipped_units") or [])
            else:
                units = plan.planned_units
                unit_idx = 0
                initial_hint = plan.initial_hint_level
                plan_reason = plan.primary_reason
                review_unit_id = plan.review_unit_id
        else:
            units = all_units
            unit_idx = 0
            plan_reason = "first_lesson"
            review_unit_id = None

        now = float(self._clock())
        e_mode = normalize_energy_mode(plan.energy_mode if plan else "calm")
        c_style = normalize_communication_style(plan.communication_style if plan else "balanced")
        target_min = int(plan.lesson_length_min) if plan else self.config.session_target_minutes
        session = LessonSession(
            session_id=f"pl-{uuid.uuid4().hex[:10]}",
            profile_id=profile_id,
            learner_name=learner_name,
            state=LessonState.GREETING,
            unit_ids=units,
            unit_index=unit_idx,
            hint_level=initial_hint,
            completed_units=restored_completed,
            skipped_units=restored_skipped,
            last_activity_s=now,
            started_at_s=now,
            plan_reason=plan_reason,
            review_unit_id=review_unit_id,
            pace=SessionPaceTracker(energy_mode=e_mode, preferred_style=c_style),
            target_session_minutes=target_min,
        )
        self._sessions[profile_id] = session

        piece, seg, indexed_notes = self._step_to_segment(units[unit_idx])
        session.active_segment = seg
        token = self._next_token(session)

        if resumed_from_cp:
            greeting_text = dlg.render(
                "resume_checkpoint",
                learner_name=learner_name,
                goal_label=seg.label,
            )
            intent = "resume_checkpoint"
        elif returning:
            greeting_text = dlg.render(
                "return_greeting",
                learner_name=learner_name,
                last_goal_label=(plan.last_goal_label if (plan and plan.last_goal_label) else seg.label),
            )
            intent = "return_greeting"
        else:
            session.fingers_explained = True
            greeting_text = dlg.render(
                "first_greeting",
                learner_name=learner_name,
                explain_fingers=True,
            )
            intent = "first_greeting"

        offers: list[str] = ["pause", "skip", "stop"]
        if review_unit_id is not None and len(units) > 1:
            offers.insert(0, "skip_review")

        self._save_checkpoint(session, reason="checkpoint_resumed" if resumed_from_cp else "lesson_started")
        decision = Decision(
            action="greet_and_plan",
            target_segment=seg,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code=plan_reason,
            utterance_intent=intent,
            next_state=LessonState.GREETING,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=greeting_text,
                speech_text=greeting_text,
            ),
            offer_actions=tuple(offers),
        )
        return self._record_decision(session, decision)

    def _begin_explain_and_demo(
        self,
        session: LessonSession,
        *,
        tempo_scale: float | None = None,
        slow_only: bool = False,
        reason_code: str = "introduce_segment",
    ) -> dict[str, object]:
        assert session.active_segment is not None
        piece = self.pieces_by_id[session.active_segment.piece_id]
        indexed_notes, _, _ = slice_segment_notes(piece, session.active_segment)
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)

        session.pace.reset_attempt_clock()
        demo_tempo = tempo_scale if tempo_scale is not None else (
            self.config.slow_demo_tempo_scale
            if slow_only
            else session.pace.recommended_demo_tempo(self.config.demo_tempo_scale, self.config.slow_demo_tempo_scale)
        )
        depth = session.pace.select_communication_depth()
        if slow_only:
            speech = dlg.render("demonstrate_slow")
            intent = "demonstrate_slow"
        else:
            contour = describe_melodic_contour([n for _, n in indexed_notes])
            speech = dlg.render("demonstrate", contour=contour, depth=depth)
            intent = "demonstrate"

        demo_slice = indexed_notes
        if (
            reason_code in {"learner_requested_repeat", "learner_requested_slower"}
            and session.active_attempt is not None
            and not session.active_attempt.completed
            and session.active_attempt.cursor > 0
            and session.active_attempt.errors_at_current_pos > 0
        ):
            session.resume_cursor_after_demo = session.active_attempt.cursor
            demo_slice = indexed_notes[session.active_attempt.cursor :]
        else:
            session.resume_cursor_after_demo = None

        demo_indices = tuple(ev_idx for ev_idx, _ in demo_slice)
        decision = Decision(
            action="explain_then_demonstrate",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=demo_tempo,
            reason_code=reason_code,
            utterance_intent=intent,
            next_state=LessonState.DEMONSTRATE,
            directive=AudioDirective(
                generation_token=token,
                action="speak_then_demo",
                caption_text=speech,
                speech_text=speech,
                demo_tempo_scale=demo_tempo,
                demo_event_indices=demo_indices,
            ),
            offer_actions=("pause", "skip", "stop"),
        )
        return self._record_decision(session, decision)

    def _handoff_to_play(self, session: LessonSession, *, is_targeted: bool = False) -> dict[str, object]:
        assert session.active_segment is not None
        piece = self.pieces_by_id[session.active_segment.piece_id]
        indexed_notes, _, _ = slice_segment_notes(piece, session.active_segment)
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)

        attempt = ActiveGuidedAttempt(
            attempt_id=f"att-{uuid.uuid4().hex[:10]}",
            segment=session.active_segment,
            indexed_notes=indexed_notes,
            hint_level=session.hint_level,
            is_targeted=is_targeted,
        )
        if (
            not is_targeted
            and session.resume_cursor_after_demo is not None
            and 0 < session.resume_cursor_after_demo < len(indexed_notes)
        ):
            attempt.cursor = session.resume_cursor_after_demo
            attempt.metrics.completed_count = session.resume_cursor_after_demo
            attempt.metrics.first_pass_correct_count = session.resume_cursor_after_demo
        session.resume_cursor_after_demo = None
        session.active_attempt = attempt
        session.last_activity_s = float(self._clock())
        session.pace.reset_attempt_clock()

        first_note = indexed_notes[attempt.cursor][1] if attempt.cursor < len(indexed_notes) else None
        depth = session.pace.select_communication_depth()
        handoff_text = dlg.render(
            "handoff",
            first_pitch=first_note.pitch if first_note else None,
            first_finger=first_note.fingering if (first_note and session.hint_level.exposes_fingering) else None,
            show_first_cue=session.hint_level.exposes_note_names,
            depth=depth,
        )
        next_st = LessonState.TARGETED_PRACTICE if is_targeted else LessonState.GUIDED_PLAY
        self._save_checkpoint(session, reason="handoff_ready")
        decision = Decision(
            action="handoff_to_learner",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="demo_finished_handoff",
            utterance_intent="handoff",
            next_state=next_st,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=handoff_text,
                speech_text=handoff_text,
            ),
            highlight_target_key=session.hint_level.exposes_target_key,
            offer_actions=("repeat_demo", "slower_demo", "pause", "skip", "stop"),
        )
        return self._record_decision(session, decision)

    def _begin_independent_check(self, session: LessonSession) -> dict[str, object]:
        assert session.active_segment is not None
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        session.independent_notes = []
        if (
            session.independent_block is None
            or session.independent_block.piece_id != session.active_segment.piece_id
            or session.independent_block.phrase_id != session.active_segment.phrase_id
        ):
            session.independent_block = IndependentTestBlock(
                piece_id=session.active_segment.piece_id,
                phrase_id=session.active_segment.phrase_id,
            )
        session.active_attempt = None
        session.last_activity_s = float(self._clock())
        text = dlg.render("offer_independent")
        decision = Decision(
            action="start_independent_check",
            target_segment=session.active_segment,
            hint_level=HintLevel.H0,
            tempo=self.config.demo_tempo_scale,
            reason_code="independent_check_started",
            utterance_intent="offer_independent",
            next_state=LessonState.INDEPENDENT_CHECK,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=text,
                speech_text=text,
            ),
            highlight_target_key=False,
            offer_actions=("finish_independent", "pause", "stop"),
        )
        return self._record_decision(session, decision)

    # -----------------------------------------------------------------------
    # Authoritative Event Dispatcher (§5, §6)
    # -----------------------------------------------------------------------
    def handle_event(self, profile_id: str, event: dict[str, Any]) -> dict[str, object]:
        session = self._sessions.get(profile_id)
        if session is None:
            return {"active": False, "state": LessonState.IDLE.value, "ignored": True, "reason": "no_active_session"}

        event_type = str(event.get("event_type") or "").strip()
        incoming_token = event.get("generation_token")
        now = float(self._clock())

        # Priority 1: Safety / Cancellation / Stale callback rejection (§5, §6)
        if event_type in {"speech_complete", "demo_complete"}:
            if incoming_token is not None and int(incoming_token) != session.generation_token:
                return self.get_state(profile_id, ignored=True, ignore_reason="stale_generation_token")

        if event_type in {
            "stop",
            "disconnect",
            "pause",
            "skip",
            "skip_review",
            "repeat_demo",
            "slower_demo",
            "start_independent",
            "next_unit",
            "continue_guided",
            "explain_again",
            "start_rhythm_pulse",
        }:
            session.pending_auto_action = None

        if event_type == "voice_command":
            return self._handle_voice_command(session, event, now)

        if event_type == "stop":
            return self._handle_stop(session)

        if event_type == "disconnect":
            return self._handle_disconnect(session)

        if event_type == "reconnect":
            return self._handle_reconnect(session)

        if event_type == "pause":
            return self._handle_pause(session)

        if event_type == "resume":
            return self._handle_resume(session)

        # Ignore musical/timer events while paused, disconnected, ended, or demonstrating (§7)
        if session.state in {LessonState.PAUSED, LessonState.DISCONNECTED, LessonState.END}:
            return self.get_state(profile_id, ignored=True, ignore_reason=f"blocked_in_{session.state.value}")

        if event_type == "skip":
            return self._handle_skip(session)

        if event_type == "skip_review":
            return self._handle_skip_review(session)

        if event_type == "repeat_demo":
            return self._begin_explain_and_demo(session, slow_only=False, reason_code="learner_requested_repeat")

        if event_type == "slower_demo":
            return self._begin_explain_and_demo(session, slow_only=True, reason_code="learner_requested_slower")

        if event_type == "explain_again":
            return self._handle_explain_again(session)

        if event_type == "ask_finger":
            return self._handle_ask_finger(session)

        if event_type == "extend_hesitation":
            return self._handle_extend_hesitation(session, now)

        if event_type == "increase_challenge":
            return self._handle_increase_challenge(session)

        if event_type == "set_energy_mode":
            return self._handle_set_energy_mode(session, event)

        if event_type == "start_rhythm_pulse":
            return self._handle_start_rhythm_pulse(session, now)

        if event_type == "pulse_tap":
            return self._handle_pulse_tap(session, event, now)

        if event_type == "start_independent":
            return self._begin_independent_check(session)

        if event_type == "next_unit":
            return self._advance_to_next_unit(session, skipped=False)

        if event_type == "continue_guided":
            return self._handoff_to_play(session, is_targeted=False)

        if event_type == "speech_complete":
            if session.state in {LessonState.READY, LessonState.GUIDED_PLAY, LessonState.TARGETED_PRACTICE}:
                # Count quiet thinking time AFTER Emma finishes speaking, never while she is talking!
                session.last_activity_s = now
            if session.state == LessonState.GREETING:
                return self._begin_explain_and_demo(session, reason_code="greeting_finished")
            if session.state == LessonState.REVIEW and session.pending_auto_action:
                auto_act = session.pending_auto_action
                session.pending_auto_action = None
                if auto_act == "next_unit":
                    return self._advance_to_next_unit(session, skipped=False)
                if auto_act == "continue_guided":
                    return self._handoff_to_play(session, is_targeted=False)
                if auto_act == "start_independent":
                    return self._begin_independent_check(session)
                if auto_act.startswith("next_piece:"):
                    next_pid = auto_act.split(":", 1)[1]
                    return self._transition_to_next_piece(session, next_pid)
                if auto_act == "stop":
                    return self._handle_stop(session)
            return self.get_state(profile_id, ignored=True, ignore_reason="speech_complete_no_transition")

        if event_type == "demo_complete":
            if session.state == LessonState.DEMONSTRATE:
                is_targeted = session.parent_segment_before_targeted is not None
                return self._handoff_to_play(session, is_targeted=is_targeted)
            return self.get_state(profile_id, ignored=True, ignore_reason="demo_complete_no_transition")

        if event_type == "hesitation_tick":
            if session.state not in {LessonState.READY, LessonState.GUIDED_PLAY, LessonState.TARGETED_PRACTICE}:
                return self.get_state(profile_id, ignored=True, ignore_reason="hesitation_not_applicable")
            if session.active_attempt is None:
                return self.get_state(profile_id, ignored=True, ignore_reason="no_active_attempt")
            idle_s = max(0.0, now - session.last_activity_s)
            adaptive_thresh = session.pace.compute_adaptive_hesitation_s(self.config.hesitation_timeout_s)
            outcome = evaluate_hesitation(
                session.active_attempt,
                idle_seconds=idle_s,
                config=self.config,
                threshold_override_s=adaptive_thresh,
            )
            if outcome is None:
                return self.get_state(profile_id, ignored=True, ignore_reason="no_hesitation_yet")
            dlg = self._dialogue_for(session.profile_id)
            token = self._next_token(session)
            text = dlg.render("hesitation")
            decision = Decision(
                action=outcome.action,
                target_segment=session.active_segment,
                hint_level=session.hint_level,
                tempo=self.config.demo_tempo_scale,
                reason_code=outcome.reason_code,
                utterance_intent="hesitation",
                next_state=session.state,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak",
                    caption_text=text,
                    speech_text=text,
                ),
                highlight_target_key=session.hint_level.exposes_target_key,
                offer_actions=outcome.offer_actions,
            )
            return self._record_decision(session, decision)

        if event_type == "note_on":
            if session.rhythm_stage == "pulse_warmup" and session.state == LessonState.GUIDED_PLAY:
                return self._handle_pulse_tap(session, event, now)
            return self._handle_note_on(session, event, now)

        if event_type == "finish_independent":
            return self._finish_independent_check(session)

        return self.get_state(profile_id, ignored=True, ignore_reason=f"unknown_event_{event_type}")

    # -----------------------------------------------------------------------
    # Musical Input & Review Transitions
    # -----------------------------------------------------------------------
    def _handle_note_on(self, session: LessonSession, event: dict[str, Any], now: float) -> dict[str, object]:
        # §7: Never score demonstration notes or early notes during EXPLAIN/DEMONSTRATE/GREETING!
        if session.state in {LessonState.GREETING, LessonState.EXPLAIN, LessonState.DEMONSTRATE, LessonState.REVIEW, LessonState.SUMMARY}:
            return self.get_state(session.profile_id, ignored=True, ignore_reason="not_accepting_notes_in_state")

        pitch = int(event["pitch"])
        velocity = int(event["velocity"]) if event.get("velocity") is not None else None
        duration_s = float(event["duration_s"]) if event.get("duration_s") is not None else None
        channel = int(event["channel"]) if event.get("channel") is not None else None
        note_ts = float(event["host_monotonic_s"]) if event.get("host_monotonic_s") is not None else now
        rel_time = max(0.0, now - session.started_at_s)
        session.last_activity_s = now

        if session.state == LessonState.INDEPENDENT_CHECK:
            session.independent_notes.append(
                PerformedNote(pitch=pitch, onset_s=rel_time, duration_s=duration_s, velocity=velocity)
            )
            return self.get_state(session.profile_id)

        if session.state not in {LessonState.READY, LessonState.GUIDED_PLAY, LessonState.TARGETED_PRACTICE}:
            return self.get_state(session.profile_id, ignored=True, ignore_reason="not_in_play_state")

        attempt = session.active_attempt
        assert attempt is not None and session.active_segment is not None

        # Ignore spurious hardware key-contact bounce or dual-channel layer echo (<=50ms)
        # of the note that was JUST matched.
        # - For DIFFERENT next expected pitch: guard up to 120ms contact bounce + 50ms dual-channel echo.
        # - For SAME next expected pitch (repeated identical notes, e.g. quarter E4 -> half E4):
        #   STILL guard dual-channel echo (<=50ms) and ultra-short mechanical switch bounce (0.5ms..45ms)
        #   so a single press on the first note NEVER steals the second (long) note!
        if attempt.current_pair is not None and attempt.last_matched_pitch is not None and attempt.last_matched_time_s is not None:
            _, exp_now = attempt.current_pair
            if pitch == attempt.last_matched_pitch:
                dt_prev = note_ts - attempt.last_matched_time_s
                is_dual_ch_echo = (
                    channel is not None
                    and attempt.last_matched_channel is not None
                    and channel != attempt.last_matched_channel
                    and 0.0 <= dt_prev <= 0.05
                )
                bounce_window_s = 0.12 if pitch != exp_now.pitch else 0.045
                is_contact_bounce = 0.0005 <= dt_prev <= bounce_window_s
                if is_dual_ch_echo or is_contact_bounce:
                    return self.get_state(
                        session.profile_id,
                        ignored=True,
                        ignore_reason="hardware_bounce_or_layer_echo",
                    )

        piece = self.pieces_by_id[session.active_segment.piece_id]
        phrase_note_count = self._phrase_note_count(piece, session.active_segment.phrase_id)

        obs = Observation(
            learner_id=session.profile_id,
            session_id=session.session_id,
            attempt_id=attempt.attempt_id,
            piece_id=piece.id,
            segment_id=session.active_segment.segment_id,
            expected_note_index=attempt.cursor if not attempt.completed else None,
            actual_pitch=pitch,
            relative_time=rel_time,
            note_duration_if_available=duration_s,
            hint_level=attempt.hint_level,
            event_type="note_on",
        )
        session.observations.append(obs.to_dict())

        outcome = process_guided_note(
            attempt,
            piece=piece,
            phrase_note_count=phrase_note_count,
            actual_pitch=pitch,
            note_duration_s=duration_s,
            velocity=velocity,
            config=self.config,
            targeted_cycles_used=session.targeted_cycles_used,
        )
        # Update objective in-session pace tracker (never emotion inference!)
        is_correct_note = outcome.action in {"advance_silent", "advance_after_recovery", "complete_attempt"}
        if is_correct_note:
            attempt.last_matched_pitch = pitch
            attempt.last_matched_time_s = note_ts
            attempt.last_matched_channel = channel
        session.pace.record_note(now, correct=is_correct_note)
        dlg = self._dialogue_for(session.profile_id)

        # Case 1: Trigger 2-3 note targeted micro-segment isolation (§6)
        if outcome.trigger_targeted_segment is not None:
            if session.parent_segment_before_targeted is None:
                session.parent_segment_before_targeted = session.active_segment
                fp_val = attempt.metrics.to_dict().get("first_pass_percent")
                session.pre_intervention_first_pass = float(fp_val) if isinstance(fp_val, (int, float)) else None
            session.targeted_cycles_used += 1
            session.targeted_clean_successes = 0
            session.unresolved_skill_id = session.unit_ids[session.unit_index]
            if self.profile_store is not None and session.parent_segment_before_targeted is not None:
                self.profile_store.record_transition_errors(
                    session.profile_id,
                    piece_id=session.parent_segment_before_targeted.piece_id,
                    piece_revision=session.parent_segment_before_targeted.piece_revision,
                    segment_id=session.unit_ids[session.unit_index],
                    transition_errors=dict(attempt.metrics.transition_errors),
                )
            session.active_segment = outcome.trigger_targeted_segment
            sub_notes, _, _ = slice_segment_notes(piece, session.active_segment)
            pitch_names = [friendly_pitch_name(n.pitch) for _, n in sub_notes]
            if len(pitch_names) <= 2:
                names_text = " and ".join(pitch_names)
            else:
                names_text = f"{', '.join(pitch_names[:-1])}, and {pitch_names[-1]}"
            token = self._next_token(session)
            speech = dlg.render("targeted_isolation", segment_notes_text=names_text)
            decision = Decision(
                action="isolate_micro_segment",
                target_segment=session.active_segment,
                hint_level=session.hint_level.restored_one(),
                tempo=self.config.slow_demo_tempo_scale,
                reason_code=outcome.reason_code,
                utterance_intent="targeted_isolation",
                next_state=LessonState.DEMONSTRATE,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak_then_demo",
                    caption_text=speech,
                    speech_text=speech,
                    demo_tempo_scale=self.config.slow_demo_tempo_scale,
                    demo_event_indices=tuple(idx for idx, _ in sub_notes),
                ),
                highlight_target_key=True,
                offer_actions=("pause", "skip", "stop"),
            )
            session.hint_level = decision.hint_level
            return self._record_decision(session, decision)

        # Case 2: Bounded retry cap reached -> offer options instead of infinite loop
        if outcome.action == "offer_break_or_skip":
            token = self._next_token(session)
            speech = dlg.render("bounded_break_offer")
            decision = Decision(
                action=outcome.action,
                target_segment=session.active_segment,
                hint_level=session.hint_level,
                tempo=self.config.slow_demo_tempo_scale,
                reason_code=outcome.reason_code,
                utterance_intent="bounded_break_offer",
                next_state=LessonState.REVIEW,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak",
                    caption_text=speech,
                    speech_text=speech,
                ),
                offer_actions=outcome.offer_actions,
            )
            return self._record_decision(session, decision)

        # Case 3: Attempt completed -> REVIEW without forced 90% restart! (§8)
        if outcome.completed_attempt:
            return self._on_guided_attempt_complete(session, attempt)

        # Case 4: Mid-phrase correct (silent) or corrective / post-recovery continuation cue
        if outcome.utterance_intent is None:
            decision = Decision(
                action=outcome.action,
                target_segment=session.active_segment,
                hint_level=attempt.hint_level,
                tempo=self.config.demo_tempo_scale,
                reason_code=outcome.reason_code,
                utterance_intent=None,
                next_state=session.state,
                directive=AudioDirective(generation_token=session.generation_token, action="none"),
                highlight_target_key=attempt.hint_level.exposes_target_key,
                offer_actions=("repeat_demo", "slower_demo", "pause", "skip", "stop"),
            )
            return self._record_decision(session, decision)

        token = self._next_token(session)
        depth = session.pace.select_communication_depth()
        speech = dlg.render(outcome.utterance_intent, depth=depth, **outcome.utterance_ctx)
        decision = Decision(
            action=outcome.action,
            target_segment=session.active_segment,
            hint_level=attempt.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code=outcome.reason_code,
            utterance_intent=outcome.utterance_intent,
            next_state=session.state,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            highlight_target_key=outcome.highlight_target_key or attempt.hint_level.exposes_target_key,
            offer_actions=("repeat_demo", "slower_demo", "pause", "skip", "stop"),
        )
        return self._record_decision(session, decision)

    def _on_guided_attempt_complete(self, session: LessonSession, attempt: ActiveGuidedAttempt) -> dict[str, object]:
        dlg = self._dialogue_for(session.profile_id)
        metrics_dict = attempt.metrics.to_dict()
        session.last_guided_metrics = metrics_dict
        self._save_checkpoint(session, reason="guided_attempt_completed")

        # If completing a targeted 2-3 note micro-segment:
        if attempt.is_targeted and session.parent_segment_before_targeted is not None:
            clean = attempt.metrics.wrong_attempts_count == 0
            if clean:
                session.targeted_clean_successes += 1
            if session.targeted_clean_successes >= self.config.targeted_successes_to_fade:
                # Reduce hint level by 1 & reconnect to surrounding phrase! (§6, §9)
                session.hint_level = session.hint_level.faded_one()
                session.active_segment = session.parent_segment_before_targeted
                session.parent_segment_before_targeted = None
                session.targeted_cycles_used = 0
                session.targeted_clean_successes = 0
                session.pending_auto_action = "continue_guided"
                token = self._next_token(session)
                speech = dlg.render("fade_hints")
                decision = Decision(
                    action="fade_hints_and_reconnect",
                    target_segment=session.active_segment,
                    hint_level=session.hint_level,
                    tempo=self.config.demo_tempo_scale,
                    reason_code="targeted_succeeded_twice",
                    utterance_intent="fade_hints",
                    next_state=LessonState.REVIEW,
                    directive=AudioDirective(
                        generation_token=token,
                        action="speak",
                        caption_text=speech,
                        speech_text=speech,
                    ),
                    offer_actions=("continue_guided", "start_independent", "repeat_demo", "stop"),
                )
                return self._record_decision(session, decision)

            # One more targeted run (still bounded by max_targeted_cycles)
            return self._handoff_to_play(session, is_targeted=True)

        # Full unit guided completion (NO hard 90% restart gate! §8)
        unit_id = session.unit_ids[session.unit_index]
        if unit_id not in session.completed_units:
            session.completed_units.append(unit_id)

        first_pass_pct = metrics_dict.get("first_pass_percent")
        comp_pct = metrics_dict.get("completion_percent")
        indep_pct = metrics_dict.get("independence_percent")
        if isinstance(first_pass_pct, (int, float)) and float(first_pass_pct) < 90.0:
            session.unresolved_skill_id = unit_id

        # Fade one hint level on clean 100% first-pass run (down to H1 in guided)
        if attempt.metrics.wrong_attempts_count == 0 and session.hint_level in {HintLevel.H3, HintLevel.H2}:
            session.hint_level = session.hint_level.faded_one()

        if self.profile_store is not None and session.active_segment is not None:
            self.profile_store.record_skill_evidence(
                session.profile_id,
                piece_id=session.active_segment.piece_id,
                piece_revision=session.active_segment.piece_revision,
                segment_id=unit_id,
                skill_type="rhythm" if "rhythm" in unit_id else "pitch",
                first_pass_percent=float(first_pass_pct) if isinstance(first_pass_pct, (int, float)) else None,
                completion_percent=float(comp_pct) if isinstance(comp_pct, (int, float)) else None,
                independence_percent=float(indep_pct) if isinstance(indep_pct, (int, float)) else None,
                hint_level=session.hint_level.value,
                mastery_status="guided",
                succeeded=True,
            )
            if attempt.metrics.transition_errors:
                self.profile_store.record_transition_errors(
                    session.profile_id,
                    piece_id=session.active_segment.piece_id,
                    piece_revision=session.active_segment.piece_revision,
                    segment_id=unit_id,
                    transition_errors=dict(attempt.metrics.transition_errors),
                )
            if session.pre_intervention_first_pass is not None and isinstance(first_pass_pct, (int, float)):
                self.profile_store.record_intervention_outcome(
                    session.profile_id,
                    outcome_id=f"int-{uuid.uuid4().hex[:10]}",
                    session_id=session.session_id,
                    piece_id=session.active_segment.piece_id,
                    piece_revision=session.active_segment.piece_revision,
                    segment_id=unit_id,
                    strategy="targeted_micro_segment",
                    before_first_pass_percent=session.pre_intervention_first_pass,
                    after_first_pass_percent=float(first_pass_pct),
                )
                session.pre_intervention_first_pass = None
        self._save_checkpoint(session, reason="guided_unit_completed")

        session.pace.units_completed += 1
        token = self._next_token(session)
        elapsed_s = max(0.0, float(self._clock()) - session.started_at_s)
        offer_natural_stop = session.pace.should_offer_natural_stop(
            elapsed_session_s=elapsed_s,
            target_minutes=session.target_session_minutes,
            just_succeeded=True,
        )
        has_next = session.unit_index + 1 < len(session.unit_ids)
        next_piece_id: str | None = None
        if not has_next and session.active_segment:
            cur_pid = session.active_segment.piece_id
            if cur_pid in _PIECE_PROGRESSION:
                p_idx = _PIECE_PROGRESSION.index(cur_pid)
                for cand in _PIECE_PROGRESSION[p_idx + 1 :]:
                    if cand in self.pieces_by_id:
                        next_piece_id = cand
                        break

        next_goal_label: str | None = None
        if has_next:
            next_uid = session.unit_ids[session.unit_index + 1]
            _, next_seg, _ = self._step_to_segment(next_uid)
            next_goal_label = next_seg.label
        elif next_piece_id:
            next_title = _PIECE_ENGLISH_TITLES.get(next_piece_id, next_piece_id.replace("_", " "))
            next_goal_label = f"our next piece, {next_title}"

        had_mistakes = attempt.metrics.wrong_attempts_count > 0
        if offer_natural_stop and not had_mistakes:
            session.pace.natural_stop_offered = True
            session.pending_auto_action = None
            speech = dlg.render(
                "natural_stop_offer",
                learner_name=session.learner_name,
                goal_label=session.active_segment.label if session.active_segment else "that phrase",
            )
            review_intent = "natural_stop_offer"
            review_reason = "natural_high_note_stop_offered"
        elif had_mistakes:
            # Repeat the same segment cleanly until played without mistakes — AND tell learner EXACTLY where!
            session.pending_auto_action = "continue_guided"
            mistakes = attempt.metrics.mistake_details
            mistake_summary = ""
            if len(mistakes) == 1:
                m0 = mistakes[0]
                mistake_summary = (
                    f"note {m0['note_number']}, {m0['expected_name']} (you played {m0['played_name']})"
                )
            elif len(mistakes) > 1:
                parts = [f"note {m['note_number']} ({m['expected_name']})" for m in mistakes[:3]]
                mistake_summary = " and ".join(parts) if len(parts) == 2 else ", ".join(parts[:-1]) + f", and {parts[-1]}"
            speech = dlg.render(
                "guided_complete",
                learner_name=session.learner_name,
                goal_label=session.active_segment.label if session.active_segment else "that phrase",
                next_goal_label=None,
                first_pass_percent=metrics_dict.get("first_pass_percent"),
                had_mistakes=True,
                mistake_summary=mistake_summary,
            )
            review_intent = "guided_complete"
            review_reason = "repeat_segment_until_clean"
        else:
            if has_next:
                session.pending_auto_action = "next_unit"
            elif next_piece_id:
                session.pending_auto_action = f"next_piece:{next_piece_id}"
            else:
                session.pending_auto_action = "stop"
            speech = dlg.render(
                "guided_complete",
                learner_name=session.learner_name,
                goal_label=session.active_segment.label if session.active_segment else "that phrase",
                next_goal_label=next_goal_label,
                first_pass_percent=metrics_dict.get("first_pass_percent"),
                had_mistakes=False,
            )
            review_intent = "guided_complete"
            review_reason = "guided_completed_clean"
        offers: list[str] = ["start_independent", "continue_guided"]
        if has_next:
            offers.append("next_unit")
        offers.append("stop")

        decision = Decision(
            action="guided_review",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code=review_reason,
            utterance_intent=review_intent,
            next_state=LessonState.REVIEW,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            offer_actions=tuple(offers),
        )
        return self._record_decision(session, decision)

    def _finish_independent_check(self, session: LessonSession) -> dict[str, object]:
        assert session.active_segment is not None
        piece = self.pieces_by_id[session.active_segment.piece_id]
        indexed_notes, _, _ = slice_segment_notes(piece, session.active_segment)
        target_notes = tuple(n for _, n in indexed_notes)

        alignment = align_sequences_v1(target_notes, session.independent_notes)
        assert session.independent_block is not None
        block_res = session.independent_block.record_attempt(alignment, hints_used=0, disconnected=False)
        passed_run = alignment.meets_threshold()
        block_passed = block_res.get("block_status") == "INDEPENDENT_PASSED"
        session.last_independent_result = {
            "alignment": alignment.to_dict(),
            "block": block_res,
            "passed_90": passed_run,
        }

        unit_id = session.unit_ids[session.unit_index]
        if block_passed and session.unresolved_skill_id == unit_id:
            session.unresolved_skill_id = None
        elif not passed_run:
            session.unresolved_skill_id = unit_id

        if self.profile_store is not None:
            al_dict = alignment.to_dict()
            notes_meta = [
                {"spelling": n.spelling, "pitch": n.pitch, "clef": piece.clef}
                for n in target_notes
            ]
            self.profile_store.record_attempt(
                session.profile_id,
                attempt_id=f"pl-ind-{uuid.uuid4().hex[:10]}",
                lesson_id="lesson_mary_v1",
                lesson_version=piece.revision,
                piece_id=piece.id,
                phrase_id=session.active_segment.phrase_id,
                step_id=unit_id,
                mode="independent_test",
                effective_mode="independent_test",
                accuracy_ratio=str(al_dict.get("accuracy_ratio")),
                accuracy_percent=float(al_dict.get("accuracy_percent", 0.0)),
                meets_90=passed_run,
                wrong_count=int(al_dict.get("substitutions", 0)),
                missing_count=int(al_dict.get("deletions", 0)),
                extra_count=int(al_dict.get("insertions", 0)),
                hints_used=0,
                independent_block_passed=block_passed,
                notes_in_scope=notes_meta,
            )
            self.profile_store.record_skill_evidence(
                session.profile_id,
                piece_id=piece.id,
                piece_revision=piece.revision,
                segment_id=unit_id,
                skill_type="rhythm" if "rhythm" in unit_id else "pitch",
                independence_percent=float(al_dict.get("accuracy_percent", 0.0)),
                hint_level=HintLevel.H0.value,
                mastery_status="independent" if block_passed else ("guided" if passed_run else "needs_review"),
                succeeded=passed_run,
            )

        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        if passed_run:
            speech = dlg.render("independent_passed", learner_name=session.learner_name)
            intent = "independent_passed"
        else:
            speech = dlg.render("independent_retry")
            intent = "independent_retry"

        has_next = session.unit_index + 1 < len(session.unit_ids)
        if block_passed and has_next:
            session.pending_auto_action = "next_unit"
        elif passed_run and not block_passed:
            session.pending_auto_action = "start_independent"
        else:
            session.pending_auto_action = None

        offers: list[str] = ["start_independent", "continue_guided"]
        if has_next:
            offers.append("next_unit")
        offers.append("stop")

        self._save_checkpoint(session, reason="independent_check_recorded")
        decision = Decision(
            action="independent_review",
            target_segment=session.active_segment,
            hint_level=HintLevel.H0,
            tempo=self.config.demo_tempo_scale,
            reason_code="independent_check_evaluated",
            utterance_intent=intent,
            next_state=LessonState.REVIEW,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            offer_actions=tuple(offers),
        )
        return self._record_decision(session, decision)

    # -----------------------------------------------------------------------
    # Interruption & Navigation Handlers (§5, §6, §13)
    # -----------------------------------------------------------------------
    def _handle_pause(self, session: LessonSession) -> dict[str, object]:
        if session.state == LessonState.PAUSED:
            return self.get_state(session.profile_id)
        session.previous_state_before_interrupt = session.state
        token = self._next_token(session)
        dlg = self._dialogue_for(session.profile_id)
        text = dlg.render("paused")
        self._save_checkpoint(session, reason="paused")
        decision = Decision(
            action="pause_lesson",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="learner_paused",
            utterance_intent="paused",
            next_state=LessonState.PAUSED,
            directive=AudioDirective(
                generation_token=token,
                action="cancel_all",
                caption_text=text,
            ),
            offer_actions=("resume", "stop"),
        )
        return self._record_decision(session, decision)

    def _handle_resume(self, session: LessonSession) -> dict[str, object]:
        if session.state != LessonState.PAUSED:
            return self.get_state(session.profile_id)
        prev = session.previous_state_before_interrupt or LessonState.GUIDED_PLAY
        session.previous_state_before_interrupt = None
        session.last_activity_s = float(self._clock())
        if prev == LessonState.DEMONSTRATE:
            return self._begin_explain_and_demo(session, reason_code="resumed_demo")
        token = self._next_token(session)
        dlg = self._dialogue_for(session.profile_id)
        text = dlg.render("resumed")
        decision = Decision(
            action="resume_lesson",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="learner_resumed",
            utterance_intent="resumed",
            next_state=prev,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=text,
                speech_text=text,
            ),
            highlight_target_key=(prev != LessonState.INDEPENDENT_CHECK and session.hint_level.exposes_target_key),
        )
        return self._record_decision(session, decision)

    def _handle_disconnect(self, session: LessonSession) -> dict[str, object]:
        if session.state == LessonState.DISCONNECTED:
            return self.get_state(session.profile_id)
        session.previous_state_before_interrupt = session.state
        # Freeze scoring without marking failure (§13.6)
        if session.state == LessonState.INDEPENDENT_CHECK:
            session.independent_notes.clear()
        token = self._next_token(session)
        dlg = self._dialogue_for(session.profile_id)
        text = dlg.render("disconnected")
        self._save_checkpoint(session, reason="midi_disconnected")
        decision = Decision(
            action="freeze_on_disconnect",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="usb_midi_disconnected",
            utterance_intent="disconnected",
            next_state=LessonState.DISCONNECTED,
            directive=AudioDirective(
                generation_token=token,
                action="cancel_all",
                caption_text=text,
            ),
            offer_actions=("reconnect", "stop"),
        )
        return self._record_decision(session, decision)

    def _handle_reconnect(self, session: LessonSession) -> dict[str, object]:
        if session.state != LessonState.DISCONNECTED:
            return self.get_state(session.profile_id)
        prev = session.previous_state_before_interrupt or LessonState.GUIDED_PLAY
        session.previous_state_before_interrupt = None
        session.last_activity_s = float(self._clock())
        if prev == LessonState.DEMONSTRATE:
            return self._begin_explain_and_demo(session, reason_code="reconnected_demo")
        token = self._next_token(session)
        dlg = self._dialogue_for(session.profile_id)
        text = dlg.render("reconnected")
        decision = Decision(
            action="resume_after_reconnect",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="usb_midi_reconnected",
            utterance_intent="reconnected",
            next_state=prev,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=text,
                speech_text=text,
            ),
            highlight_target_key=(prev != LessonState.INDEPENDENT_CHECK and session.hint_level.exposes_target_key),
        )
        return self._record_decision(session, decision)

    def _handle_skip(self, session: LessonSession) -> dict[str, object]:
        # Skipped unit remains unverified, NEVER marked mastered (§6, T09)
        unit_id = session.unit_ids[session.unit_index]
        if unit_id not in session.skipped_units and unit_id not in session.completed_units:
            session.skipped_units.append(unit_id)
        session.unresolved_skill_id = unit_id
        if self.profile_store is not None and session.active_segment is not None:
            self.profile_store.record_skill_evidence(
                session.profile_id,
                piece_id=session.active_segment.piece_id,
                piece_revision=session.active_segment.piece_revision,
                segment_id=unit_id,
                hint_level=session.hint_level.value,
                mastery_status="unverified",
                succeeded=False,
            )
        session.parent_segment_before_targeted = None
        session.targeted_cycles_used = 0
        session.targeted_clean_successes = 0
        return self._advance_to_next_unit(session, skipped=True)

    def _handle_skip_review(self, session: LessonSession) -> dict[str, object]:
        """Allow returning learner to skip initial review and move directly to the next new goal (§10)."""
        session.review_unit_id = None
        session.parent_segment_before_targeted = None
        session.targeted_cycles_used = 0
        session.targeted_clean_successes = 0
        return self._advance_to_next_unit(session, skipped=True)

    def _transition_to_next_piece(self, session: LessonSession, piece_id: str) -> dict[str, object]:
        """Seamlessly lead the learner from a finished piece into the next canonical PieceV1."""
        new_units = self.units_for_piece(piece_id)
        session.unit_ids = new_units
        session.unit_index = 0
        _, seg, _ = self._step_to_segment(new_units[0])
        session.active_segment = seg
        session.active_attempt = None
        session.parent_segment_before_targeted = None
        session.targeted_cycles_used = 0
        session.targeted_clean_successes = 0
        self._save_checkpoint(session, reason=f"advance_to_piece_{piece_id}")
        return self._begin_explain_and_demo(session, reason_code=f"advance_to_piece_{piece_id}")

    def _advance_to_next_unit(self, session: LessonSession, *, skipped: bool) -> dict[str, object]:
        if session.unit_index + 1 >= len(session.unit_ids):
            return self._handle_stop(session)

        session.unit_index += 1
        next_step_id = session.unit_ids[session.unit_index]
        _, seg, _ = self._step_to_segment(next_step_id)
        session.active_segment = seg
        session.active_attempt = None
        session.parent_segment_before_targeted = None
        session.targeted_cycles_used = 0
        session.targeted_clean_successes = 0
        self._save_checkpoint(session, reason="skipped_unit" if skipped else "next_unit")

        if skipped:
            dlg = self._dialogue_for(session.profile_id)
            token = self._next_token(session)
            piece = self.pieces_by_id[seg.piece_id]
            indexed_notes, _, _ = slice_segment_notes(piece, seg)
            speech = dlg.render("skipped", next_goal_label=seg.label)
            decision = Decision(
                action="skip_and_demonstrate",
                target_segment=seg,
                hint_level=session.hint_level,
                tempo=self.config.demo_tempo_scale,
                reason_code="learner_skipped_unit",
                utterance_intent="skipped",
                next_state=LessonState.DEMONSTRATE,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak_then_demo",
                    caption_text=speech,
                    speech_text=speech,
                    demo_tempo_scale=self.config.demo_tempo_scale,
                    demo_event_indices=tuple(idx for idx, _ in indexed_notes),
                ),
            )
            return self._record_decision(session, decision)

        return self._begin_explain_and_demo(session, reason_code="advance_to_next_unit")

    # -----------------------------------------------------------------------
    # Phase 3: Constrained Voice Commands & Gradual Rhythm Instruction (§9, §11)
    # -----------------------------------------------------------------------
    def _handle_voice_command(self, session: LessonSession, event: dict[str, Any], now: float) -> dict[str, object]:
        if session.state in {LessonState.DISCONNECTED, LessonState.END}:
            return self.get_state(session.profile_id, ignored=True, ignore_reason=f"voice_blocked_in_{session.state.value}")

        # Acoustic-feedback guard (§11): NEVER let teacher speech/demo trigger voice commands!
        if bool(event.get("during_teacher_speech", False)) or session.state in {
            LessonState.GREETING,
            LessonState.EXPLAIN,
            LessonState.DEMONSTRATE,
        }:
            return self.get_state(
                session.profile_id,
                ignored=True,
                ignore_reason="voice_blocked_during_teacher_audio",
            )

        transcript = str(event.get("transcript") or "")
        parsed = parse_english_voice_command(transcript)
        session.last_voice_parse = parsed.to_dict()

        if parsed.status == "matched" and parsed.action:
            # Dispatch to the exact same authoritative handler as its UI button equivalent!
            return self.handle_event(session.profile_id, {"event_type": parsed.action})

        if parsed.clarification_text:
            dlg = self._dialogue_for(session.profile_id)
            token = self._next_token(session)
            text = dlg.render("voice_clarify", clarification_text=parsed.clarification_text)
            decision = Decision(
                action="clarify_voice_command",
                target_segment=session.active_segment,
                hint_level=session.hint_level,
                tempo=self.config.demo_tempo_scale,
                reason_code=f"voice_{parsed.status}",
                utterance_intent="voice_clarify",
                next_state=session.state,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak",
                    caption_text=text,
                    speech_text=text,
                ),
            )
            return self._record_decision(session, decision)

        return self.get_state(session.profile_id, ignored=True, ignore_reason="voice_empty")

    def _handle_explain_again(self, session: LessonSession) -> dict[str, object]:
        if session.active_segment is None:
            return self.get_state(session.profile_id)
        piece = self.pieces_by_id[session.active_segment.piece_id]
        indexed_notes, _, _ = slice_segment_notes(piece, session.active_segment)
        first_note = indexed_notes[0][1] if indexed_notes else None
        contour = describe_melodic_contour([n for _, n in indexed_notes])
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        speech = dlg.render(
            "explain_again",
            contour=contour,
            first_pitch=first_note.pitch if first_note else None,
            first_finger=first_note.fingering if first_note else None,
        )
        decision = Decision(
            action="explain_again_and_slow_demo",
            target_segment=session.active_segment,
            hint_level=session.hint_level.restored_one(),
            tempo=self.config.slow_demo_tempo_scale,
            reason_code="learner_requested_explanation",
            utterance_intent="explain_again",
            next_state=LessonState.DEMONSTRATE,
            directive=AudioDirective(
                generation_token=token,
                action="speak_then_demo",
                caption_text=speech,
                speech_text=speech,
                demo_tempo_scale=self.config.slow_demo_tempo_scale,
                demo_event_indices=tuple(idx for idx, _ in indexed_notes),
            ),
            highlight_target_key=True,
            offer_actions=("pause", "skip", "stop"),
        )
        session.hint_level = decision.hint_level
        return self._record_decision(session, decision)

    def _handle_ask_finger(self, session: LessonSession) -> dict[str, object]:
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        # Never leak hints during independent check (H0)!
        if session.state == LessonState.INDEPENDENT_CHECK:
            speech = dlg.render("ask_finger", blocked_independent=True)
            decision = Decision(
                action="finger_hint_blocked_independent",
                target_segment=session.active_segment,
                hint_level=HintLevel.H0,
                tempo=self.config.demo_tempo_scale,
                reason_code="independent_no_hints",
                utterance_intent="ask_finger",
                next_state=LessonState.INDEPENDENT_CHECK,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak",
                    caption_text=speech,
                    speech_text=speech,
                ),
                highlight_target_key=False,
                offer_actions=("finish_independent", "pause", "stop"),
            )
            return self._record_decision(session, decision)

        expected_note = None
        if session.active_attempt is not None and session.active_attempt.current_pair is not None:
            expected_note = session.active_attempt.current_pair[1]
        elif session.active_segment is not None:
            piece = self.pieces_by_id[session.active_segment.piece_id]
            indexed_notes, _, _ = slice_segment_notes(piece, session.active_segment)
            if indexed_notes:
                expected_note = indexed_notes[0][1]

        speech = dlg.render(
            "ask_finger",
            expected_pitch=expected_note.pitch if expected_note else None,
            expected_finger=expected_note.fingering if expected_note else None,
        )
        decision = Decision(
            action="provide_suggested_finger",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="learner_asked_finger",
            utterance_intent="ask_finger",
            next_state=session.state,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            highlight_target_key=session.hint_level.exposes_target_key,
        )
        return self._record_decision(session, decision)

    def _handle_extend_hesitation(self, session: LessonSession, now: float) -> dict[str, object]:
        # Grant extra quiet grace time without nagging (§11)
        session.last_activity_s = now + self.config.hesitation_timeout_s
        if session.active_attempt is not None:
            session.active_attempt.hesitation_prompted = False
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        speech = dlg.render("extend_hesitation")
        decision = Decision(
            action="extend_hesitation_grace",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="learner_asked_for_moment",
            utterance_intent="extend_hesitation",
            next_state=session.state,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            highlight_target_key=(session.state != LessonState.INDEPENDENT_CHECK and session.hint_level.exposes_target_key),
        )
        return self._record_decision(session, decision)

    def _handle_increase_challenge(self, session: LessonSession) -> dict[str, object]:
        if session.state == LessonState.INDEPENDENT_CHECK:
            return self.get_state(session.profile_id)
        if session.hint_level in {HintLevel.H3, HintLevel.H2}:
            session.hint_level = session.hint_level.faded_one()
            if session.active_attempt is not None:
                session.active_attempt.hint_level = session.hint_level
            dlg = self._dialogue_for(session.profile_id)
            token = self._next_token(session)
            speech = dlg.render("increase_challenge", to_independent=False)
            decision = Decision(
                action="reduce_hints_for_challenge",
                target_segment=session.active_segment,
                hint_level=session.hint_level,
                tempo=self.config.demo_tempo_scale,
                reason_code="learner_requested_challenge",
                utterance_intent="increase_challenge",
                next_state=session.state,
                directive=AudioDirective(
                    generation_token=token,
                    action="speak",
                    caption_text=speech,
                    speech_text=speech,
                ),
                highlight_target_key=session.hint_level.exposes_target_key,
            )
            return self._record_decision(session, decision)
        # Already at H1 -> transition directly to hint-free independent check!
        return self._begin_independent_check(session)

    def _handle_set_energy_mode(self, session: LessonSession, event: dict[str, Any]) -> dict[str, object]:
        mode = normalize_energy_mode(str(event.get("energy_mode") or "calm"))
        session.pace.energy_mode = mode
        if mode == "short":
            session.target_session_minutes = 5
        elif self.profile_store is not None:
            prefs = self.profile_store.get_preferences(session.profile_id)
            session.target_session_minutes = int(prefs.get("lesson_length_min") or self.config.session_target_minutes)
        if self.profile_store is not None:
            self.profile_store.update_preferences(session.profile_id, energy_mode=mode)
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        speech = dlg.render("energy_mode_updated", energy_mode=mode)
        decision = Decision(
            action="update_energy_mode",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=session.pace.recommended_demo_tempo(self.config.demo_tempo_scale, self.config.slow_demo_tempo_scale),
            reason_code=f"energy_mode_{mode}",
            utterance_intent="energy_mode_updated",
            next_state=session.state,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            highlight_target_key=(session.state != LessonState.INDEPENDENT_CHECK and session.hint_level.exposes_target_key),
        )
        return self._record_decision(session, decision)

    def _handle_start_rhythm_pulse(self, session: LessonSession, now: float) -> dict[str, object]:
        """Gradual rhythm stage 1: 4-beat steady pulse exercise before full-tempo melody (§9)."""
        session.rhythm_stage = "pulse_warmup"
        session.pulse_tap_times_s = []
        session.last_pulse_evidence = None
        session.last_activity_s = now
        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        speech = dlg.render("rhythm_pulse_intro")
        decision = Decision(
            action="start_rhythm_pulse_warmup",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=0.75,
            reason_code="gradual_rhythm_stage_1_pulse",
            utterance_intent="rhythm_pulse_intro",
            next_state=LessonState.GUIDED_PLAY,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            offer_actions=("pause", "skip", "stop"),
        )
        return self._record_decision(session, decision)

    def _handle_pulse_tap(self, session: LessonSession, event: dict[str, Any], now: float) -> dict[str, object]:
        """Evaluate a 4-tap key-based pulse warm-up using the existing 0.25-beat tolerance (§9)."""
        if session.rhythm_stage != "pulse_warmup":
            return self.get_state(session.profile_id, ignored=True, ignore_reason="not_in_pulse_warmup")

        tap_time = float(event.get("onset_s") if event.get("onset_s") is not None else now)
        session.pulse_tap_times_s.append(tap_time)
        session.last_activity_s = now

        if len(session.pulse_tap_times_s) < 4:
            return self.get_state(session.profile_id)

        # Evaluate inter-onset intervals against slow pulse tempo (0.75x of 80 BPM -> 60 BPM = 1.0s/beat)
        piece = self.pieces_by_id.get(session.active_segment.piece_id) if session.active_segment else None
        base_bpm = float(piece.tempo_bpm) if piece else 80.0
        target_spb = 60.0 / (base_bpm * 0.75)
        intervals = [
            session.pulse_tap_times_s[i + 1] - session.pulse_tap_times_s[i]
            for i in range(len(session.pulse_tap_times_s) - 1)
        ]
        dev_beats = [abs(iv - target_spb) / target_spb for iv in intervals]
        mean_dev = round(sum(dev_beats) / len(dev_beats), 4)
        within_tolerance = all(d <= 0.25 for d in dev_beats)

        session.last_pulse_evidence = {
            "taps_recorded": len(session.pulse_tap_times_s),
            "target_bpm": round(base_bpm * 0.75, 1),
            "tolerance_beats": 0.25,
            "mean_abs_deviation_beats": mean_dev,
            "within_tolerance": within_tolerance,
            "timing_mastery_claimed": False,  # Warm-up pulse alone NEVER claims full-melody timing mastery (§9)
        }
        session.rhythm_stage = "slow_phrase" if within_tolerance else "pulse_warmup"
        session.pulse_tap_times_s = []
        session.pending_auto_action = "continue_guided" if within_tolerance else None

        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        speech = dlg.render("rhythm_pulse_complete", pulse_steady=within_tolerance)
        decision = Decision(
            action="rhythm_pulse_review",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=0.70 if within_tolerance else 0.75,
            reason_code="pulse_steady_advance" if within_tolerance else "pulse_needs_steadiness",
            utterance_intent="rhythm_pulse_complete",
            next_state=LessonState.REVIEW,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=speech,
                speech_text=speech,
            ),
            offer_actions=("continue_guided", "start_rhythm_pulse", "stop"),
        )
        return self._record_decision(session, decision)

    def _handle_stop(self, session: LessonSession) -> dict[str, object]:
        token = self._next_token(session)
        dlg = self._dialogue_for(session.profile_id)
        achieved = (
            ", ".join(_ENGLISH_UNIT_LABELS.get(u, u) for u in session.completed_units)
            if session.completed_units
            else "today's warm-up"
        )
        next_label = session.active_segment.label if session.active_segment else "a brief review"
        summary_text = dlg.render(
            "session_summary",
            learner_name=session.learner_name,
            achieved_label=achieved,
            next_goal_label=next_label,
        )
        self._save_checkpoint(session, reason="session_ended", ended=True)
        decision = Decision(
            action="end_lesson_summary",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="learner_stopped",
            utterance_intent="session_summary",
            next_state=LessonState.END,
            directive=AudioDirective(
                generation_token=token,
                action="cancel_all",
                caption_text=summary_text,
            ),
        )
        return self._record_decision(session, decision)

    def get_state(
        self,
        profile_id: str,
        *,
        ignored: bool = False,
        ignore_reason: str | None = None,
    ) -> dict[str, object]:
        session = self._sessions.get(profile_id)
        if session is None:
            plan_doc = self.get_lesson_plan(profile_id)
            return {
                "active": False,
                "teacher_name": plan_doc.get("teacher_name", self.config.teacher_name),
                "state": LessonState.IDLE.value,
                "ignored": ignored,
                "ignore_reason": ignore_reason,
                "plan": plan_doc,
            }

        expected_event_index: int | None = None
        expected_note: dict[str, object] | None = None
        guided_progress: dict[str, object] | None = None
        if session.active_attempt is not None:
            att = session.active_attempt
            guided_progress = {
                "cursor": att.cursor,
                "total": len(att.indexed_notes),
                "metrics": att.metrics.to_dict(),
                "is_targeted": att.is_targeted,
                "target_highlighted": att.target_highlighted_at_pos,
            }
            if att.current_pair is not None:
                ev_idx, n = att.current_pair
                expected_event_index = ev_idx
                expected_note = {
                    "event_index": ev_idx,
                    "pitch": n.pitch,
                    "spelling": n.spelling,
                    "friendly_name": friendly_pitch_name(n.pitch),
                    "fingering": n.fingering,
                }

        return {
            "active": session.state != LessonState.END,
            "session_id": session.session_id,
            "profile_id": session.profile_id,
            "teacher_name": self._dialogue_for(profile_id).teacher_name,
            "learner_name": session.learner_name,
            "state": session.state.value,
            "generation_token": session.generation_token,
            "unit_index": session.unit_index,
            "unit_count": len(session.unit_ids),
            "current_unit_id": session.unit_ids[min(session.unit_index, len(session.unit_ids) - 1)],
            "hint_level": session.hint_level.value,
            "active_segment": session.active_segment.to_dict() if session.active_segment else None,
            "expected_event_index": expected_event_index,
            "expected_note": expected_note,
            "guided_progress": guided_progress,
            "last_guided_metrics": session.last_guided_metrics,
            "last_independent_result": session.last_independent_result,
            "completed_units": list(session.completed_units),
            "skipped_units": list(session.skipped_units),
            "decision": session.last_decision.to_dict() if session.last_decision else None,
            "checkpoint": session.checkpoint,
            "dialogue_log": list(session.dialogue_log[-10:]),
            "last_voice_parse": session.last_voice_parse,
            "rhythm_stage": session.rhythm_stage,
            "last_pulse_evidence": session.last_pulse_evidence,
            "timing_mastery_claimed": False,  # Never claim timing mastery from untimed exercises (§9)
            "adaptation": session.pace.to_dict(base_timeout_s=self.config.hesitation_timeout_s),
            "pending_auto_action": session.pending_auto_action,
            "config": self.config.to_dict(),
            "ignored": ignored,
            "ignore_reason": ignore_reason,
        }
