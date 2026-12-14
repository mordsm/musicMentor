"""Local opt-in history for completed exercise attempts; no audio is stored."""

from datetime import UTC, datetime
import sqlite3

from app.api.exercise import ExerciseStatus


class AttemptHistory:
    def __init__(self, path):
        self.connection = sqlite3.connect(str(path))
        self.connection.execute("""CREATE TABLE IF NOT EXISTS attempts (
            attempt_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
            melody_id TEXT NOT NULL, source TEXT NOT NULL,
            correct INTEGER NOT NULL, wrong INTEGER NOT NULL,
            missing INTEGER NOT NULL, extra INTEGER NOT NULL,
            mean_confidence REAL
        )""")
        self.connection.commit()

    def record(self, attempt_id, melody_id, source, result):
        if result.status != ExerciseStatus.READY or result.alignment is None:
            raise ValueError("only analyzed attempts can be stored")
        alignment = result.alignment
        notes = [event.performed_note for event in alignment.events if event.performed_note is not None]
        confidence = sum(n.confidence for n in notes) / len(notes) if notes else None
        with self.connection:
            self.connection.execute(
                "INSERT INTO attempts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (attempt_id, datetime.now(UTC).isoformat(), melody_id, source,
                 alignment.correct_count, alignment.wrong_count, alignment.missing_count,
                 alignment.extra_count, confidence),
            )

    def list_attempts(self, melody_id, source):
        self.connection.row_factory = sqlite3.Row
        rows = self.connection.execute(
            "SELECT * FROM attempts WHERE melody_id = ? AND source = ? ORDER BY rowid",
            (melody_id, source),
        ).fetchall()
        return tuple(dict(row) for row in rows)

    def close(self):
        self.connection.close()
