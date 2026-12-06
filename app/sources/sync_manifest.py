"""Corpus sync manifest records for network melody sources."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.common.json_store import read_json
from app.common.json_store import write_json
from app.sources.index import LocalMelodyIndex, MelodyIndexEntry
from app.sources.mutopia import MutopiaAllowlistEntry


@dataclass(frozen=True)
class CorpusSyncManifestEntry:
    entry_id: str
    title: str
    composer: str | None
    source_url: str
    cache_path: str | None
    checksum_sha256: str | None
    status: str
    indexed_melody_ids: tuple[str, ...]
    note_count: int
    ngram_count: int
    rights_status: str
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "title": self.title,
            "composer": self.composer,
            "source_url": self.source_url,
            "cache_path": self.cache_path,
            "checksum_sha256": self.checksum_sha256,
            "status": self.status,
            "indexed_melody_ids": list(self.indexed_melody_ids),
            "note_count": self.note_count,
            "ngram_count": self.ngram_count,
            "rights_status": self.rights_status,
            "message": self.message,
        }


@dataclass(frozen=True)
class CorpusSyncManifest:
    source_id: str
    generated_at: str
    entries: tuple[CorpusSyncManifestEntry, ...]

    @property
    def entry_count(self) -> int:
        return len(self.entries)

    @property
    def indexed_count(self) -> int:
        return sum(1 for entry in self.entries if entry.status == "indexed")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "generated_at": self.generated_at,
            "entry_count": self.entry_count,
            "indexed_count": self.indexed_count,
            "entries": [entry.to_dict() for entry in self.entries],
        }


@dataclass(frozen=True)
class CorpusSyncManifestIssue:
    code: str
    entry_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "entry_id": self.entry_id,
            "message": self.message,
        }


@dataclass(frozen=True)
class CorpusSyncManifestChange:
    code: str
    entry_id: str
    before: str | None
    after: str | None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "code": self.code,
            "entry_id": self.entry_id,
            "before": self.before,
            "after": self.after,
        }


@dataclass(frozen=True)
class CorpusSyncManifestCheck:
    issues: tuple[CorpusSyncManifestIssue, ...]

    @property
    def ok(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "issue_count": len(self.issues),
            "issues": [issue.to_dict() for issue in self.issues],
        }

    def as_lines(self) -> tuple[str, ...]:
        if self.ok:
            return ("manifest_ok=true",)
        return tuple(f"{issue.code}: entry_id={issue.entry_id} {issue.message}" for issue in self.issues)


@dataclass(frozen=True)
class CorpusSyncManifestDiff:
    changes: tuple[CorpusSyncManifestChange, ...]

    @property
    def changed(self) -> bool:
        return bool(self.changes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "changed": self.changed,
            "change_count": len(self.changes),
            "changes": [change.to_dict() for change in self.changes],
        }

    def as_lines(self) -> tuple[str, ...]:
        if not self.changed:
            return ("manifest_changed=false",)
        return tuple(
            f"{change.code}: entry_id={change.entry_id} before={change.before} after={change.after}"
            for change in self.changes
        )


def build_mutopia_sync_manifest(
    allowlist: tuple[MutopiaAllowlistEntry, ...],
    index: LocalMelodyIndex,
    *,
    generated_at: datetime | None = None,
) -> CorpusSyncManifest:
    indexed_by_url = _index_entries_by_source_url(index.entries)
    entries = tuple(_manifest_entry_from_allowlist_entry(entry, indexed_by_url.get(entry.midi_url, ())) for entry in allowlist)
    timestamp = generated_at or datetime.now(UTC)
    return CorpusSyncManifest(
        source_id="mutopia",
        generated_at=timestamp.isoformat(),
        entries=entries,
    )


def save_corpus_sync_manifest(path: str | Path, manifest: CorpusSyncManifest) -> None:
    write_json(path, manifest.to_dict())


def load_corpus_sync_manifest_record(path: str | Path) -> dict[str, Any]:
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise ValueError("corpus sync manifest must be a JSON object")
    return payload


def check_corpus_sync_manifest_record(
    manifest: dict[str, Any],
    *,
    verify_cache: bool = False,
) -> CorpusSyncManifestCheck:
    issues: list[CorpusSyncManifestIssue] = []
    for entry in _manifest_entries(manifest):
        entry_id = _entry_text(entry, "entry_id")
        status = _entry_text(entry, "status")
        cache_path = _optional_entry_text(entry, "cache_path")
        checksum = _optional_entry_text(entry, "checksum_sha256")
        if status != "indexed":
            issues.append(
                CorpusSyncManifestIssue(
                    code="entry_not_indexed",
                    entry_id=entry_id,
                    message=f"status={status}",
                )
            )
        if not cache_path:
            issues.append(
                CorpusSyncManifestIssue(
                    code="missing_cache_path",
                    entry_id=entry_id,
                    message="cache_path is empty",
                )
            )
        elif verify_cache and not Path(cache_path).exists():
            issues.append(
                CorpusSyncManifestIssue(
                    code="missing_cache_file",
                    entry_id=entry_id,
                    message=f"cache_path={cache_path}",
                )
            )
        if not checksum:
            issues.append(
                CorpusSyncManifestIssue(
                    code="missing_checksum",
                    entry_id=entry_id,
                    message="checksum_sha256 is empty",
                )
            )
    return CorpusSyncManifestCheck(issues=tuple(issues))


def diff_corpus_sync_manifest_records(before: dict[str, Any], after: dict[str, Any]) -> CorpusSyncManifestDiff:
    before_entries = _entries_by_id(before)
    after_entries = _entries_by_id(after)
    changes: list[CorpusSyncManifestChange] = []
    for entry_id in sorted(after_entries.keys() - before_entries.keys()):
        changes.append(CorpusSyncManifestChange("entry_added", entry_id, None, _entry_text(after_entries[entry_id], "status")))
    for entry_id in sorted(before_entries.keys() - after_entries.keys()):
        changes.append(CorpusSyncManifestChange("entry_removed", entry_id, _entry_text(before_entries[entry_id], "status"), None))
    for entry_id in sorted(before_entries.keys() & after_entries.keys()):
        changes.extend(_field_changes(entry_id, before_entries[entry_id], after_entries[entry_id]))
    return CorpusSyncManifestDiff(changes=tuple(changes))


def _index_entries_by_source_url(entries: tuple[MelodyIndexEntry, ...]) -> dict[str, tuple[MelodyIndexEntry, ...]]:
    grouped: dict[str, list[MelodyIndexEntry]] = {}
    for entry in entries:
        source_url = entry.source_metadata.source_url
        if source_url:
            grouped.setdefault(source_url, []).append(entry)
    return {url: tuple(values) for url, values in grouped.items()}


def _manifest_entry_from_allowlist_entry(
    allowlist_entry: MutopiaAllowlistEntry,
    index_entries: tuple[MelodyIndexEntry, ...],
) -> CorpusSyncManifestEntry:
    cache_path = _first_cache_path(index_entries)
    checksum = _sha256_file(cache_path) if cache_path else None
    cache_exists = bool(cache_path and Path(cache_path).exists())
    indexed_ids = tuple(entry.melody_id for entry in index_entries)
    status = _sync_status(index_entries, cache_exists)
    return CorpusSyncManifestEntry(
        entry_id=allowlist_entry.entry_id,
        title=allowlist_entry.title,
        composer=allowlist_entry.composer,
        source_url=allowlist_entry.midi_url,
        cache_path=cache_path,
        checksum_sha256=checksum,
        status=status,
        indexed_melody_ids=indexed_ids,
        note_count=sum(entry.note_count for entry in index_entries),
        ngram_count=sum(entry.ngram_count for entry in index_entries),
        rights_status=_rights_status(index_entries),
        message=_status_message(status),
    )


def _first_cache_path(index_entries: tuple[MelodyIndexEntry, ...]) -> str | None:
    for entry in index_entries:
        source_path = entry.source_metadata.source_path or entry.metadata.get("source_path")
        if source_path:
            return str(source_path)
    return None


def _sha256_file(path: str) -> str | None:
    file_path = Path(path)
    if not file_path.exists():
        return None
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sync_status(index_entries: tuple[MelodyIndexEntry, ...], cache_exists: bool) -> str:
    if not index_entries:
        return "not_indexed"
    if not cache_exists:
        return "indexed_missing_cache"
    return "indexed"


def _rights_status(index_entries: tuple[MelodyIndexEntry, ...]) -> str:
    statuses = {entry.source_metadata.rights_status for entry in index_entries if entry.source_metadata.rights_status}
    if not statuses:
        return "unknown"
    if statuses == {"open"}:
        return "open"
    return "review_required"


def _status_message(status: str) -> str | None:
    if status == "not_indexed":
        return "Allowlist entry did not produce an indexed melody."
    if status == "indexed_missing_cache":
        return "Indexed melody exists, but the cached source file was not found."
    return None


def _manifest_entries(manifest: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise ValueError("corpus sync manifest missing entries list")
    normalized = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("corpus sync manifest entry must be a JSON object")
        normalized.append(entry)
    return tuple(normalized)


def _entries_by_id(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for entry in _manifest_entries(manifest):
        entry_id = _entry_text(entry, "entry_id")
        if entry_id in entries:
            raise ValueError(f"duplicate manifest entry_id: {entry_id}")
        entries[entry_id] = entry
    return entries


def _field_changes(entry_id: str, before: dict[str, Any], after: dict[str, Any]) -> tuple[CorpusSyncManifestChange, ...]:
    tracked_fields = (
        ("source_url_changed", "source_url"),
        ("cache_path_changed", "cache_path"),
        ("checksum_changed", "checksum_sha256"),
        ("status_changed", "status"),
        ("rights_status_changed", "rights_status"),
    )
    changes = []
    for code, field in tracked_fields:
        before_value = _optional_entry_text(before, field)
        after_value = _optional_entry_text(after, field)
        if before_value != after_value:
            changes.append(CorpusSyncManifestChange(code, entry_id, before_value, after_value))
    return tuple(changes)


def _entry_text(entry: dict[str, Any], key: str) -> str:
    value = _optional_entry_text(entry, key)
    if value is None:
        raise ValueError(f"corpus sync manifest entry missing {key}")
    return value


def _optional_entry_text(entry: dict[str, Any], key: str) -> str | None:
    value = entry.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None
