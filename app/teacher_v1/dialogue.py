"""Emma persona: intent-based English dialogue templates with recent-utterance suppression (§4)."""

from __future__ import annotations

from collections import deque
from typing import Sequence

from app.content.schema import NoteContentEvent

_SOLFEGE_NAMES = (
    "Do",
    "Do sharp",
    "Re",
    "Re sharp",
    "Mi",
    "Fa",
    "Fa sharp",
    "Sol",
    "Sol sharp",
    "La",
    "La sharp",
    "Si",
)


def friendly_pitch_name(pitch: int, *, include_middle_c: bool = True) -> str:
    """Natural spoken Solfege pitch name ('middle Do', 'Re', 'Mi', 'Sol', 'high Do') (§4)."""
    if not 0 <= pitch <= 127:
        return f"MIDI note {pitch}"
    if include_middle_c and pitch == 60:
        return "middle Do"
    if pitch == 72:
        return "high Do"
    return _SOLFEGE_NAMES[pitch % 12]


def describe_melodic_contour(notes: Sequence[NoteContentEvent]) -> str:
    """Describe actual melodic shape from PieceV1 notes (never fabricated!)."""
    if len(notes) < 2:
        return "Listen to the sound of this note."
    diffs = [notes[i + 1].pitch - notes[i].pitch for i in range(len(notes) - 1)]
    has_up = any(d > 0 for d in diffs)
    has_down = any(d < 0 for d in diffs)
    if has_up and not has_down:
        return f"Notice how the notes step up from {friendly_pitch_name(notes[0].pitch)}."
    if has_down and not has_up:
        return f"Notice how the notes move down from {friendly_pitch_name(notes[0].pitch)}."
    if diffs[0] < 0 and any(d > 0 for d in diffs[1:]):
        return "Notice how the notes go down and come back up."
    if diffs[0] > 0 and any(d < 0 for d in diffs[1:]):
        return "Notice how the notes rise and settle back down."
    return "Listen to how the notes connect evenly."


class DialogueGenerator:
    """Intent-based natural English phrase generator with repetition suppression (§4).

    Guarantees:
    - Never announces step numbers aloud by default.
    - Never claims to observe fingers, posture, tension, or emotions from MIDI.
    - Suggested fingering is always phrased as instruction ("try finger 2"), never measurement.
    """

    def __init__(self, teacher_name: str = "Emma", *, history_size: int = 5) -> None:
        self.teacher_name = teacher_name.strip() or "Emma"
        self._recent: deque[str] = deque(maxlen=history_size)

    def _pick(self, variants: Sequence[str]) -> str:
        for text in variants:
            if text not in self._recent:
                self._recent.append(text)
                return text
        chosen = variants[0]
        self._recent.append(chosen)
        return chosen

    def _clean_learner_name(self, learner_name: str | None) -> str | None:
        if not learner_name:
            return None
        cleaned = learner_name.strip()
        # Avoid speaking raw default Hebrew placeholder "לומד 1" in English sentences
        if not cleaned or cleaned.startswith("לומד"):
            return None
        return cleaned

    def render(self, intent: str, **ctx: object) -> str:
        name = self._clean_learner_name(ctx.get("learner_name") if isinstance(ctx.get("learner_name"), str) else None)
        name_prefix = f"{name}, " if name else ""
        name_suffix = f", {name}" if name else ""
        teacher = self.teacher_name

        if intent == "first_greeting":
            finger_note = (
                " For your right hand, thumb is finger 1 and pinky is finger 5."
                if ctx.get("explain_fingers", False)
                else ""
            )
            return self._pick(
                [
                    f"Hi{name_suffix}. I'm {teacher}. Let's learn a short melody together.{finger_note}",
                    f"Welcome{name_suffix}. I'm {teacher}, and we'll take this melody one calm phrase at a time.{finger_note}",
                ]
            )

        if intent == "return_greeting":
            last_label = str(ctx.get("last_goal_label") or "the opening phrase")
            return self._pick(
                [
                    f"Welcome back{name_suffix}. Last time we worked on {last_label}. Let's see what you remember.",
                    f"Good to see you again{name_suffix}. Let's warm up with {last_label}.",
                ]
            )

        if intent == "resume_checkpoint":
            goal_label = str(ctx.get("goal_label") or "the phrase we were practicing")
            return self._pick(
                [
                    f"Welcome back{name_suffix}. Let's pick up right where we left off on {goal_label}.",
                    f"Good to have you back{name_suffix}. We'll continue from {goal_label}.",
                ]
            )

        if intent == "explain_goal":
            goal_label = str(ctx.get("goal_label") or "this short phrase")
            return self._pick(
                [
                    f"Let's work on {goal_label}. Listen first, and then you'll play.",
                    f"Next we'll practice {goal_label}. I'll play it once so you can hear how it flows.",
                ]
            )

        if intent == "demonstrate":
            contour = str(ctx.get("contour") or "Listen to how the notes connect.")
            depth = str(ctx.get("depth") or "balanced")
            if depth == "concise":
                return self._pick(["Listen once.", "Here it is."])
            if depth == "detailed":
                return self._pick(
                    [
                        f"Listen calmly first. {contour} Follow the moving blue marker on the staff as you listen.",
                        f"Here's how it flows. {contour} Notice the starting key and direction before you play.",
                    ]
                )
            return self._pick(
                [
                    f"Listen first. {contour}",
                    f"Here's how it sounds. {contour}",
                ]
            )

        if intent == "demonstrate_slow":
            return self._pick(
                [
                    "Let's hear that a little slower.",
                    "Listen once more at a calmer pace.",
                ]
            )

        if intent == "handoff":
            first_pitch = ctx.get("first_pitch")
            first_finger = ctx.get("first_finger")
            show_cue = bool(ctx.get("show_first_cue", True))
            depth = str(ctx.get("depth") or "balanced")
            if show_cue and isinstance(first_pitch, int):
                note_word = friendly_pitch_name(first_pitch)
                finger_part = f" with finger {first_finger}" if first_finger else ""
                if depth == "concise":
                    short_finger = f", finger {first_finger}" if first_finger else ""
                    return self._pick([f"Your turn — {note_word}{short_finger}.", f"Go ahead: {note_word}{short_finger}."])
                if depth == "detailed":
                    return self._pick(
                        [
                            f"Now it's your turn, no rush at all. Place finger {first_finger or 1} on {note_word} and take it one note at a time.",
                            f"Whenever you're ready, begin calmly on {note_word}{finger_part}. The screen will wait for each note.",
                        ]
                    )
                return self._pick(
                    [
                        f"Now it's your turn. Start on {note_word}{finger_part}.",
                        f"Your turn. Begin with {note_word}{finger_part}.",
                    ]
                )
            return self._pick(["Now it's your turn.", "Whenever you're ready, go ahead and play."])

        if intent == "correction_first":
            played = friendly_pitch_name(int(ctx["played_pitch"]))
            expected = friendly_pitch_name(int(ctx["expected_pitch"]))
            direction = "to the left" if int(ctx["played_pitch"]) > int(ctx["expected_pitch"]) else "to the right"
            depth = str(ctx.get("depth") or "balanced")
            if depth == "concise":
                return self._pick([f"{played} — {expected} {direction}, go on.", f"Play {expected} {direction}, go on."])
            if depth == "detailed":
                return self._pick(
                    [
                        f"That key was {played}. Move calmly {direction} to {expected}, and keep playing from there.",
                        f"You landed on {played}. Find {expected} {direction} and continue smoothly.",
                    ]
                )
            return self._pick(
                [
                    f"That was {played}. Play {expected} {direction}, then keep going.",
                    f"You played {played}. Move {direction} to {expected} and continue.",
                ]
            )

        if intent == "correction_second":
            expected = friendly_pitch_name(int(ctx["expected_pitch"]))
            finger = ctx.get("expected_finger")
            finger_part = f" using finger {finger}" if finger and ctx.get("allow_finger", True) else ""
            return self._pick(
                [
                    f"Look at the highlighted key on screen. Play {expected}{finger_part}, then keep going.",
                    f"I've highlighted {expected} for you. Play it{finger_part} and continue.",
                ]
            )

        if intent == "targeted_isolation":
            note_names = str(ctx.get("segment_notes_text") or "these two notes")
            return self._pick(
                [
                    f"Let's work on just {note_names} slowly first.",
                    f"Let's isolate {note_names} at a slower pace so that transition feels easy.",
                ]
            )

        if intent == "recovery":
            next_pitch = ctx.get("next_pitch")
            if isinstance(next_pitch, int):
                next_word = friendly_pitch_name(next_pitch)
                return self._pick(
                    [
                        f"Good — next is {next_word}, keep going.",
                        f"That's it — continue with {next_word}.",
                        f"Nice — now {next_word}, keep playing.",
                    ]
                )
            return self._pick(
                [
                    "Good, keep going.",
                    "That's it, continue.",
                    "Nice—keep playing.",
                ]
            )

        if intent == "fade_hints":
            return self._pick(
                [
                    "Let's try that again with fewer highlights on screen.",
                    "You're getting comfortable with this. Let's reduce the visual hints and reconnect the phrase.",
                ]
            )

        if intent == "hesitation":
            return self._pick(
                [
                    "Take your time. Would another demonstration help?",
                    "No rush at all. You can play whenever you're ready, or hear it again.",
                ]
            )

        if intent == "bounded_break_offer":
            return self._pick(
                [
                    "Let's pause that tricky spot for a moment. You can try it slower, skip ahead, or take a short break.",
                    "That transition needs a breather. Would you like a slower demo, or shall we move on and come back later?",
                ]
            )

        if intent == "guided_complete":
            goal_label = str(ctx.get("goal_label") or "that phrase")
            next_label = ctx.get("next_goal_label")
            fp_pct = ctx.get("first_pass_percent")
            had_mistakes = bool(ctx.get("had_mistakes", False))
            if had_mistakes:
                mistake_summary = str(ctx.get("mistake_summary") or "").strip()
                if mistake_summary:
                    return self._pick(
                        [
                            f"Almost clean on {goal_label}, with a slip on {mistake_summary}. Let's play it once more cleanly before moving on.",
                            f"Good finish on {goal_label}, though there was a slip on {mistake_summary}. Let's repeat this section cleanly before advancing.",
                        ]
                    )
                return self._pick(
                    [
                        f"You finished {goal_label}, with a mistake along the way. Let's play it once more cleanly before moving on.",
                        f"Good recovery on {goal_label}. Let's run through it one more time smoothly without mistakes before advancing.",
                    ]
                )
            next_bridge = f" Next, let's move on to {next_label}." if next_label else ""
            if isinstance(fp_pct, (int, float)) and fp_pct >= 100.0:
                return self._pick(
                    [
                        f"Clean work{name_suffix}. You played {goal_label} smoothly from start to finish.{next_bridge}",
                        f"Well played{name_suffix}. Every note in {goal_label} landed cleanly.{next_bridge}",
                    ]
                )
            return self._pick(
                [
                    f"You finished {goal_label} and fixed the tricky spot.{next_bridge}",
                    f"Good work completing {goal_label}.{next_bridge}",
                ]
            )

        if intent == "offer_independent":
            return self._pick(
                [
                    "Ready to try it once on your own without hints?",
                    "Let's try an independent check—no highlights or interruptions while you play.",
                ]
            )

        if intent == "independent_passed":
            return self._pick(
                [
                    f"Solid playing{name_suffix}. You passed the independent check on your own.",
                    f"Well done{name_suffix}. That independent run met the mastery bar.",
                ]
            )

        if intent == "independent_retry":
            return self._pick(
                [
                    "Good try on your own. Let's do one quick guided run or try again whenever you're ready.",
                    "That was close. You can either try one more independent run or switch back to guided practice.",
                ]
            )

        if intent == "paused":
            return "Lesson paused. Click Resume whenever you're ready."

        if intent == "resumed":
            return "Welcome back. Whenever you're ready, go ahead."

        if intent == "disconnected":
            return "Your MIDI keyboard disconnected. Scoring is paused—reconnect your organ to continue safely."

        if intent == "reconnected":
            return "Your MIDI keyboard is back online. You can continue right where we left off."

        if intent == "skipped":
            next_label = str(ctx.get("next_goal_label") or "the next phrase")
            return f"Skipping ahead to {next_label}. We'll keep the earlier section marked for later review."

        if intent == "session_summary":
            achieved = str(ctx.get("achieved_label") or "today's practice")
            next_goal = str(ctx.get("next_goal_label") or "a brief review without hints")
            return f"{name_prefix}today you worked through {achieved}. Next time we'll start with {next_goal}."

        if intent == "explain_again":
            note_word = friendly_pitch_name(int(ctx["first_pitch"])) if isinstance(ctx.get("first_pitch"), int) else "the first note"
            finger = ctx.get("first_finger")
            finger_part = f" with right-hand finger {finger}" if finger else ""
            contour = str(ctx.get("contour") or "Take one note at a time.")
            return f"No problem. {contour} Start on {note_word}{finger_part}, and I'll demonstrate it slowly first."

        if intent == "ask_finger":
            if ctx.get("blocked_independent"):
                return "We're in an independent check right now, so hints are off. You can finish or pause anytime."
            note_word = friendly_pitch_name(int(ctx["expected_pitch"])) if isinstance(ctx.get("expected_pitch"), int) else "this note"
            finger = ctx.get("expected_finger")
            if finger:
                return f"For {note_word}, try right-hand finger {finger}."
            return f"There isn't a specific finger marked for {note_word}—use whichever finger feels comfortable."

        if intent == "extend_hesitation":
            return self._pick(
                [
                    "Of course—take all the time you need. Play whenever you're ready.",
                    "No rush at all. I'll wait quietly until you're ready.",
                ]
            )

        if intent == "increase_challenge":
            if ctx.get("to_independent"):
                return "Sounds good. Let's try an independent check with no hints."
            return "Good call. Let's reduce the visual hints on screen and try it again."

        if intent == "voice_clarify":
            return str(ctx.get("clarification_text") or "Could you say that command one more time?")

        if intent == "rhythm_pulse_intro":
            return "Before the full melody in tempo, let's feel the steady beat. Tap middle Do four times at a comfortable slow pace."

        if intent == "rhythm_pulse_complete":
            if ctx.get("pulse_steady"):
                return "Nice steady pulse. Next, let's take that slow beat into a short phrase."
            return "Good start on the pulse. Let's try one more calm four-beat pulse, or move on to the slow phrase."

        if intent == "rhythm_slow_phrase_intro":
            return "Now let's play the opening phrase slowly with a steady beat."

        if intent == "natural_stop_offer":
            goal_label = str(ctx.get("goal_label") or "that phrase")
            return self._pick(
                [
                    f"Clean finish on {goal_label}{name_suffix}. You've hit a great high note to wrap up today, or we can keep going if you'd like.",
                    f"Well played on {goal_label}{name_suffix}. This is a natural place to stop on a win, or choose Next Phrase to continue.",
                ]
            )

        if intent == "energy_mode_updated":
            mode = str(ctx.get("energy_mode") or "calm")
            if mode == "focused":
                return "Switched to Focused mode—shorter cues and a brisk pace."
            if mode == "short":
                return "Switched to 5-minute Short Focus—zero extra drills, straight to what matters most."
            return "Switched to Calm mode—relaxed tempo and unhurried guidance."

        return str(ctx.get("fallback_text") or "")
