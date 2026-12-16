"""Constrained English Voice Command Intent Parser for Private Lesson Phase 3 (§11).

Design guarantees:
- Deterministic, zero-cloud regex/phrase matching over the 10 documented English intents.
- Every intent maps 1:1 to a UI button equivalent.
- Ambiguous utterances NEVER trigger destructive actions; they return a calm clarification prompt.
- Acoustic-feedback prevention is enforced both in browser (mic suspended during TTS) and
  server-side (voice_command ignored while teacher is speaking/demonstrating).
"""

from __future__ import annotations

from dataclasses import dataclass
import re

VOICE_INTENT_SPECS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "repeat_demo",
        "Play it again",
        (
            r"\bplay (it |that )?again\b",
            r"\brepeat( the)?( demo| demonstration| phrase| that)?\b",
            r"\bone more time\b",
            r"\bdemonstrate again\b",
        ),
    ),
    (
        "slower_demo",
        "Slower please",
        (
            r"\bslower( please)?\b",
            r"\bslow down\b",
            r"\bplay (it |that )?slower\b",
            r"\btoo fast\b",
        ),
    ),
    (
        "explain_again",
        "I don't understand",
        (
            r"\bi don'?t understand\b",
            r"\bi do not understand\b",
            r"\bexplain( that| it)?( again)?\b",
            r"\bwhat should i (do|play)\b",
            r"\bi'?m (lost|confused)\b",
        ),
    ),
    (
        "start_independent",
        "Let me try alone",
        (
            r"\blet me try( it)? alone\b",
            r"\btry( it)? (on my own|by myself|without hints)\b",
            r"\bindependent (check|test)\b",
            r"\bno hints\b",
        ),
    ),
    (
        "ask_finger",
        "Which finger?",
        (
            r"\bwhich finger\b",
            r"\bwhat finger\b",
            r"\bfingering\b",
        ),
    ),
    (
        "extend_hesitation",
        "Give me a moment",
        (
            r"\bgive me a (moment|second|sec|minute)\b",
            r"\bwait a (moment|second|sec)\b",
            r"\bhold on\b",
            r"\bone (moment|second)\b",
        ),
    ),
    (
        "increase_challenge",
        "This is too easy",
        (
            r"\b(this is |that'?s )?too easy\b",
            r"\bmake it harder\b",
            r"\bfewer hints\b",
            r"\bless help\b",
        ),
    ),
    (
        "stop",
        "That's enough for today",
        (
            r"\bthat'?s enough( for today)?\b",
            r"\bstop( the)?( lesson| practice)?\b",
            r"\bend( the)? lesson\b",
            r"\bi'?m done( for today)?\b",
        ),
    ),
    (
        "pause",
        "Pause",
        (
            r"\bpause( the lesson| please)?\b",
            r"\btake a break\b",
        ),
    ),
    (
        "resume",
        "Resume",
        (
            r"\bresume( the lesson| please)?\b",
            r"\bcontinue( the lesson| please)?\b",
            r"\bi'?m ready( now)?\b",
        ),
    ),
)

_COMPILED_SPECS: tuple[tuple[str, str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (action, label, tuple(re.compile(pat, re.IGNORECASE) for pat in patterns))
    for action, label, patterns in VOICE_INTENT_SPECS
)

_AMBIGUOUS_HINTS: dict[str, tuple[str, ...]] = {
    "again": ("Play it again", "Slower please"),
    "slow": ("Slower please", "Pause"),
    "help": ("I don't understand", "Which finger?"),
    "easy": ("This is too easy", "Let me try alone"),
    "done": ("That's enough for today", "Pause"),
}


@dataclass(frozen=True)
class VoiceCommandParseResult:
    status: str  # "matched" | "ambiguous" | "unrecognized"
    action: str | None
    canonical_phrase: str | None
    matched_actions: tuple[str, ...]
    clarification_text: str | None
    normalized_transcript: str

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "action": self.action,
            "canonical_phrase": self.canonical_phrase,
            "matched_actions": list(self.matched_actions),
            "clarification_text": self.clarification_text,
            "normalized_transcript": self.normalized_transcript,
        }


def normalize_transcript(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9'\s]", " ", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def parse_english_voice_command(transcript: str) -> VoiceCommandParseResult:
    """Parse a constrained English voice command into an authoritative teacher action (§11)."""
    norm = normalize_transcript(transcript)
    if not norm:
        return VoiceCommandParseResult(
            status="unrecognized",
            action=None,
            canonical_phrase=None,
            matched_actions=(),
            clarification_text=None,
            normalized_transcript="",
        )

    hits: list[tuple[str, str]] = []
    for action, label, patterns in _COMPILED_SPECS:
        if any(rx.search(norm) for rx in patterns):
            hits.append((action, label))

    if len(hits) == 1:
        action, label = hits[0]
        return VoiceCommandParseResult(
            status="matched",
            action=action,
            canonical_phrase=label,
            matched_actions=(action,),
            clarification_text=None,
            normalized_transcript=norm,
        )

    if len(hits) > 1:
        labels = [lbl for _, lbl in hits[:2]]
        return VoiceCommandParseResult(
            status="ambiguous",
            action=None,
            canonical_phrase=None,
            matched_actions=tuple(act for act, _ in hits),
            clarification_text=f"I heard two requests. Did you mean '{labels[0]}' or '{labels[1]}'?",
            normalized_transcript=norm,
        )

    # Check partial ambiguous single-word cues so we ask calmly rather than guessing
    tokens = set(norm.split())
    for word, options in _AMBIGUOUS_HINTS.items():
        if word in tokens:
            return VoiceCommandParseResult(
                status="ambiguous",
                action=None,
                canonical_phrase=None,
                matched_actions=(),
                clarification_text=f"Just to be sure, did you mean '{options[0]}' or '{options[1]}'?",
                normalized_transcript=norm,
            )

    return VoiceCommandParseResult(
        status="unrecognized",
        action=None,
        canonical_phrase=None,
        matched_actions=(),
        clarification_text="I didn't quite catch that command. You can say 'Play it again', 'Slower please', 'Which finger?', or 'Pause'.",
        normalized_transcript=norm,
    )
