"""Strict V1.3 local learner profiles (2 isolated profiles, no comparative ranking, no raw MIDI stored)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_PROFILES_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "local_profiles" / "music_mentor_v1.sqlite3"

SKILL_STAGES = ("exposed", "practicing", "mastered", "retained")
STAGE_RANK = {stage: idx for idx, stage in enumerate(SKILL_STAGES)}

DEFAULT_PROFILES: tuple[tuple[str, str], ...] = (
    ("learner_1", "לומד 1"),
    ("learner_2", "לומד 2"),
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _promote_stage(current: str | None, candidate: str) -> str:
    if candidate not in STAGE_RANK:
        raise ValueError(f"invalid skill stage {candidate!r}; expected one of {SKILL_STAGES}")
    if current is None or current not in STAGE_RANK:
        return candidate
    return candidate if STAGE_RANK[candidate] > STAGE_RANK[current] else current


@dataclass(frozen=True)
class LearnerProfileSummary:
    profile_id: str
    display_name: str
    current_step_id: str
    diagnosis_status: str  # "not_started" | "completed" | "skipped"
    diagnosis_recommended_step: str | None
    extended_range: bool
    mastered_skills: dict[str, str]
    known_notes: list[dict[str, object]]
    attempts_count: int
    retention_count: int
    last_practice_date: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_id": self.profile_id,
            "display_name": self.display_name,
            "current_step_id": self.current_step_id,
            "diagnosis_status": self.diagnosis_status,
            "diagnosis_recommended_step": self.diagnosis_recommended_step,
            "extended_range": self.extended_range,
            "mastered_skills": dict(self.mastered_skills),
            "known_notes": list(self.known_notes),
            "attempts_count": self.attempts_count,
            "retention_count": self.retention_count,
            "last_practice_date": self.last_practice_date,
        }


class ProfileStoreV1:
    """Local SQLite store for strictly isolated V1 learner profiles.

    Per V1.3:
    - Stores per-profile: id, mastered_skills, known_notes (with octave + clef),
      attempts, retention_results. (V2 fields like known_rhythms, successful_songs,
      preferred_practice_duration are intentionally excluded from V1.)
    - No raw MIDI stream is stored permanently.
    - No comparative ranking between learners.
    - Supports full JSON export and isolated single-profile reset.
    """

    def __init__(self, db_path: str | Path = DEFAULT_PROFILES_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._seed_default_profiles()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    profile_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    current_step_id TEXT NOT NULL DEFAULT 'step_single_note',
                    diagnosis_status TEXT NOT NULL DEFAULT 'not_started',
                    diagnosis_recommended_step TEXT,
                    extended_range INTEGER NOT NULL DEFAULT 0,
                    mastered_skills_json TEXT NOT NULL DEFAULT '{}',
                    known_notes_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS profile_attempts (
                    attempt_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    lesson_id TEXT NOT NULL,
                    lesson_version INTEGER NOT NULL,
                    piece_id TEXT NOT NULL,
                    phrase_id TEXT,
                    step_id TEXT,
                    mode TEXT NOT NULL,
                    effective_mode TEXT NOT NULL,
                    active_duration_s REAL NOT NULL DEFAULT 0.0,
                    attempt_number INTEGER NOT NULL DEFAULT 1,
                    time_to_success_s REAL,
                    accuracy_ratio TEXT,
                    accuracy_percent REAL,
                    meets_90 INTEGER NOT NULL DEFAULT 0,
                    wrong_count INTEGER NOT NULL DEFAULT 0,
                    missing_count INTEGER NOT NULL DEFAULT 0,
                    extra_count INTEGER NOT NULL DEFAULT 0,
                    hints_used INTEGER NOT NULL DEFAULT 0,
                    rhythm_percent REAL,
                    is_repeat_practice INTEGER NOT NULL DEFAULT 0,
                    enjoyment_rating INTEGER,
                    disconnected INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS profile_retention_results (
                    retention_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    piece_id TEXT NOT NULL,
                    phrase_id TEXT,
                    accuracy_ratio TEXT NOT NULL,
                    accuracy_percent REAL NOT NULL,
                    passed_80 INTEGER NOT NULL,
                    hints_used INTEGER NOT NULL,
                    prior_demo_used INTEGER NOT NULL,
                    clean_retention INTEGER NOT NULL,
                    note TEXT
                );
                """
            )

    def _seed_default_profiles(self) -> None:
        now = _utc_now_iso()
        with self._connect() as conn:
            for pid, default_name in DEFAULT_PROFILES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO profiles (profile_id, display_name, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (pid, default_name, now),
                )

    def _require_profile_row(self, conn: sqlite3.Connection, profile_id: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM profiles WHERE profile_id = ?", (profile_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown profile_id {profile_id!r}")
        return row

    def list_profiles(self) -> list[dict[str, object]]:
        """List profile IDs and display names only (never comparative rankings!)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT profile_id, display_name, current_step_id, diagnosis_status FROM profiles ORDER BY profile_id"
            ).fetchall()
            return [
                {
                    "profile_id": str(r["profile_id"]),
                    "display_name": str(r["display_name"]),
                    "current_step_id": str(r["current_step_id"]),
                    "diagnosis_status": str(r["diagnosis_status"]),
                }
                for r in rows
            ]

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        """Return full isolated V1 profile document (progress relative to self only)."""
        with self._connect() as conn:
            row = self._require_profile_row(conn, profile_id)
            attempts = conn.execute(
                "SELECT * FROM profile_attempts WHERE profile_id = ? ORDER BY created_at ASC, rowid ASC",
                (profile_id,),
            ).fetchall()
            retentions = conn.execute(
                "SELECT * FROM profile_retention_results WHERE profile_id = ? ORDER BY created_at ASC, rowid ASC",
                (profile_id,),
            ).fetchall()

        mastered_skills = json.loads(row["mastered_skills_json"])
        known_notes = json.loads(row["known_notes_json"])
        attempts_list = [self._attempt_row_to_dict(a) for a in attempts]
        retention_list = [self._retention_row_to_dict(r) for r in retentions]

        last_practice_date: str | None = None
        if attempts_list:
            last_practice_date = str(attempts_list[-1]["created_at"])[:10]

        today_str = _utc_now_iso()[:10]
        has_mastered = any(stage in {"mastered", "retained"} for stage in mastered_skills.values())
        retention_due = bool(has_mastered and last_practice_date is not None and last_practice_date < today_str)

        return {
            "id": str(row["profile_id"]),
            "profile_id": str(row["profile_id"]),
            "display_name": str(row["display_name"]),
            "current_step_id": str(row["current_step_id"]),
            "diagnosis_status": str(row["diagnosis_status"]),
            "diagnosis_recommended_step": row["diagnosis_recommended_step"],
            "extended_range": bool(row["extended_range"]),
            "mastered_skills": mastered_skills,
            "known_notes": known_notes,
            "attempts": attempts_list,
            "retention_results": retention_list,
            "last_practice_date": last_practice_date,
            "retention_due": retention_due,
            "updated_at": str(row["updated_at"]),
        }

    def rename_profile(self, profile_id: str, new_display_name: str) -> dict[str, Any]:
        cleaned = new_display_name.strip()
        if not cleaned or len(cleaned) > 40:
            raise ValueError("display_name must be 1..40 non-empty characters")
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                "UPDATE profiles SET display_name = ?, updated_at = ? WHERE profile_id = ?",
                (cleaned, _utc_now_iso(), profile_id),
            )
        return self.get_profile(profile_id)

    def set_current_step(self, profile_id: str, step_id: str) -> dict[str, Any]:
        cleaned = step_id.strip()
        if not cleaned:
            raise ValueError("step_id must be non-empty")
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                "UPDATE profiles SET current_step_id = ?, updated_at = ? WHERE profile_id = ?",
                (cleaned, _utc_now_iso(), profile_id),
            )
        return self.get_profile(profile_id)

    def update_skill_stage(self, profile_id: str, skill_id: str, stage: str) -> None:
        if stage not in STAGE_RANK:
            raise ValueError(f"invalid skill stage {stage!r}")
        with self._connect() as conn:
            row = self._require_profile_row(conn, profile_id)
            skills: dict[str, str] = json.loads(row["mastered_skills_json"])
            skills[skill_id] = _promote_stage(skills.get(skill_id), stage)
            conn.execute(
                "UPDATE profiles SET mastered_skills_json = ?, updated_at = ? WHERE profile_id = ?",
                (json.dumps(skills, ensure_ascii=False), _utc_now_iso(), profile_id),
            )

    def upsert_known_notes(
        self,
        profile_id: str,
        notes: list[dict[str, object]],
        *,
        stage: str,
    ) -> None:
        """Record known notes including octave and clef (per V1.3)."""
        if stage not in STAGE_RANK:
            raise ValueError(f"invalid note stage {stage!r}")
        with self._connect() as conn:
            row = self._require_profile_row(conn, profile_id)
            existing: list[dict[str, object]] = json.loads(row["known_notes_json"])
            by_key: dict[tuple[str, str], dict[str, object]] = {
                (str(item["spelling"]), str(item["clef"])): item for item in existing
            }
            for item in notes:
                spelling = str(item["spelling"])
                clef = str(item["clef"])
                pitch = int(item["pitch"])
                key = (spelling, clef)
                prev_stage = str(by_key[key]["stage"]) if key in by_key else None
                by_key[key] = {
                    "spelling": spelling,
                    "pitch": pitch,
                    "clef": clef,
                    "stage": _promote_stage(prev_stage, stage),
                }
            updated = sorted(by_key.values(), key=lambda x: (str(x["clef"]), int(x["pitch"]), str(x["spelling"])))
            conn.execute(
                "UPDATE profiles SET known_notes_json = ?, updated_at = ? WHERE profile_id = ?",
                (json.dumps(updated, ensure_ascii=False), _utc_now_iso(), profile_id),
            )

    def save_diagnosis_result(
        self,
        profile_id: str,
        *,
        status: str,
        recommended_step: str,
        extended_range: bool,
        observed_notes: list[dict[str, object]] | None = None,
    ) -> dict[str, Any]:
        if status not in {"completed", "skipped"}:
            raise ValueError("diagnosis status must be 'completed' or 'skipped'")
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                """
                UPDATE profiles
                SET diagnosis_status = ?,
                    diagnosis_recommended_step = ?,
                    extended_range = ?,
                    current_step_id = ?,
                    updated_at = ?
                WHERE profile_id = ?
                """,
                (status, recommended_step, 1 if extended_range else 0, recommended_step, _utc_now_iso(), profile_id),
            )
        if observed_notes:
            # Per V1.3: a single diagnosis try NEVER grants 'mastered' — only 'practicing'!
            self.upsert_known_notes(profile_id, observed_notes, stage="practicing")
        return self.get_profile(profile_id)

    def record_attempt(
        self,
        profile_id: str,
        *,
        attempt_id: str,
        lesson_id: str,
        lesson_version: int,
        piece_id: str,
        phrase_id: str | None,
        step_id: str | None,
        mode: str,
        effective_mode: str,
        active_duration_s: float = 0.0,
        accuracy_ratio: str | None = None,
        accuracy_percent: float | None = None,
        meets_90: bool = False,
        wrong_count: int = 0,
        missing_count: int = 0,
        extra_count: int = 0,
        hints_used: int = 0,
        rhythm_percent: float | None = None,
        enjoyment_rating: int | None = None,
        disconnected: bool = False,
        created_at: str | None = None,
        independent_block_passed: bool = False,
        notes_in_scope: list[dict[str, object]] | None = None,
    ) -> dict[str, Any]:
        if enjoyment_rating is not None and not (1 <= int(enjoyment_rating) <= 5):
            raise ValueError("enjoyment_rating must be 1..5 when provided")
        timestamp = created_at or _utc_now_iso()

        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            prev_count = conn.execute(
                "SELECT COUNT(*) AS c FROM profile_attempts WHERE profile_id = ? AND piece_id = ? AND COALESCE(step_id, '') = COALESCE(?, '')",
                (profile_id, piece_id, step_id),
            ).fetchone()["c"]
            attempt_number = int(prev_count) + 1
            is_repeat = 1 if attempt_number > 1 else 0

            time_to_success: float | None = None
            if meets_90 and not disconnected:
                prior_dur = conn.execute(
                    "SELECT COALESCE(SUM(active_duration_s), 0.0) AS total FROM profile_attempts WHERE profile_id = ? AND piece_id = ? AND COALESCE(step_id, '') = COALESCE(?, '')",
                    (profile_id, piece_id, step_id),
                ).fetchone()["total"]
                time_to_success = round(float(prior_dur) + max(0.0, float(active_duration_s)), 2)

            conn.execute(
                """
                INSERT INTO profile_attempts (
                    attempt_id, profile_id, created_at, lesson_id, lesson_version,
                    piece_id, phrase_id, step_id, mode, effective_mode,
                    active_duration_s, attempt_number, time_to_success_s,
                    accuracy_ratio, accuracy_percent, meets_90,
                    wrong_count, missing_count, extra_count, hints_used,
                    rhythm_percent, is_repeat_practice, enjoyment_rating, disconnected
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    profile_id,
                    timestamp,
                    lesson_id,
                    int(lesson_version),
                    piece_id,
                    phrase_id,
                    step_id,
                    mode,
                    effective_mode,
                    round(max(0.0, float(active_duration_s)), 2),
                    attempt_number,
                    time_to_success,
                    accuracy_ratio,
                    accuracy_percent,
                    1 if meets_90 else 0,
                    int(wrong_count),
                    int(missing_count),
                    int(extra_count),
                    int(hints_used),
                    rhythm_percent,
                    is_repeat,
                    int(enjoyment_rating) if enjoyment_rating is not None else None,
                    1 if disconnected else 0,
                ),
            )

        # Update skill & note stages strictly following V1.3 mastery rules:
        # NEVER grant 'mastered' from a single try or any try with hints!
        skill_key = step_id or f"{piece_id}:{phrase_id or 'full'}"
        if not disconnected:
            if independent_block_passed and hints_used == 0 and effective_mode == "independent_test":
                self.update_skill_stage(profile_id, skill_key, "mastered")
                if notes_in_scope:
                    self.upsert_known_notes(profile_id, notes_in_scope, stage="mastered")
            else:
                stage = "practicing" if mode != "demo" else "exposed"
                self.update_skill_stage(profile_id, skill_key, stage)
                if notes_in_scope:
                    self.upsert_known_notes(profile_id, notes_in_scope, stage=stage)

        return self.get_profile(profile_id)

    def set_attempt_enjoyment(self, profile_id: str, attempt_id: str, rating: int) -> dict[str, Any]:
        if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
            raise ValueError("enjoyment_rating must be an integer 1..5")
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            cur = conn.execute(
                "UPDATE profile_attempts SET enjoyment_rating = ? WHERE profile_id = ? AND attempt_id = ?",
                (rating, profile_id, attempt_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"attempt {attempt_id!r} not found for profile {profile_id!r}")
        return self.get_profile(profile_id)

    def record_retention_result(
        self,
        profile_id: str,
        *,
        retention_id: str,
        piece_id: str,
        phrase_id: str | None,
        accuracy_ratio: str,
        accuracy_percent: float,
        passed_80: bool,
        hints_used: int,
        prior_demo_used: bool,
        skill_id: str | None = None,
        notes_in_scope: list[dict[str, object]] | None = None,
        note: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        clean_retention = bool(passed_80 and hints_used == 0 and not prior_demo_used)
        timestamp = created_at or _utc_now_iso()
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                """
                INSERT INTO profile_retention_results (
                    retention_id, profile_id, created_at, piece_id, phrase_id,
                    accuracy_ratio, accuracy_percent, passed_80, hints_used,
                    prior_demo_used, clean_retention, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    retention_id,
                    profile_id,
                    timestamp,
                    piece_id,
                    phrase_id,
                    accuracy_ratio,
                    accuracy_percent,
                    1 if passed_80 else 0,
                    int(hints_used),
                    1 if prior_demo_used else 0,
                    1 if clean_retention else 0,
                    note,
                ),
            )
        if clean_retention:
            target_skill = skill_id or f"{piece_id}:{phrase_id or 'full'}"
            self.update_skill_stage(profile_id, target_skill, "retained")
            if notes_in_scope:
                self.upsert_known_notes(profile_id, notes_in_scope, stage="retained")
        return self.get_profile(profile_id)

    def export_profile(self, profile_id: str) -> dict[str, Any]:
        """Export one isolated profile to portable JSON without touching any other profile."""
        data = self.get_profile(profile_id)
        return {
            "export_schema_version": 1,
            "exported_at": _utc_now_iso(),
            "profile": data,
        }

    def reset_profile(self, profile_id: str) -> dict[str, Any]:
        """Reset one learner profile completely while leaving all other profiles untouched."""
        with self._connect() as conn:
            row = self._require_profile_row(conn, profile_id)
            display_name = str(row["display_name"])
            conn.execute("DELETE FROM profile_attempts WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM profile_retention_results WHERE profile_id = ?", (profile_id,))
            conn.execute(
                """
                UPDATE profiles
                SET display_name = ?,
                    current_step_id = 'step_single_note',
                    diagnosis_status = 'not_started',
                    diagnosis_recommended_step = NULL,
                    extended_range = 0,
                    mastered_skills_json = '{}',
                    known_notes_json = '[]',
                    updated_at = ?
                WHERE profile_id = ?
                """,
                (display_name, _utc_now_iso(), profile_id),
            )
        return self.get_profile(profile_id)

    @staticmethod
    def _attempt_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
        return {
            "attempt_id": str(row["attempt_id"]),
            "created_at": str(row["created_at"]),
            "lesson_id": str(row["lesson_id"]),
            "lesson_version": int(row["lesson_version"]),
            "piece_id": str(row["piece_id"]),
            "phrase_id": row["phrase_id"],
            "step_id": row["step_id"],
            "mode": str(row["mode"]),
            "effective_mode": str(row["effective_mode"]),
            "active_duration_s": float(row["active_duration_s"]),
            "attempt_number": int(row["attempt_number"]),
            "time_to_success_s": row["time_to_success_s"],
            "accuracy_ratio": row["accuracy_ratio"],
            "accuracy_percent": row["accuracy_percent"],
            "meets_90": bool(row["meets_90"]),
            "error_counts": {
                "wrong": int(row["wrong_count"]),
                "missing": int(row["missing_count"]),
                "extra": int(row["extra_count"]),
            },
            "hints_used": int(row["hints_used"]),
            "rhythm_percent": row["rhythm_percent"],
            "is_repeat_practice": bool(row["is_repeat_practice"]),
            "enjoyment_rating": row["enjoyment_rating"],
            "disconnected": bool(row["disconnected"]),
        }

    @staticmethod
    def _retention_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
        return {
            "retention_id": str(row["retention_id"]),
            "created_at": str(row["created_at"]),
            "piece_id": str(row["piece_id"]),
            "phrase_id": row["phrase_id"],
            "accuracy_ratio": str(row["accuracy_ratio"]),
            "accuracy_percent": float(row["accuracy_percent"]),
            "passed_80": bool(row["passed_80"]),
            "hints_used": int(row["hints_used"]),
            "prior_demo_used": bool(row["prior_demo_used"]),
            "clean_retention": bool(row["clean_retention"]),
            "note": row["note"],
        }
