import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from app.api.exercise import ExerciseResult, ExerciseStatus, evaluate_exercise
from app.melody.models import Melody, NoteEvent
from app.progress.attempt_history import AttemptHistory

ROOT = Path(__file__).resolve().parents[1]


def test_history_persists_and_separates_exercise_and_source(tmp_path):
    path = tmp_path / "history.sqlite"
    ref = Melody.from_notes("exercise", "exercise", (NoteEvent(60),))
    result = evaluate_exercise(ref, ref)
    store = AttemptHistory(path)
    store.record("one", "exercise", "simulated", result)
    store.record("two", "exercise", "microphone", result)
    with pytest.raises(sqlite3.IntegrityError):
        store.record("one", "exercise", "simulated", result)
    with pytest.raises(ValueError):
        store.record("three", "exercise", "simulated", ExerciseResult(ExerciseStatus.RETRY, "retry"))
    store.close()
    store = AttemptHistory(path)
    rows = store.list_attempts("exercise", "simulated")
    assert len(rows) == 1 and rows[0]["correct"] == 1
    assert len(store.list_attempts("exercise", "microphone")) == 1
    assert not store.list_attempts("other", "simulated")
    store.close()


def test_cli_saves_attempts_across_runs(tmp_path):
    path = tmp_path / "history.sqlite"
    command = [sys.executable, str(ROOT / "tools/exercise_lesson.py"), "--history", str(path)]
    for count in (1, 2):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert f"{count} attempts" in result.stdout
