"""Optional <=3-minute adaptive diagnosis (Middle C, C-D-E on Treble clef, short motif)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from app.content.schema import NoteContentEvent
from app.practice_v1.scoring import DEFAULT_PASS_THRESHOLD, PerformedNote, align_sequences_v1

DIAGNOSIS_MAX_SECONDS = 180


@dataclass(frozen=True)
class DiagnosisTask:
    task_id: str
    title_he: str
    instruction_he: str
    clef: str
    target_notes: tuple[NoteContentEvent, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "title_he": self.title_he,
            "instruction_he": self.instruction_he,
            "clef": self.clef,
            "target_notes": [
                {
                    "pitch": n.pitch,
                    "spelling": n.spelling,
                    "onset_beats": n.onset_beats,
                    "duration_beats": n.duration_beats,
                }
                for n in self.target_notes
            ],
        }


DIAGNOSIS_TASKS: tuple[DiagnosisTask, ...] = (
    DiagnosisTask(
        task_id="diag_middle_c",
        title_he="1. מציאת דו מרכזי (C4)",
        instruction_he="מצא ולחץ פעם אחת על דו מרכזי (C4) באורגן או במקלדת הווירטואלית.",
        clef="treble",
        target_notes=(NoteContentEvent("note", 60, "C4", 0.0, 1.0),),
    ),
    DiagnosisTask(
        task_id="diag_cde_treble",
        title_he="2. זיהוי דו–רה–מי במפתח סול (Treble clef)",
        instruction_he="נגן ברצף את שלושת התווים בחמשה במפתח סול: דו (C4), רה (D4), מי (E4).",
        clef="treble",
        target_notes=(
            NoteContentEvent("note", 60, "C4", 0.0, 1.0),
            NoteContentEvent("note", 62, "D4", 1.0, 1.0),
            NoteContentEvent("note", 64, "E4", 2.0, 1.0),
        ),
    ),
    DiagnosisTask(
        task_id="diag_short_motif",
        title_he="3. רצף קצר (מי–רה–דו–רה)",
        instruction_he="נגן את הרצף הקצר: מי (E4), רה (D4), דו (C4), רה (D4).",
        clef="treble",
        target_notes=(
            NoteContentEvent("note", 64, "E4", 0.0, 1.0),
            NoteContentEvent("note", 62, "D4", 1.0, 1.0),
            NoteContentEvent("note", 60, "C4", 2.0, 1.0),
            NoteContentEvent("note", 62, "D4", 3.0, 1.0),
        ),
    ),
)

_TASKS_BY_ID = {t.task_id: t for t in DIAGNOSIS_TASKS}


def get_diagnosis_spec() -> dict[str, object]:
    return {
        "max_duration_seconds": DIAGNOSIS_MAX_SECONDS,
        "skippable": True,
        "clef": "treble",
        "note": "מפתח סול (Treble clef), לא סולם סול מז׳ור",
        "tasks": [t.to_dict() for t in DIAGNOSIS_TASKS],
    }


def evaluate_diagnosis_v1(
    task_pitches: dict[str, Sequence[int]] | None = None,
    *,
    skipped: bool = False,
    duration_s: float = 0.0,
) -> dict[str, object]:
    """Determine calm, performance-based starting step (never age-based!)."""
    if skipped:
        return {
            "status": "skipped",
            "duration_s": round(max(0.0, float(duration_s)), 1),
            "recommended_step": "step_single_note",
            "extended_range": False,
            "task_outcomes": {},
            "observed_notes": [],
            "summary_he": "דילגת על האבחון — אפשר להתחיל משלב 1 או לבחור ישירות כל שלב במסלול השיעור.",
        }

    submitted = task_pitches or {}
    outcomes: dict[str, dict[str, object]] = {}
    for task in DIAGNOSIS_TASKS:
        pitches = list(submitted.get(task.task_id, []))
        performed = [PerformedNote(pitch=int(p), onset_s=float(i) * 0.5) for i, p in enumerate(pitches)]
        align = align_sequences_v1(task.target_notes, performed)
        passed = align.meets_threshold(DEFAULT_PASS_THRESHOLD)
        outcomes[task.task_id] = {
            "passed": passed,
            "accuracy_ratio": f"{align.matches}/{align.target_count + align.insertions}",
            "accuracy_percent": align.accuracy_percent_display,
        }

    p1 = bool(outcomes["diag_middle_c"]["passed"])
    p2 = bool(outcomes["diag_cde_treble"]["passed"])
    p3 = bool(outcomes["diag_short_motif"]["passed"])

    if p1 and p2 and p3:
        recommended_step = "step_phrase_1"
        extended_range = True
        observed_notes = [
            {"spelling": "C4", "pitch": 60, "clef": "treble"},
            {"spelling": "D4", "pitch": 62, "clef": "treble"},
            {"spelling": "E4", "pitch": 64, "clef": "treble"},
            {"spelling": "G4", "pitch": 67, "clef": "treble"},
        ]
        summary_he = (
            "שליטה יפה בדו–רה–מי וברצף הפתיחה! מרחיבים מיד את הטווח (C4–G4) ומדלגים על החזרה המיותרת — מומלץ להתחיל ממשפט 1."
        )
    elif p1 and p2:
        recommended_step = "step_short_seq"
        extended_range = False
        observed_notes = [
            {"spelling": "C4", "pitch": 60, "clef": "treble"},
            {"spelling": "D4", "pitch": 62, "clef": "treble"},
            {"spelling": "E4", "pitch": 64, "clef": "treble"},
        ]
        summary_he = "זיהוי דו–רה–מי טוב מאוד! מומלץ להתחיל משלב 2 (רצף קצר של 4 תווים)."
    else:
        recommended_step = "step_single_note"
        extended_range = False
        observed_notes = [{"spelling": "C4", "pitch": 60, "clef": "treble"}] if p1 else []
        summary_he = "נתחיל בנוחות משלב 1 (זיהוי תו בודד בחמשה ובקליד) ללא לחץ זמן."

    return {
        "status": "completed",
        "duration_s": round(max(0.0, float(duration_s)), 1),
        "recommended_step": recommended_step,
        "extended_range": extended_range,
        "task_outcomes": outcomes,
        "observed_notes": observed_notes,
        "summary_he": summary_he,
    }
