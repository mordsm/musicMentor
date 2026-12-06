"""Normalized metadata for local and future network melody sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.melody.models import Melody

OPEN_LICENSE_HINTS = (
    "public domain",
    "cc0",
    "cc-by",
    "cc by",
    "cc-by-sa",
    "cc by-sa",
)


@dataclass(frozen=True)
class SourceMetadata:
    source_type: str
    source_name: str
    source_path: str | None = None
    source_url: str | None = None
    collection: str | None = None
    license: str | None = None
    attribution: str | None = None
    composer: str | None = None
    work_title: str | None = None
    rights_status: str = "unknown"

    def to_dict(self) -> dict[str, object]:
        return {
            "source_type": self.source_type,
            "source_name": self.source_name,
            "source_path": self.source_path,
            "source_url": self.source_url,
            "collection": self.collection,
            "license": self.license,
            "attribution": self.attribution,
            "composer": self.composer,
            "work_title": self.work_title,
            "rights_status": self.rights_status,
        }


def normalize_source_metadata(
    melody: Melody,
    *,
    source_type: str | None = None,
    source_name: str | None = None,
    source_path: str | Path | None = None,
    source_url: str | None = None,
    collection: str | None = None,
    license: str | None = None,
    attribution: str | None = None,
) -> SourceMetadata:
    metadata = melody.metadata
    resolved_license = _first_text(license, metadata.get("license"), metadata.get("rights_license"))
    resolved_source_path = _first_text(source_path, metadata.get("source_path"), metadata.get("path"), metadata.get("audio_path"))
    resolved_source_url = _first_text(source_url, metadata.get("source_url"), metadata.get("url"))
    resolved_collection = _first_text(collection, metadata.get("collection"))
    resolved_attribution = _first_text(attribution, metadata.get("attribution"))
    return SourceMetadata(
        source_type=_first_text(source_type, metadata.get("source_type"), melody.source) or "unknown",
        source_name=_first_text(source_name, metadata.get("source_name"), melody.source) or "unknown",
        source_path=str(resolved_source_path) if resolved_source_path else None,
        source_url=resolved_source_url,
        collection=resolved_collection,
        license=resolved_license,
        attribution=resolved_attribution,
        composer=_first_text(melody.composer, metadata.get("composer")),
        work_title=_first_text(metadata.get("work_title"), melody.title),
        rights_status=rights_status_from_license(resolved_license),
    )


def attach_source_metadata(melody: Melody, source_metadata: SourceMetadata) -> Melody:
    merged = dict(melody.metadata)
    merged["source_metadata"] = source_metadata.to_dict()
    return Melody.from_notes(
        melody_id=melody.melody_id,
        title=melody.title,
        notes=melody.notes,
        composer=melody.composer,
        source=melody.source,
        metadata=merged,
    )


def rights_status_from_license(license_name: str | None) -> str:
    if not license_name:
        return "unknown"
    normalized = license_name.strip().lower()
    if any(hint in normalized for hint in OPEN_LICENSE_HINTS):
        return "open"
    return "review_required"


def _first_text(*values: object) -> str | None:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None
