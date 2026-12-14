"""Concise Hebrew feedback derived from the actual alignment."""
from app.api.exercise import ExerciseStatus
from app.performance.alignment import AlignmentEventType


def hebrew_feedback(result):
    if result.status == ExerciseStatus.RETRY:
        return "לא הצלחתי לזהות את הנגינה בביטחון. כדאי לבדוק את הקלט ולנסות שוב."
    alignment = result.alignment
    if alignment.wrong_count == alignment.missing_count == alignment.extra_count == 0:
        return "כל התווים שזוהו תואמים לתרגיל."
    parts = [f"תווים נכונים: {alignment.correct_count}."]
    for event in alignment.events:
        if event.event_type == AlignmentEventType.WRONG:
            parts.append(f"בתו {event.reference_index + 1} נוגן {event.performed_note.pitch}; התו המבוקש הוא {event.reference_note.pitch}.")
            break
        if event.event_type == AlignmentEventType.MISSING:
            parts.append(f"נראה שחסר תו {event.reference_index + 1}: {event.reference_note.pitch}.")
            break
        if event.event_type == AlignmentEventType.EXTRA:
            parts.append(f"זוהה תו נוסף: {event.performed_note.pitch}.")
            break
    parts.append("אפשר לתרגל את הקטע לאט ולנסות שוב.")
    return " ".join(parts)
