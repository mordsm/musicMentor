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
from app.teacher_v1.dialogue import DialogueGenerator, describe_melodic_contour, friendly_pitch_name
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

_ENGLISH_UNIT_LABELS: dict[str, str] = {
    "step_single_note": "the first four notes: middle C, D, E, and G",
    "step_short_seq": "the four-note opening motif",
    "step_phrase_1": "the first phrase of Mary Had a Little Lamb",
    "step_phrase_2": "the second phrase with G",
    "step_phrase_3": "the third phrase with four steady E notes",
    "step_phrase_4": "the closing phrase back to middle C",
    "step_full_no_tempo": "the complete melody at your own pace",
    "step_full_with_tempo": "the complete melody with a steady beat",
}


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

    def _phrase_note_count(self, piece: PieceV1, phrase_id: str | None) -> int:
        events, _, _ = slice_piece_events(piece, phrase_id)
        return sum(1 for ev in events if isinstance(ev, NoteContentEvent))

    def _save_checkpoint(self, session: LessonSession, *, reason: str) -> None:
        session.checkpoint = {
            "session_id": session.session_id,
            "profile_id": session.profile_id,
            "state": session.state.value,
            "unit_index": session.unit_index,
            "unit_id": session.unit_ids[min(session.unit_index, len(session.unit_ids) - 1)],
            "hint_level": session.hint_level.value,
            "completed_units": list(session.completed_units),
            "skipped_units": list(session.skipped_units),
            "reason": reason,
        }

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
        start_step_id: str | None = None,
        is_returning: bool | None = None,
        teacher_name: str | None = None,
    ) -> dict[str, object]:
        """Start (or restart) an authoritative Private Lesson for one isolated learner."""
        learner_name = profile_id
        returning = bool(is_returning)
        if self.profile_store is not None:
            prof = self.profile_store.get_profile(profile_id)
            learner_name = str(prof.get("display_name") or profile_id)
            if is_returning is None:
                returning = len(prof.get("attempts", [])) > 0

        if teacher_name:
            self._dialogues[profile_id] = DialogueGenerator(teacher_name)
        else:
            self._dialogues[profile_id] = DialogueGenerator(self.config.teacher_name)
        dlg = self._dialogue_for(profile_id)

        units = unit_ids or tuple(s.step_id for s in self._steps)
        unit_idx = 0
        if start_step_id and start_step_id in units:
            unit_idx = units.index(start_step_id)

        now = float(self._clock())
        session = LessonSession(
            session_id=f"pl-{uuid.uuid4().hex[:10]}",
            profile_id=profile_id,
            learner_name=learner_name,
            state=LessonState.GREETING,
            unit_ids=units,
            unit_index=unit_idx,
            hint_level=self.config.default_guided_hint_level,
            last_activity_s=now,
            started_at_s=now,
        )
        self._sessions[profile_id] = session

        piece, seg, indexed_notes = self._step_to_segment(units[unit_idx])
        session.active_segment = seg
        token = self._next_token(session)

        if returning:
            greeting_text = dlg.render(
                "return_greeting",
                learner_name=learner_name,
                last_goal_label=seg.label,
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

        self._save_checkpoint(session, reason="lesson_started")
        decision = Decision(
            action="greet_and_plan",
            target_segment=seg,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="session_started",
            utterance_intent=intent,
            next_state=LessonState.GREETING,
            directive=AudioDirective(
                generation_token=token,
                action="speak",
                caption_text=greeting_text,
                speech_text=greeting_text,
            ),
            offer_actions=("pause", "skip", "stop"),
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

        demo_tempo = tempo_scale if tempo_scale is not None else (
            self.config.slow_demo_tempo_scale if slow_only else self.config.demo_tempo_scale
        )
        if slow_only:
            speech = dlg.render("demonstrate_slow")
            intent = "demonstrate_slow"
        else:
            contour = describe_melodic_contour([n for _, n in indexed_notes])
            speech = dlg.render("demonstrate", contour=contour)
            intent = "demonstrate"

        demo_indices = tuple(ev_idx for ev_idx, _ in indexed_notes)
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
        session.active_attempt = attempt
        session.last_activity_s = float(self._clock())

        first_note = indexed_notes[0][1] if indexed_notes else None
        handoff_text = dlg.render(
            "handoff",
            first_pitch=first_note.pitch if first_note else None,
            first_finger=first_note.fingering if (first_note and session.hint_level.exposes_fingering) else None,
            show_first_cue=session.hint_level.exposes_note_names,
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

        if event_type == "repeat_demo":
            return self._begin_explain_and_demo(session, slow_only=False, reason_code="learner_requested_repeat")

        if event_type == "slower_demo":
            return self._begin_explain_and_demo(session, slow_only=True, reason_code="learner_requested_slower")

        if event_type == "start_independent":
            return self._begin_independent_check(session)

        if event_type == "next_unit":
            return self._advance_to_next_unit(session, skipped=False)

        if event_type == "continue_guided":
            return self._handoff_to_play(session, is_targeted=False)

        if event_type == "speech_complete":
            if session.state == LessonState.GREETING:
                return self._begin_explain_and_demo(session, reason_code="greeting_finished")
            return self.get_state(profile_id)

        if event_type == "demo_complete":
            if session.state == LessonState.DEMONSTRATE:
                is_targeted = session.parent_segment_before_targeted is not None
                return self._handoff_to_play(session, is_targeted=is_targeted)
            return self.get_state(profile_id)

        if event_type == "hesitation_tick":
            if session.state not in {LessonState.READY, LessonState.GUIDED_PLAY, LessonState.TARGETED_PRACTICE}:
                return self.get_state(profile_id, ignored=True, ignore_reason="hesitation_not_applicable")
            if session.active_attempt is None:
                return self.get_state(profile_id)
            idle_s = max(0.0, now - session.last_activity_s)
            outcome = evaluate_hesitation(session.active_attempt, idle_seconds=idle_s, config=self.config)
            if outcome is None:
                return self.get_state(profile_id)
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
        dlg = self._dialogue_for(session.profile_id)

        # Case 1: Trigger 2-3 note targeted micro-segment isolation (§6)
        if outcome.trigger_targeted_segment is not None:
            if session.parent_segment_before_targeted is None:
                session.parent_segment_before_targeted = session.active_segment
            session.targeted_cycles_used += 1
            session.targeted_clean_successes = 0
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

        # Case 4: Mid-phrase correct (silent) or corrective cue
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
        speech = dlg.render(outcome.utterance_intent, **outcome.utterance_ctx)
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

        # Fade one hint level on clean 100% first-pass run (down to H1 in guided)
        if attempt.metrics.wrong_attempts_count == 0 and session.hint_level in {HintLevel.H3, HintLevel.H2}:
            session.hint_level = session.hint_level.faded_one()

        token = self._next_token(session)
        speech = dlg.render(
            "guided_complete",
            learner_name=session.learner_name,
            goal_label=session.active_segment.label if session.active_segment else "that phrase",
            first_pass_percent=metrics_dict.get("first_pass_percent"),
        )
        has_next = session.unit_index + 1 < len(session.unit_ids)
        offers: list[str] = ["start_independent", "continue_guided"]
        if has_next:
            offers.append("next_unit")
        offers.append("stop")

        decision = Decision(
            action="guided_review",
            target_segment=session.active_segment,
            hint_level=session.hint_level,
            tempo=self.config.demo_tempo_scale,
            reason_code="guided_completed_without_90_gate",
            utterance_intent="guided_complete",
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
        session.last_independent_result = {
            "alignment": alignment.to_dict(),
            "block": block_res,
            "passed_90": passed_run,
        }

        dlg = self._dialogue_for(session.profile_id)
        token = self._next_token(session)
        if passed_run:
            speech = dlg.render("independent_passed", learner_name=session.learner_name)
            intent = "independent_passed"
        else:
            speech = dlg.render("independent_retry")
            intent = "independent_retry"

        has_next = session.unit_index + 1 < len(session.unit_ids)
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
        session.parent_segment_before_targeted = None
        session.targeted_cycles_used = 0
        session.targeted_clean_successes = 0
        return self._advance_to_next_unit(session, skipped=True)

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
        self._save_checkpoint(session, reason="session_ended")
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
            return {
                "active": False,
                "teacher_name": self.config.teacher_name,
                "state": LessonState.IDLE.value,
                "ignored": ignored,
                "ignore_reason": ignore_reason,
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
            "config": self.config.to_dict(),
            "ignored": ignored,
            "ignore_reason": ignore_reason,
        }
