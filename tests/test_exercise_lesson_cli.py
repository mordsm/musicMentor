import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_simulated_lesson_runs_and_identifies_wrong_note():
    result = subprocess.run([sys.executable, str(ROOT / "tools/exercise_lesson.py"), "--wrong-index", "3"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "wrong: 1" in result.stdout
    assert "Note 3: played 65, expected 64" in result.stdout


def test_invalid_exercise_is_rejected():
    result = subprocess.run([sys.executable, str(ROOT / "tools/exercise_lesson.py"), "--melody-id", "missing"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0
    assert "unknown exercise" in result.stderr
