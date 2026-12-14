"""Focused, event-based Hebrew feedback (one actionable point at a time, no inference from MIDI)."""

from __future__ import annotations

from app.content.schema import NoteContentEvent
from app.content.spelling import hebrew_name_from_spelling
from app.practice_v1.scoring import RhythmEvaluationV1, SequenceAlignmentV1

_MIDI_HEBREW_NAMES = (
    "דו",
    "דו דיאז",
    "רה",
    "רה דיאז",
    "מי",
    "פה",
    "פה דיאז",
    "סול",
    "סול דיאז",
    "לה",
    "לה דיאז",
    "סי",
)


def hebrew_name_for_midi(pitch: int) -> str:
    """Plain Hebrew name + octave for an incoming MIDI pitch (0..127)."""
    if not 0 <= pitch <= 127:
        return f"MIDI {pitch}"
    return f"{_MIDI_HEBREW_NAMES[pitch % 12]} {pitch // 12 - 1}"


def format_wait_note_feedback(expected: NoteContentEvent, played_pitch: int) -> dict[str, str]:
    """Immediate single-note feedback in wait-for-correct-note learning mode."""
    expected_he = hebrew_name_from_spelling(expected.spelling, include_octave=True)
    if played_pitch == expected.pitch:
        return {
            "status": "correct",
            "headline": f"מצוין! ניגנת {expected_he}.",
            "expected": expected_he,
            "played": expected_he,
            "action": "המשך לתו הבא.",
        }

    played_he = hebrew_name_for_midi(played_pitch)
    diff = played_pitch - expected.pitch
    direction = "שמאלה (נמוך יותר)" if diff > 0 else "ימינה (גבוה יותר)"
    return {
        "status": "wrong",
        "headline": f"ניגנת {played_he} במקום {expected_he}.",
        "expected": expected_he,
        "played": played_he,
        "action": f"נסה לזוז {direction} וללחוץ על {expected_he}.",
    }


def _describe_beat_offset_he(dev_beats: float) -> str:
    mag = abs(dev_beats)
    direction = "מאוחר" if dev_beats > 0 else "מוקדם"
    if mag < 0.38:
        amount = "כרבע פעמה"
    elif mag < 0.75:
        amount = "כחצי פעמה"
    elif mag < 1.25:
        amount = "כפעמה אחת"
    else:
        amount = f"כ־{mag:.1f} פעמות"
    return f"{amount} {direction}"


def format_attempt_feedback_he(
    alignment: SequenceAlignmentV1,
    *,
    rhythm: RhythmEvaluationV1 | None = None,
    disconnected: bool = False,
    free_practice: bool = False,
) -> dict[str, object]:
    """Generate concise, encouraging, event-based feedback focused on ONE issue at a time."""
    if disconnected:
        return {
            "focus_type": "disconnected",
            "headline": "חיבור התקן ה־MIDI נותק באמצע הניסיון.",
            "expected": None,
            "played": None,
            "action": "הניסיון הושהה ואינו נספר בציון. חבר מחדש והתחל שוב.",
        }

    if free_practice:
        return {
            "focus_type": "free_practice",
            "headline": "תרגול חופשי פעיל — ללא ציון או משוב כפוי.",
            "expected": None,
            "played": None,
            "action": "אפשר להאזין להדגמה או לנגן בקצב שלך.",
        }

    # Find first single pitch error (substitution / missing / extra)
    for step in alignment.steps:
        if step.op == "substitute" and step.target_note is not None and step.performed_note is not None:
            expected_he = hebrew_name_from_spelling(step.target_note.spelling, include_octave=True)
            played_he = hebrew_name_for_midi(step.performed_note.pitch)
            pos = (step.target_index or 0) + 1
            direction = "שמאלה (נמוך יותר)" if step.performed_note.pitch > step.target_note.pitch else "ימינה (גבוה יותר)"
            return {
                "focus_type": "wrong_note",
                "headline": f"בתו {pos} ניגנת {played_he} במקום {expected_he}.",
                "expected": expected_he,
                "played": played_he,
                "action": f"תרגל את התו {pos}: זוז {direction} אל {expected_he} ונסה שוב.",
            }
        if step.op == "delete" and step.target_note is not None:
            expected_he = hebrew_name_from_spelling(step.target_note.spelling, include_octave=True)
            pos = (step.target_index or 0) + 1
            return {
                "focus_type": "missing_note",
                "headline": f"חסר התו ה־{pos} ({expected_he}).",
                "expected": expected_he,
                "played": "לא נוגן",
                "action": f"האט מעט וודא שהתו {expected_he} (תו {pos}) מנוגן לפני המעבר הלאה.",
            }
        if step.op == "insert" and step.performed_note is not None:
            played_he = hebrew_name_for_midi(step.performed_note.pitch)
            return {
                "focus_type": "extra_note",
                "headline": f"נוגן תו נוסף ({played_he}) שלא מופיע במקטע.",
                "expected": "ללא תו נוסף",
                "played": played_he,
                "action": "נגן כל תו פעם אחת בבירור לפי התווים בחמשה.",
            }

    # All pitches matched — check rhythm ONLY if rhythm mode was evaluated
    if rhythm is not None and rhythm.note_metrics:
        off_beat = [m for m in rhythm.note_metrics if not m.on_beat]
        if off_beat:
            worst = max(off_beat, key=lambda item: abs(item.deviation_beats))
            desc = _describe_beat_offset_he(worst.deviation_beats)
            return {
                "focus_type": "rhythm_deviation",
                "headline": f"התווים נכונים! בתו {worst.target_index + 1} ניגנת {desc}.",
                "expected": f"פעמה {worst.expected_beat + 1:g}",
                "played": desc,
                "action": "הקשב לספירה המקדימה ונסה להאט מעט את המטרונום.",
            }
        return {
            "focus_type": "all_good_rhythm",
            "headline": "ביצוע מדויק בתווים ובקצב!",
            "expected": "תואם למקור",
            "played": "תואם למקור",
            "action": "אפשר להמשיך למקטע הבא או לנסות מבחן עצמאי.",
        }

    return {
        "focus_type": "all_good",
        "headline": "כל התווים במקטע נוגנו בדיוק מלא!",
        "expected": "תואם למקור",
        "played": "תואם למקור",
        "action": "אפשר להתקדם למקטע הבא, לעבור למצב קצב או לנסות מבחן עצמאי.",
    }
