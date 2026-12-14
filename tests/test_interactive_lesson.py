import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_manual_hebrew_lesson_practice_explain_stop():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, str(ROOT / "tools/interactive_lesson.py")], cwd=ROOT,
                            input="תרגל\nלמה\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("כל התווים שזוהו תואמים לתרגיל") == 2
    assert "השיעור הסתיים" in result.stdout


def test_interactive_history_survives_restart(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    command = [sys.executable, str(ROOT / "tools/interactive_lesson.py"), "--history", str(tmp_path / "attempts.sqlite")]
    first = subprocess.run(command, cwd=ROOT, input="תרגל\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert first.returncode == 0 and "הניסיון נשמר" in first.stdout
    second = subprocess.run(command, cwd=ROOT, input="היסטוריה\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert second.returncode == 0 and "ניסיונות שמורים: 1" in second.stdout
    assert "מצב סימולציה" in second.stdout


def test_interactive_section_practice_and_reset():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, str(ROOT / "tools/interactive_lesson.py")], cwd=ROOT,
                            input="קטע\n2 4\nתרגל\nתרגיל מלא\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    assert "Section: Ascending Step Study (2-4) | notes: 62 64 65" in result.stdout
    assert "כל התווים שזוהו תואמים לתרגיל" in result.stdout
    assert "Exercise: Ascending Step Study | notes: 60 62 64 65 67 69 71 72" in result.stdout


def test_suggested_section_then_corrected_simulated_retry():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, str(ROOT / "tools/interactive_lesson.py"), "--demo-wrong-index", "3"], cwd=ROOT,
                            input="תרגל\nמיקוד\nתרגל\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    assert "Suggested section: 2-4" in result.stdout
    assert "Focused section: Ascending Step Study (2-4) | notes: 62 64 65" in result.stdout
    assert "כל התווים שזוהו תואמים לתרגיל" in result.stdout


def test_simulated_history_never_suggests_mastery(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    command = [sys.executable, str(ROOT / "tools/interactive_lesson.py"), "--history", str(tmp_path / "attempts.sqlite")]
    result = subprocess.run(command, cwd=ROOT, input="תרגל\nתרגל\nתרגל\nמה הבא\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    assert "סימולציה אינה מודדת את הנגינה" in result.stdout


def test_text_lesson_pause_does_not_start_attempt():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, str(ROOT / "tools/interactive_lesson.py")], cwd=ROOT,
                            input="השהה\nתרגל\nהמשך\nתרגל\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0
    assert result.stdout.count("כל התווים שזוהו תואמים לתרגיל") == 1
    assert "השיעור מושהה" in result.stdout


def test_stop_takes_precedence_when_text_lesson_is_paused():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, str(ROOT / "tools/interactive_lesson.py")], cwd=ROOT,
                            input="השהה\nעצור\n", capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0 and "השיעור הסתיים" in result.stdout
