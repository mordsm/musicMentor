"""Describe recorded attempts without treating transcription confidence as skill."""


def describe_history(rows):
    if not rows:
        return "אין ניסיונות שמורים לתרגיל ולמקור הקלט הזה."
    latest = rows[-1]
    text = (f"ניסיונות שמורים: {len(rows)}. ניסיון אחרון: "
            f"{latest['correct']} תווים תואמים, {latest['wrong']} שגויים, "
            f"{latest['missing']} חסרים, {latest['extra']} נוספים.")
    if len(rows) > 1:
        previous = rows[-2]
        text += (f" בניסיון הקודם: {previous['correct']} תואמים, {previous['wrong']} שגויים, "
                 f"{previous['missing']} חסרים, {previous['extra']} נוספים.")
    return text
