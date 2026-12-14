"""Simple pitch-only next-step guidance for comparable stored attempts."""
from dataclasses import dataclass


@dataclass(frozen=True)
class NextStep:
    action: str
    reason: str


def next_step(rows, *, source):
    if not rows:
        return NextStep("practice", "No saved attempts for this exercise and input source.")
    if source == "simulated":
        return NextStep("try_real_input", "Simulated attempts do not measure a student's playing.")
    recent = rows[-3:]
    if len(recent) < 3:
        return NextStep("repeat", "Fewer than three comparable attempts are available.")
    if all(row["correct"] > 0 and row["wrong"] == row["missing"] == row["extra"] == 0 for row in recent):
        return NextStep("consider_next", "Three recent attempts matched the target pitches; timing and technique were not assessed.")
    return NextStep("focused_practice", "At least one of the last three attempts had a pitch or note-count mismatch.")
