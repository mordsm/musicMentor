"""Local melody index built from ingested MusicMentor melodies."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.common.json_store import read_json, write_json
from app.melody.models import Melody
from app.sources.metadata import SourceMetadata, normalize_source_metadata
from app.sources.quality import SourceQualityIssue, validate_melody_source


@dataclass(frozen=True)
class MelodyIndexEntry:
    melody_id: str
    title: str
    composer: str | None
    source: str
    note_count: int
    pitch_fingerprint: str
    ngram_count: int
    source_metadata: SourceMetadata
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "melody_id": self.melody_id,
            "title": self.title,
            "composer": self.composer,
            "source": self.source,
            "note_count": self.note_count,
            "pitch_fingerprint": self.pitch_fingerprint,
            "ngram_count": self.ngram_count,
            "source_metadata": self.source_metadata.to_dict(),
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class LocalMelodyIndex:
    entries: tuple[MelodyIndexEntry, ...]
    quality_issues: tuple[SourceQualityIssue, ...]
    ngram_index: dict[str, tuple[str, ...]]

    @property
    def melody_count(self) -> int:
        return len(self.entries)

    def melody_ids_for_ngram(self, ngram: tuple[int, ...]) -> tuple[str, ...]:
        return self.ngram_index.get(ngram_key(ngram), ())

    def to_dict(self) -> dict[str, Any]:
        return {
            "melody_count": self.melody_count,
            "entries": [entry.to_dict() for entry in self.entries],
            "quality_issues": [
                {
                    "severity": issue.severity.value,
                    "code": issue.code,
                    "melody_id": issue.melody_id,
                    "message": issue.message,
                }
                for issue in self.quality_issues
            ],
            "ngram_index": {key: list(value) for key, value in sorted(self.ngram_index.items())},
        }


def build_local_melody_index(melodies: list[Melody] | tuple[Melody, ...]) -> LocalMelodyIndex:
    entries = tuple(melody_index_entry_from_melody(melody) for melody in melodies)
    return LocalMelodyIndex(
        entries=entries,
        quality_issues=validate_melody_source(list(melodies)),
        ngram_index=build_ngram_index(melodies),
    )


def melody_index_entry_from_melody(melody: Melody) -> MelodyIndexEntry:
    source_metadata = _source_metadata_for_melody(melody)
    return MelodyIndexEntry(
        melody_id=melody.melody_id,
        title=melody.title,
        composer=melody.composer,
        source=melody.source,
        note_count=len(melody.notes),
        pitch_fingerprint=pitch_fingerprint(melody),
        ngram_count=len(melody.ngrams),
        source_metadata=source_metadata,
        metadata=dict(melody.metadata),
    )


def _source_metadata_for_melody(melody: Melody) -> SourceMetadata:
    existing = melody.metadata.get("source_metadata")
    if isinstance(existing, dict):
        return SourceMetadata(
            source_type=str(existing.get("source_type") or melody.source),
            source_name=str(existing.get("source_name") or melody.source),
            source_path=_optional_text(existing.get("source_path")),
            source_url=_optional_text(existing.get("source_url")),
            collection=_optional_text(existing.get("collection")),
            license=_optional_text(existing.get("license")),
            attribution=_optional_text(existing.get("attribution")),
            composer=_optional_text(existing.get("composer")),
            work_title=_optional_text(existing.get("work_title")),
            rights_status=str(existing.get("rights_status") or "unknown"),
        )
    return normalize_source_metadata(melody)


def build_ngram_index(melodies: list[Melody] | tuple[Melody, ...]) -> dict[str, tuple[str, ...]]:
    index: dict[str, set[str]] = {}
    for melody in melodies:
        for ngram in melody.ngrams:
            index.setdefault(ngram_key(ngram), set()).add(melody.melody_id)
    return {key: tuple(sorted(value)) for key, value in index.items()}


def pitch_fingerprint(melody: Melody) -> str:
    return "-".join(str(pitch) for pitch in melody.pitches)


def ngram_key(ngram: tuple[int, ...]) -> str:
    return ",".join(str(interval) for interval in ngram)


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def save_local_melody_index(path: str | Path, index: LocalMelodyIndex) -> None:
    write_json(path, index.to_dict())


def load_local_melody_index_record(path: str | Path) -> dict[str, Any]:
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise ValueError("melody index record must be a JSON object")
    return payload
