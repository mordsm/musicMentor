"""Next-day retention check (>=80%, 0 hints, no prior demo, separate supportive metric)."""

from __future__ import annotations

from typing import Sequence

from app.content.projections import slice_piece_events
from app.content.schema import NoteContentEvent, PieceV1
from app.practice_v1.scoring import (
    DEFAULT_RETENTION_THRESHOLD,
    PerformedNote,
    align_sequences_v1,
)


def evaluate_retention_v1(
    piece: PieceV1,
    *,
    performed_notes: Sequence[PerformedNote],
    phrase_id: str | None = None,
    hints_used: int = 0,
    prior_demo_used: bool = False,
    disconnected: bool = False,
) -> dict[str, object]:
    """Evaluate next-day retention strictly per V1.3 rules.

    - Threshold: >= 80% (Fraction(8, 10)), compared without rounding.
    - Clean retention requires 0 hints AND no prior demo AND no disconnect.
    - Separate metric: NEVER presented as personal failure.
    """
    if disconnected:
        return {
            "piece_id": piece.id,
            "phrase_id": phrase_id,
            "disconnected": True,
            "scored": False,
            "passed_80": False,
            "clean_retention": False,
            "is_personal_failure": False,
            "hints_used": hints_used,
            "prior_demo_used": prior_demo_used,
            "accuracy_ratio": None,
            "accuracy_percent": None,
            "headline_he": "חיבור התקן ה־MIDI נותק באמצע בדיקת השימור.",
            "action_he": "הבדיקה הושהתה ואינה נספרת — חבר מחדש ונסה שוב.",
        }

    events, _, _ = slice_piece_events(piece, phrase_id)
    target_notes = tuple(ev for ev in events if isinstance(ev, NoteContentEvent))
    alignment = align_sequences_v1(target_notes, performed_notes)
    passed_80 = alignment.meets_threshold(DEFAULT_RETENTION_THRESHOLD)
    clean_retention = bool(passed_80 and hints_used == 0 and not prior_demo_used)
    ratio = f"{alignment.matches}/{alignment.target_count + alignment.insertions}"
    pct = alignment.accuracy_percent_display

    if clean_retention:
        headline_he = f"שימור מצוין! זכרת את המקטע ({pct}%, {ratio}) ללא רמזים וללא הדגמה מקדימה."
        action_he = "החומר נשמר היטב — אפשר להתקדם לשלב הבא."
    elif hints_used > 0 or prior_demo_used:
        headline_he = f"התוצאה היא {pct}% ({ratio}), אך נעשה שימוש ברמז או בהדגמה מקדימה."
        action_he = "מבחן שימור נקי נבדק ללא רמזים והדגמה — זהו מדד עזר בלבד ואינו כישלון אישי. נסה שוב בשיעור הבא."
    else:
        headline_he = f"מדד השימור היום הוא {pct}% ({ratio}) — זהו מדד תזכורת נפרד ואינו כישלון אישי."
        action_he = "מומלץ חימום קצר של 2–3 דקות על המקטע לפני הוספת חומר חדש."

    return {
        "piece_id": piece.id,
        "phrase_id": phrase_id,
        "disconnected": False,
        "scored": True,
        "passed_80": passed_80,
        "clean_retention": clean_retention,
        "is_personal_failure": False,
        "hints_used": hints_used,
        "prior_demo_used": prior_demo_used,
        "accuracy_ratio": ratio,
        "accuracy_percent": pct,
        "alignment": alignment.to_dict(),
        "headline_he": headline_he,
        "action_he": action_he,
    }
