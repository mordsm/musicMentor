"""Strict V1.3 local learner profiles (2 isolated profiles, no comparative ranking, no raw MIDI stored)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_PROFILES_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "local_profiles" / "music_mentor_v1.sqlite3"
CURRENT_SCHEMA_VERSION = 2

SKILL_STAGES = ("exposed", "practicing", "mastered", "retained")
STAGE_RANK = {stage: idx for idx, stage in enumerate(SKILL_STAGES)}

TEACHER_MASTERY_STATUSES = ("introduced", "guided", "independent", "retained", "needs_review", "unverified")
TEACHER_MASTERY_RANK = {
    "unverified": 0,
    "introduced": 1,
    "needs_review": 2,
    "guided": 3,
    "independent": 4,
    "retained": 5,
}

DEFAULT_PROFILES: tuple[tuple[str, str], ...] = (
    ("learner_1", "לומד 1"),
    ("learner_2", "לומד 2"),
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _local_today_iso() -> str:
    return datetime.now().astimezone().date().isoformat()


def _iso_to_local_date(ts: str | None) -> str | None:
    if not ts:
        return None
    raw = str(ts).strip()
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        return raw
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            return dt.astimezone().date().isoformat()
        return dt.date().isoformat()
    except ValueError:
        return raw[:10] if len(raw) >= 10 else None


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

    def __init__(
        self,
        db_path: str | Path = DEFAULT_PROFILES_DB_PATH,
        *,
        local_date_fn: Callable[[], str] | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local_date_fn: Callable[[], str] = local_date_fn or _local_today_iso
        self.last_backup_path: Path | None = None
        self._init_db()
        self._seed_default_profiles()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _backup_before_migration(self, from_version: int) -> Path:
        backup_path = self.db_path.with_name(f"{self.db_path.stem}.v{from_version}.bak{self.db_path.suffix}")
        src = sqlite3.connect(str(self.db_path))
        dst = sqlite3.connect(str(backup_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        self.last_backup_path = backup_path
        return backup_path

    def rollback_to_backup(self, backup_path: str | Path) -> None:
        """Restore the SQLite database atomically from a pre-migration backup."""
        src_path = Path(backup_path)
        if not src_path.exists():
            raise FileNotFoundError(f"backup not found: {src_path}")
        src = sqlite3.connect(str(src_path))
        dst = sqlite3.connect(str(self.db_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def get_schema_version(self) -> int:
        with self._connect() as conn:
            has_meta = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
            ).fetchone()
            if not has_meta:
                return 1
            row = conn.execute("SELECT value FROM schema_meta WHERE key = 'schema_version'").fetchone()
            return int(row["value"]) if row is not None else 1

    def _init_db(self) -> None:
        existed_before = self.db_path.exists() and self.db_path.stat().st_size > 0
        if existed_before:
            with self._connect() as probe:
                has_profiles = probe.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='profiles'"
                ).fetchone()
                has_meta = probe.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
                ).fetchone()
                current_v = 1
                if has_meta:
                    row = probe.execute("SELECT value FROM schema_meta WHERE key = 'schema_version'").fetchone()
                    if row is not None:
                        current_v = int(row["value"])
            if has_profiles and current_v < CURRENT_SCHEMA_VERSION:
                self._backup_before_migration(current_v)

        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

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

                -- Additive v2 tables for Teacher Upgrade Phase 2 (§10):
                -- Aggregates & checkpoints only; NEVER raw MIDI streams or learner comparisons.
                CREATE TABLE IF NOT EXISTS learner_preferences (
                    profile_id TEXT PRIMARY KEY REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    teacher_name TEXT NOT NULL DEFAULT 'Emma',
                    preferred_voice TEXT NOT NULL DEFAULT '',
                    preferred_tempo_scale REAL NOT NULL DEFAULT 1.0,
                    lesson_length_min INTEGER NOT NULL DEFAULT 12,
                    hint_preference TEXT NOT NULL DEFAULT 'H3',
                    energy_mode TEXT NOT NULL DEFAULT 'calm',
                    communication_style TEXT NOT NULL DEFAULT 'balanced',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS teacher_sessions (
                    session_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    local_date TEXT NOT NULL,
                    goal_summary TEXT NOT NULL DEFAULT '',
                    completed_units_json TEXT NOT NULL DEFAULT '[]',
                    skipped_units_json TEXT NOT NULL DEFAULT '[]',
                    unresolved_skill_id TEXT,
                    next_goal_unit_id TEXT,
                    checkpoint_json TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS skill_evidence (
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    piece_id TEXT NOT NULL,
                    piece_revision INTEGER NOT NULL,
                    segment_id TEXT NOT NULL,
                    skill_type TEXT NOT NULL DEFAULT 'pitch',
                    attempts_count INTEGER NOT NULL DEFAULT 0,
                    last_first_pass_percent REAL,
                    last_completion_percent REAL,
                    last_independence_percent REAL,
                    last_hint_level TEXT NOT NULL DEFAULT 'H3',
                    mastery_status TEXT NOT NULL DEFAULT 'introduced',
                    last_success_at TEXT,
                    review_due_date TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, piece_id, piece_revision, segment_id)
                );

                CREATE TABLE IF NOT EXISTS error_aggregates (
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    piece_id TEXT NOT NULL,
                    piece_revision INTEGER NOT NULL,
                    segment_id TEXT NOT NULL,
                    transition_key TEXT NOT NULL,
                    error_count INTEGER NOT NULL DEFAULT 0,
                    last_occurred_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, piece_id, piece_revision, segment_id, transition_key)
                );

                CREATE TABLE IF NOT EXISTS intervention_outcomes (
                    outcome_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE CASCADE,
                    session_id TEXT,
                    piece_id TEXT NOT NULL,
                    piece_revision INTEGER NOT NULL,
                    segment_id TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    before_first_pass_percent REAL,
                    after_first_pass_percent REAL,
                    delta_pp REAL,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Idempotent additive column upgrade for existing v2 DBs
            pref_cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(learner_preferences)").fetchall()}
            if "energy_mode" not in pref_cols:
                conn.execute("ALTER TABLE learner_preferences ADD COLUMN energy_mode TEXT NOT NULL DEFAULT 'calm'")
            if "communication_style" not in pref_cols:
                conn.execute("ALTER TABLE learner_preferences ADD COLUMN communication_style TEXT NOT NULL DEFAULT 'balanced'")

            conn.execute(
                "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                (str(CURRENT_SCHEMA_VERSION),),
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
                conn.execute(
                    """
                    INSERT OR IGNORE INTO learner_preferences (profile_id, updated_at)
                    VALUES (?, ?)
                    """,
                    (pid, now),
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
            last_practice_date = _iso_to_local_date(str(attempts_list[-1]["created_at"]))

        # §8 & T14: Consistent local calendar date retention check.
        # A missed review date remains due — NEVER auto-failed!
        today_local = self._local_date_fn()
        has_mastered = any(stage in {"mastered", "retained"} for stage in mastered_skills.values())
        unretained_mastered = [sid for sid, stg in mastered_skills.items() if stg == "mastered"]
        last_clean_retention_date: str | None = None
        for r in reversed(retention_list):
            if r.get("clean_retention"):
                last_clean_retention_date = _iso_to_local_date(str(r["created_at"]))
                break

        with self._connect() as conn:
            due_ev_rows = conn.execute(
                """
                SELECT segment_id FROM skill_evidence
                WHERE profile_id = ?
                  AND (
                      mastery_status = 'needs_review'
                      OR (review_due_date IS NOT NULL AND review_due_date <= ? AND mastery_status != 'retained')
                  )
                ORDER BY updated_at ASC
                """,
                (profile_id, today_local),
            ).fetchall()
        due_evidence_segments = [str(r["segment_id"]) for r in due_ev_rows]

        date_elapsed = last_practice_date is not None and last_practice_date < today_local
        not_retained_today = last_clean_retention_date is None or last_clean_retention_date < today_local
        retention_due = bool(
            (has_mastered and date_elapsed and (bool(unretained_mastered) or not_retained_today))
            or bool(due_evidence_segments)
        )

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
            "local_today": today_local,
            "retention_due": retention_due,
            "retention_due_skills": sorted(set(unretained_mastered + due_evidence_segments)),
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

    # ------------------------------------------------------------------
    # Phase 2: Additive Learner Memory, Preferences & Checkpoints (§10)
    # ------------------------------------------------------------------

    def get_preferences(self, profile_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            row = conn.execute("SELECT * FROM learner_preferences WHERE profile_id = ?", (profile_id,)).fetchone()
            if row is None:
                now = _utc_now_iso()
                conn.execute(
                    "INSERT INTO learner_preferences (profile_id, updated_at) VALUES (?, ?)",
                    (profile_id, now),
                )
                row = conn.execute("SELECT * FROM learner_preferences WHERE profile_id = ?", (profile_id,)).fetchone()
        return {
            "profile_id": str(row["profile_id"]),
            "teacher_name": str(row["teacher_name"]),
            "preferred_voice": str(row["preferred_voice"]),
            "preferred_tempo_scale": float(row["preferred_tempo_scale"]),
            "lesson_length_min": int(row["lesson_length_min"]),
            "hint_preference": str(row["hint_preference"]),
            "energy_mode": str(row["energy_mode"]),
            "communication_style": str(row["communication_style"]),
            "updated_at": str(row["updated_at"]),
        }

    def update_preferences(
        self,
        profile_id: str,
        *,
        teacher_name: str | None = None,
        preferred_voice: str | None = None,
        preferred_tempo_scale: float | None = None,
        lesson_length_min: int | None = None,
        hint_preference: str | None = None,
        energy_mode: str | None = None,
        communication_style: str | None = None,
    ) -> dict[str, Any]:
        current = self.get_preferences(profile_id)
        t_name = current["teacher_name"] if teacher_name is None else (teacher_name.strip() or "Emma")[:32]
        voice = current["preferred_voice"] if preferred_voice is None else str(preferred_voice).strip()[:120]
        tempo = (
            current["preferred_tempo_scale"]
            if preferred_tempo_scale is None
            else max(0.5, min(1.25, float(preferred_tempo_scale)))
        )
        length_min = (
            current["lesson_length_min"]
            if lesson_length_min is None
            else max(5, min(45, int(lesson_length_min)))
        )
        hint_pref = current["hint_preference"] if hint_preference is None else str(hint_preference).upper()
        if hint_pref not in {"H3", "H2", "H1", "H0"}:
            raise ValueError(f"invalid hint_preference {hint_pref!r}; expected H3/H2/H1/H0")
        e_mode = current["energy_mode"] if energy_mode is None else str(energy_mode).strip().lower()
        if e_mode not in {"calm", "focused", "short"}:
            raise ValueError(f"invalid energy_mode {e_mode!r}; expected calm/focused/short")
        c_style = current["communication_style"] if communication_style is None else str(communication_style).strip().lower()
        if c_style not in {"concise", "balanced", "detailed"}:
            raise ValueError(f"invalid communication_style {c_style!r}; expected concise/balanced/detailed")

        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                """
                INSERT INTO learner_preferences (
                    profile_id, teacher_name, preferred_voice, preferred_tempo_scale,
                    lesson_length_min, hint_preference, energy_mode, communication_style, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    teacher_name = excluded.teacher_name,
                    preferred_voice = excluded.preferred_voice,
                    preferred_tempo_scale = excluded.preferred_tempo_scale,
                    lesson_length_min = excluded.lesson_length_min,
                    hint_preference = excluded.hint_preference,
                    energy_mode = excluded.energy_mode,
                    communication_style = excluded.communication_style,
                    updated_at = excluded.updated_at
                """,
                (profile_id, t_name, voice, tempo, length_min, hint_pref, e_mode, c_style, _utc_now_iso()),
            )
        return self.get_preferences(profile_id)

    def save_teacher_checkpoint(
        self,
        profile_id: str,
        *,
        session_id: str,
        goal_summary: str,
        completed_units: list[str],
        skipped_units: list[str],
        unresolved_skill_id: str | None,
        next_goal_unit_id: str | None,
        checkpoint: dict[str, object] | None,
        is_active: bool = True,
        ended: bool = False,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        local_date = self._local_date_fn()
        ended_at = now if ended else None
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            # Mark any older active sessions for this profile inactive when starting/saving a new session
            conn.execute(
                "UPDATE teacher_sessions SET is_active = 0 WHERE profile_id = ? AND session_id != ? AND is_active = 1",
                (profile_id, session_id),
            )
            conn.execute(
                """
                INSERT INTO teacher_sessions (
                    session_id, profile_id, started_at, ended_at, local_date,
                    goal_summary, completed_units_json, skipped_units_json,
                    unresolved_skill_id, next_goal_unit_id, checkpoint_json, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    ended_at = COALESCE(excluded.ended_at, teacher_sessions.ended_at),
                    goal_summary = excluded.goal_summary,
                    completed_units_json = excluded.completed_units_json,
                    skipped_units_json = excluded.skipped_units_json,
                    unresolved_skill_id = excluded.unresolved_skill_id,
                    next_goal_unit_id = excluded.next_goal_unit_id,
                    checkpoint_json = excluded.checkpoint_json,
                    is_active = excluded.is_active,
                    updated_at = excluded.updated_at
                """,
                (
                    session_id,
                    profile_id,
                    now,
                    ended_at,
                    local_date,
                    goal_summary,
                    json.dumps(completed_units, ensure_ascii=False),
                    json.dumps(skipped_units, ensure_ascii=False),
                    unresolved_skill_id,
                    next_goal_unit_id,
                    json.dumps(checkpoint, ensure_ascii=False) if checkpoint is not None else None,
                    1 if (is_active and not ended) else 0,
                    now,
                ),
            )
        return self.get_latest_teacher_session(profile_id) or {}

    def get_latest_teacher_session(self, profile_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            row = conn.execute(
                """
                SELECT * FROM teacher_sessions
                WHERE profile_id = ?
                ORDER BY updated_at DESC, rowid DESC
                LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "session_id": str(row["session_id"]),
            "profile_id": str(row["profile_id"]),
            "started_at": str(row["started_at"]),
            "ended_at": row["ended_at"],
            "local_date": str(row["local_date"]),
            "goal_summary": str(row["goal_summary"]),
            "completed_units": json.loads(row["completed_units_json"]),
            "skipped_units": json.loads(row["skipped_units_json"]),
            "unresolved_skill_id": row["unresolved_skill_id"],
            "next_goal_unit_id": row["next_goal_unit_id"],
            "checkpoint": json.loads(row["checkpoint_json"]) if row["checkpoint_json"] else None,
            "is_active": bool(row["is_active"]),
            "updated_at": str(row["updated_at"]),
        }

    def record_skill_evidence(
        self,
        profile_id: str,
        *,
        piece_id: str,
        piece_revision: int,
        segment_id: str,
        skill_type: str = "pitch",
        first_pass_percent: float | None = None,
        completion_percent: float | None = None,
        independence_percent: float | None = None,
        hint_level: str = "H3",
        mastery_status: str = "guided",
        succeeded: bool = False,
        review_due_date: str | None = None,
    ) -> dict[str, Any]:
        if mastery_status not in TEACHER_MASTERY_RANK:
            raise ValueError(f"invalid mastery_status {mastery_status!r}")
        now = _utc_now_iso()
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            prev = conn.execute(
                """
                SELECT * FROM skill_evidence
                WHERE profile_id = ? AND piece_id = ? AND piece_revision = ? AND segment_id = ?
                """,
                (profile_id, piece_id, int(piece_revision), segment_id),
            ).fetchone()
            attempts_count = int(prev["attempts_count"]) + 1 if prev is not None else 1
            prev_status = str(prev["mastery_status"]) if prev is not None else None
            # Keep higher mastery unless explicitly flagged 'needs_review'
            if mastery_status == "needs_review":
                next_status = "needs_review" if prev_status != "retained" else "retained"
            elif prev_status is not None and TEACHER_MASTERY_RANK[prev_status] > TEACHER_MASTERY_RANK[mastery_status]:
                next_status = prev_status
            else:
                next_status = mastery_status

            last_success = now if succeeded else (prev["last_success_at"] if prev is not None else None)
            due_date = review_due_date
            if due_date is None and next_status == "independent":
                today = datetime.fromisoformat(self._local_date_fn()).date()
                due_date = (today + timedelta(days=1)).isoformat()
            elif due_date is None and prev is not None:
                due_date = prev["review_due_date"]
            if next_status == "retained":
                due_date = None

            conn.execute(
                """
                INSERT INTO skill_evidence (
                    profile_id, piece_id, piece_revision, segment_id, skill_type,
                    attempts_count, last_first_pass_percent, last_completion_percent,
                    last_independence_percent, last_hint_level, mastery_status,
                    last_success_at, review_due_date, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, piece_id, piece_revision, segment_id) DO UPDATE SET
                    skill_type = excluded.skill_type,
                    attempts_count = excluded.attempts_count,
                    last_first_pass_percent = COALESCE(excluded.last_first_pass_percent, skill_evidence.last_first_pass_percent),
                    last_completion_percent = COALESCE(excluded.last_completion_percent, skill_evidence.last_completion_percent),
                    last_independence_percent = COALESCE(excluded.last_independence_percent, skill_evidence.last_independence_percent),
                    last_hint_level = excluded.last_hint_level,
                    mastery_status = excluded.mastery_status,
                    last_success_at = excluded.last_success_at,
                    review_due_date = excluded.review_due_date,
                    updated_at = excluded.updated_at
                """,
                (
                    profile_id,
                    piece_id,
                    int(piece_revision),
                    segment_id,
                    skill_type,
                    attempts_count,
                    first_pass_percent,
                    completion_percent,
                    independence_percent,
                    hint_level,
                    next_status,
                    last_success,
                    due_date,
                    now,
                ),
            )
            row = conn.execute(
                """
                SELECT * FROM skill_evidence
                WHERE profile_id = ? AND piece_id = ? AND piece_revision = ? AND segment_id = ?
                """,
                (profile_id, piece_id, int(piece_revision), segment_id),
            ).fetchone()
        return dict(row)

    def get_skill_evidence(self, profile_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            rows = conn.execute(
                "SELECT * FROM skill_evidence WHERE profile_id = ? ORDER BY updated_at DESC",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_transition_errors(
        self,
        profile_id: str,
        *,
        piece_id: str,
        piece_revision: int,
        segment_id: str,
        transition_errors: dict[str, int],
    ) -> None:
        if not transition_errors:
            return
        now = _utc_now_iso()
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            for trans_key, count in transition_errors.items():
                inc = int(count)
                if inc <= 0:
                    continue
                conn.execute(
                    """
                    INSERT INTO error_aggregates (
                        profile_id, piece_id, piece_revision, segment_id, transition_key, error_count, last_occurred_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(profile_id, piece_id, piece_revision, segment_id, transition_key) DO UPDATE SET
                        error_count = error_aggregates.error_count + excluded.error_count,
                        last_occurred_at = excluded.last_occurred_at
                    """,
                    (profile_id, piece_id, int(piece_revision), segment_id, str(trans_key), inc, now),
                )

    def get_error_aggregates(self, profile_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            rows = conn.execute(
                """
                SELECT * FROM error_aggregates
                WHERE profile_id = ?
                ORDER BY error_count DESC, last_occurred_at DESC
                LIMIT ?
                """,
                (profile_id, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_intervention_outcome(
        self,
        profile_id: str,
        *,
        outcome_id: str,
        session_id: str | None,
        piece_id: str,
        piece_revision: int,
        segment_id: str,
        strategy: str,
        before_first_pass_percent: float | None,
        after_first_pass_percent: float | None,
    ) -> dict[str, Any]:
        # Only compute comparable delta_pp when BOTH before and after baselines exist (§8)
        delta_pp: float | None = None
        if before_first_pass_percent is not None and after_first_pass_percent is not None:
            delta_pp = round(float(after_first_pass_percent) - float(before_first_pass_percent), 2)
        now = _utc_now_iso()
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            conn.execute(
                """
                INSERT INTO intervention_outcomes (
                    outcome_id, profile_id, session_id, piece_id, piece_revision,
                    segment_id, strategy, before_first_pass_percent, after_first_pass_percent,
                    delta_pp, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    outcome_id,
                    profile_id,
                    session_id,
                    piece_id,
                    int(piece_revision),
                    segment_id,
                    strategy,
                    before_first_pass_percent,
                    after_first_pass_percent,
                    delta_pp,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM intervention_outcomes WHERE outcome_id = ?", (outcome_id,)).fetchone()
        return dict(row)

    def get_teacher_memory(self, profile_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            self._require_profile_row(conn, profile_id)
            outcomes = conn.execute(
                "SELECT * FROM intervention_outcomes WHERE profile_id = ? ORDER BY created_at DESC LIMIT 20",
                (profile_id,),
            ).fetchall()
        return {
            "schema_version": self.get_schema_version(),
            "preferences": self.get_preferences(profile_id),
            "latest_session": self.get_latest_teacher_session(profile_id),
            "skill_evidence": self.get_skill_evidence(profile_id),
            "error_aggregates": self.get_error_aggregates(profile_id),
            "intervention_outcomes": [dict(r) for r in outcomes],
        }

    def export_profile(self, profile_id: str) -> dict[str, Any]:
        """Export one isolated profile to portable JSON without touching any other profile."""
        data = self.get_profile(profile_id)
        return {
            "export_schema_version": CURRENT_SCHEMA_VERSION,
            "exported_at": _utc_now_iso(),
            "profile": data,
            "teacher_memory": self.get_teacher_memory(profile_id),
        }

    def reset_profile(self, profile_id: str) -> dict[str, Any]:
        """Reset one learner profile completely while leaving all other profiles untouched."""
        with self._connect() as conn:
            row = self._require_profile_row(conn, profile_id)
            display_name = str(row["display_name"])
            conn.execute("DELETE FROM profile_attempts WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM profile_retention_results WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM teacher_sessions WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM skill_evidence WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM error_aggregates WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM intervention_outcomes WHERE profile_id = ?", (profile_id,))
            conn.execute(
                """
                UPDATE learner_preferences
                SET teacher_name = 'Emma',
                    preferred_voice = '',
                    preferred_tempo_scale = 1.0,
                    lesson_length_min = 12,
                    hint_preference = 'H3',
                    energy_mode = 'calm',
                    communication_style = 'balanced',
                    updated_at = ?
                WHERE profile_id = ?
                """,
                (_utc_now_iso(), profile_id),
            )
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
