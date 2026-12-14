"""First-lesson graded curriculum ladder for Mary Had a Little Lamb (V1.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.content import PieceV1, load_default_piece, piece_to_ui_payload, validate_piece_payload


@dataclass(frozen=True)
class LessonStepV1:
    step_id: str
    order: int
    title_he: str
    goal_he: str
    piece_id: str
    phrase_id: str | None
    recommended_mode: str
    skill_id: str
    recommended_minutes: str = "2–4 דקות"

    def to_dict(self) -> dict[str, object]:
        return {
            "step_id": self.step_id,
            "order": self.order,
            "title_he": self.title_he,
            "goal_he": self.goal_he,
            "piece_id": self.piece_id,
            "phrase_id": self.phrase_id,
            "recommended_mode": self.recommended_mode,
            "skill_id": self.skill_id,
            "recommended_minutes": self.recommended_minutes,
        }


def build_lesson_micro_pieces() -> tuple[PieceV1, ...]:
    """Validated PieceV1 micro-exercises for Steps 1 and 2 of Lesson 1 (same SSOT schema!)."""
    step1_payload = {
        "schema_version": 1,
        "id": "mary_step1_single_notes",
        "revision": 1,
        "title_he": "שלב 1 — היכרות עם תווים בודדים (דו–רה–מי–סול)",
        "source": "Original Music Mentor V1.3 Lesson 1 step-1 exercise derived from Mary Had a Little Lamb note set (C4, D4, E4, G4).",
        "license": "CC0-1.0 (project-owned original exercise)",
        "tempo_bpm": 60,
        "meter": [4, 4],
        "clef": "treble",
        "hand": "right",
        "events": [
            {"kind": "note", "pitch": 60, "spelling": "C4", "onset_beats": 0, "duration_beats": 1, "fingering": 1},
            {"kind": "note", "pitch": 62, "spelling": "D4", "onset_beats": 1, "duration_beats": 1, "fingering": 2},
            {"kind": "note", "pitch": 64, "spelling": "E4", "onset_beats": 2, "duration_beats": 1, "fingering": 3},
            {"kind": "note", "pitch": 67, "spelling": "G4", "onset_beats": 3, "duration_beats": 1, "fingering": 5},
        ],
        "phrases": [
            {"id": "p1", "start_beat": 0, "end_beat": 4, "title_he": "ארבעת התווים של השיר (תיבה 1)"},
        ],
    }

    step2_payload = {
        "schema_version": 1,
        "id": "mary_step2_short_seq",
        "revision": 1,
        "title_he": "שלב 2 — רצף פתיחה קצר (מי–רה–דו–רה)",
        "source": "Original Music Mentor V1.3 Lesson 1 step-2 motif (Bar 1 of traditional public-domain Mary Had a Little Lamb).",
        "license": "CC0-1.0 (project-owned original exercise)",
        "tempo_bpm": 70,
        "meter": [4, 4],
        "clef": "treble",
        "hand": "right",
        "events": [
            {"kind": "note", "pitch": 64, "spelling": "E4", "onset_beats": 0, "duration_beats": 1, "fingering": 3},
            {"kind": "note", "pitch": 62, "spelling": "D4", "onset_beats": 1, "duration_beats": 1, "fingering": 2},
            {"kind": "note", "pitch": 60, "spelling": "C4", "onset_beats": 2, "duration_beats": 1, "fingering": 1},
            {"kind": "note", "pitch": 62, "spelling": "D4", "onset_beats": 3, "duration_beats": 1, "fingering": 2},
        ],
        "phrases": [
            {"id": "p1", "start_beat": 0, "end_beat": 4, "title_he": "רצף פתיחה (4 תווים)"},
        ],
    }

    return (validate_piece_payload(step1_payload), validate_piece_payload(step2_payload))


def build_first_lesson_steps(main_piece: PieceV1 | None = None) -> tuple[LessonStepV1, ...]:
    """Graded practice ladder matching V1.3: single notes -> 3-5 note motif -> phrases -> full -> rhythm."""
    mary = main_piece or load_default_piece()
    return (
        LessonStepV1(
            step_id="step_single_note",
            order=1,
            title_he="1. תו בודד בחמשה ובקליד",
            goal_he="הכרת דו מרכזי (C4), רה (D4), מי (E4) וסול (G4) במפתח סול ללא לחץ זמן.",
            piece_id="mary_step1_single_notes",
            phrase_id="p1",
            recommended_mode="wait_for_note",
            skill_id="skill_single_notes_c4_g4",
        ),
        LessonStepV1(
            step_id="step_short_seq",
            order=2,
            title_he="2. רצף קצר (4 תווים)",
            goal_he="נגינת תבנית הפתיחה מי–רה–דו–רה בצורה רגועה וברורה.",
            piece_id="mary_step2_short_seq",
            phrase_id="p1",
            recommended_mode="wait_for_note",
            skill_id="skill_motif_edcd",
        ),
        LessonStepV1(
            step_id="step_phrase_1",
            order=3,
            title_he="3. משפט 1 (תיבות 1–2)",
            goal_he="שליטה במשפט הראשון של השיר (המתנה לתו נכון ואז מבחן עצמאי).",
            piece_id=mary.id,
            phrase_id="p1",
            recommended_mode="wait_for_note",
            skill_id="skill_mary_p1",
        ),
        LessonStepV1(
            step_id="step_phrase_2",
            order=4,
            title_he="4. משפט 2 (תיבות 3–4)",
            goal_he="הוספת סול (G4) והמעבר רה→מי→סול.",
            piece_id=mary.id,
            phrase_id="p2",
            recommended_mode="wait_for_note",
            skill_id="skill_mary_p2",
        ),
        LessonStepV1(
            step_id="step_phrase_3",
            order=5,
            title_he="5. משפט 3 (תיבות 5–6)",
            goal_he="חזרה על הפתיחה ו־4 רבעים רצופים על מי (E4).",
            piece_id=mary.id,
            phrase_id="p3",
            recommended_mode="wait_for_note",
            skill_id="skill_mary_p3",
        ),
        LessonStepV1(
            step_id="step_phrase_4",
            order=6,
            title_he="6. משפט 4 (תיבות 7–8)",
            goal_he="סיום השיר והחזקת דו מרכזי שלם (4 פעמות).",
            piece_id=mary.id,
            phrase_id="p4",
            recommended_mode="wait_for_note",
            skill_id="skill_mary_p4",
        ),
        LessonStepV1(
            step_id="step_full_no_tempo",
            order=7,
            title_he="7. מנגינה מלאה (ללא לחץ זמן)",
            goal_he="נגינה מלאה של כל 8 התיבות (26 תווים) בקצב אישי, ואז מבחן עצמאי (2 ביצועים של 90% ומעלה ללא רמזים).",
            piece_id=mary.id,
            phrase_id=None,
            recommended_mode="independent_test",
            skill_id="skill_mary_full_notes",
            recommended_minutes="4–6 דקות",
        ),
        LessonStepV1(
            step_id="step_full_rhythm",
            order=8,
            title_he="8. ביצוע בקצב מותאם",
            goal_he="נגינה מלאה עם ספירה מקדימה ומטרונום (קצב נמדד בנפרד ואינו חוסם רכישת תווים).",
            piece_id=mary.id,
            phrase_id=None,
            recommended_mode="rhythm_practice",
            skill_id="skill_mary_full_rhythm",
            recommended_minutes="3–5 דקות",
        ),
    )


def get_lesson_bundle_payload(main_piece: PieceV1 | None = None) -> dict[str, Any]:
    """Return full Lesson 1 metadata, steps, and all validated PieceV1 definitions."""
    mary = main_piece or load_default_piece()
    micro = build_lesson_micro_pieces()
    steps = build_first_lesson_steps(mary)
    return {
        "lesson_id": "lesson_mary_v1",
        "lesson_version": mary.revision,
        "title_he": "שיעור 1 — למרי הייתה כבשה קטנה (יד ימין, מפתח סול)",
        "recommended_daily_minutes": "10–20 דקות",
        "syllabus_professional_review": "לא אומת עדיין מול מורה מקצועי (מתועד בהתאם ל־V1.3)",
        "steps": [s.to_dict() for s in steps],
        "pieces": {
            p.id: piece_to_ui_payload(p) for p in (mary, *micro)
        },
    }
