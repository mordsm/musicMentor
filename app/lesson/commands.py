"""Manual Hebrew lesson commands; speech recognition may call this later."""
from enum import StrEnum


class Command(StrEnum):
    PRACTICE = "practice"
    DEMONSTRATE = "demonstrate"
    SLOWER = "slower"
    WHY = "why"
    FOCUS = "focus"
    SECTION = "section"
    FULL = "full"
    NEXT = "next"
    PAUSE = "pause"
    HISTORY = "history"
    STOP = "stop"
    UNKNOWN = "unknown"


def parse_command(text: str) -> Command:
    text = text.strip().strip(".,!?;:׃…\"'“”׳״").strip()
    if " ".join(text.strip().split()) == "היסטוריה":
        return Command.HISTORY
    if " ".join(text.strip().split()) == "קטע":
        return Command.SECTION
    if " ".join(text.strip().split()) == "תרגיל מלא":
        return Command.FULL
    if " ".join(text.strip().split()) == "מיקוד":
        return Command.FOCUS
    if " ".join(text.strip().split()) == "מה הבא":
        return Command.NEXT
    return {
        "תרגל": Command.PRACTICE, "תגל": Command.PRACTICE, "המשך": Command.PRACTICE,
        "חזור": Command.PRACTICE, "הדגם": Command.DEMONSTRATE, "תדגים": Command.DEMONSTRATE,
        "לאט יותר": Command.SLOWER, "יותר לאט": Command.SLOWER, "למה": Command.WHY,
        "השהה": Command.PAUSE, "הפסק זמנית": Command.PAUSE,
        "עצור": Command.STOP, "עצור את השיעור": Command.STOP, "סיימתי": Command.STOP,
    }.get(" ".join(text.strip().split()), Command.UNKNOWN)
