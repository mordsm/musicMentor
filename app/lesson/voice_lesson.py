"""A bounded voice lesson controller with separate speech and music phases."""
from dataclasses import dataclass
from app.lesson.commands import Command, parse_command
from app.lesson.live_coach import LiveCoach
from app.lesson.sections import select_section
from app.lesson.note_names import hebrew_note_name
from app.lesson.feedback import hebrew_feedback
from app.lesson.suggestions import suggest_section


@dataclass(frozen=True)
class LiveAttempt:
    notes: tuple
    correction: object | None
    elapsed: float
    uncertain: bool = False
    detection_times: tuple = ()
    analysis: object | None = None


class VoiceLesson:
    def __init__(self, reference, *, say, listen, demonstrate, capture, correct=None):
        self.reference = reference
        self.say = say
        self.listen = listen
        self.demonstrate = demonstrate
        self.capture = capture
        self.correct = correct
        self.level = None
        self.goal = None
        self.available_time = None
        self.last_feedback = None
        self.tempo_scale = 1.0
        self.focus = None
        self.paused = False

    def intake(self):
        for prompt, name in (("מה רמת הנגינה שלך?", "level"),
                             ("מה תרצה ללמוד היום?", "goal"),
                             ("כמה זמן יש לך לשיעור?", "available_time")):
            confirmed = None
            for _ in range(2):
                self.say(prompt)
                answer = self.listen()
                if parse_command(answer) == Command.STOP:
                    self.say("השיעור הסתיים.")
                    return False
                if answer.strip().strip(".,!?;:׃…") in ("תקן", "תקן תשובה") and self.correct:
                    confirmed = self.correct().strip() or None
                    if confirmed:
                        break
                    continue
                if not answer:
                    self.say("לא שמעתי תשובה. ננסה שוב.")
                    continue
                self.say(f"שמעתי: {answer}. האם זה נכון? אמור כן, לא, או תקן להקלדה.")
                confirmation = self.listen().strip().strip(".,!?;:׃…\"'“”׳״").strip()
                if parse_command(confirmation) == Command.STOP:
                    self.say("השיעור הסתיים.")
                    return False
                if confirmation in ("תקן", "תקן תשובה") and self.correct:
                    confirmed = self.correct().strip() or None
                    if confirmed:
                        break
                    continue
                if confirmation in ("כן", "כן נכון", "נכון"):
                    confirmed = answer
                    break
                self.say("התשובה לא אומתה. ננסה שוב.")
            setattr(self, name, confirmed or "לא אומת")
        self.say("נתחיל בהדגמה ולאחריה נתרגל תווים בודדים.")
        return True

    def dispatch(self, text):
        if text.strip().strip(".,!?;:׃…") == "חזור":
            self.say(self.last_feedback or "אפשר לומר תרגל, הדגם, לאט יותר, למה או עצור.")
            return True
        command = parse_command(text)
        if command == Command.STOP:
            self.say("השיעור הסתיים.")
            return False
        if self.paused:
            if text.strip().strip(".,!?;:׃…") == "המשך":
                self.paused = False
                self.say("ממשיכים בשיעור.")
            else:
                self.say("השיעור מושהה. אמור המשך או עצור.")
            return True
        if command == Command.PAUSE:
            self.paused = True
            self.say("השיעור מושהה. אמור המשך כדי לחזור.")
            return True
        if command == Command.DEMONSTRATE:
            self.say("הקשב להדגמה.")
            notes = self.focus.notes if self.focus is not None else self.reference.notes
            self.demonstrate(notes, self.tempo_scale)
            self.say("ההדגמה הסתיימה.")
        elif command == Command.SLOWER:
            self.tempo_scale = min(4.0, self.tempo_scale * 1.25)
            self.say("ההדגמה תהיה איטית יותר. אמור הדגם כדי לשמוע אותה.")
        elif command == Command.WHY:
            self.say(self.last_feedback or "עדיין אין תוצאה להסביר.")
        elif command == Command.FULL:
            self.focus = None
            self.say("חזרנו לתרגיל המלא.")
        elif command == Command.PRACTICE:
            self.practice()
        else:
            self.say("לא הבנתי. אפשר לומר תרגל, הדגם, לאט יותר, למה או עצור.")
        return True

    def practice(self):
        self.say("נגן את התרגיל. להפסיק בכל עת לחץ Control C.")
        active_reference = self.focus if self.focus is not None else self.reference
        coach = LiveCoach(active_reference)
        attempt = self.capture(coach)
        if attempt.analysis is not None:
            self.last_feedback = hebrew_feedback(attempt.analysis)
            self.say(self.last_feedback)
            suggestion = suggest_section(attempt.analysis, len(active_reference.notes))
            if suggestion is not None:
                self.focus = select_section(active_reference, suggestion.first, suggestion.last)
                self.say("הקשב להדגמה של הקטע ולאחר מכן אפשר לנסות שוב.")
                self.demonstrate(self.focus.notes, min(4.0, self.tempo_scale * 1.25))
        elif attempt.correction is not None:
            feedback = attempt.correction
            self.last_feedback = (f"בתו {feedback.index + 1} זוהה {hebrew_note_name(feedback.played)}. "
                                  f"התו המבוקש הוא {hebrew_note_name(feedback.expected)}. ננסה שוב לאט.")
            self.focus = select_section(active_reference, max(1, feedback.index),
                                        min(len(active_reference.notes), feedback.index + 2))
            self.say(self.last_feedback)
            self.say("הקשב להדגמה של הקטע ולאחר מכן אפשר לנסות שוב.")
            self.demonstrate(self.focus.notes, min(4.0, self.tempo_scale * 1.25))
        elif attempt.uncertain:
            self.last_feedback = "הזיהוי לא בטוח. בדוק את הקלט ונסה שוב."
            self.say(self.last_feedback)
        elif not attempt.notes:
            self.last_feedback = "לא זוהו תווים בביטחון. בדוק את המיקרופון ונסה שוב."
            self.say(self.last_feedback)
        else:
            self.last_feedback = f"זוהו {len(attempt.notes)} תווים. אפשר להמשיך לתרגל."
            self.say(self.last_feedback)
        return attempt
