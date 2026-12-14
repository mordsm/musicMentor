from app.lesson.commands import Command, parse_command


def test_hebrew_commands_and_unknown():
    assert parse_command("  לאט   יותר ") == Command.SLOWER
    assert parse_command("חזור") == Command.PRACTICE
    assert parse_command("עצור") == Command.STOP
    assert parse_command("אחר") == Command.UNKNOWN


def test_history_command():
    assert parse_command("היסטוריה") == Command.HISTORY


def test_section_commands():
    assert parse_command("קטע") == Command.SECTION
    assert parse_command("תרגיל מלא") == Command.FULL


def test_focus_command():
    assert parse_command("מיקוד") == Command.FOCUS


def test_next_step_command():
    assert parse_command("מה הבא") == Command.NEXT


def test_recognized_command_accepts_terminal_punctuation():
    assert parse_command("עצור.") == Command.STOP
    assert parse_command(" הדגם! ") == Command.DEMONSTRATE
    assert parse_command("אל תעצור.") == Command.UNKNOWN


def test_common_hebrew_voice_command_variants():
    assert parse_command("תדגים.") == Command.DEMONSTRATE
    assert parse_command("יותר לאט!") == Command.SLOWER
    assert parse_command("עצור את השיעור.") == Command.STOP
    assert parse_command("תגל") == Command.PRACTICE


def test_pause_command_is_recognized():
    assert parse_command("השהה") == Command.PAUSE
