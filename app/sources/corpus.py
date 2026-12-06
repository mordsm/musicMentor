"""Reusable local corpus loaders for benchmark and tooling."""

from __future__ import annotations

import json
from pathlib import Path

from app.melody.models import Melody
from app.sources.directory import load_melody_directory
from app.sources.index import load_local_melody_index_record
from app.sources.fixtures import FixtureMelodySource
from app.sources.mutopia import ingest_mutopia_allowlist
from app.sources.remote_adapter import RemoteMelodyAdapter


def load_fixture_corpus() -> list[Melody]:
    return FixtureMelodySource().load()


def load_mutopia_corpus(*, verify_tls: bool = True) -> list[Melody]:
    cached_corpus = _load_cached_mutopia_corpus()
    if cached_corpus:
        return cached_corpus
    return list(ingest_mutopia_allowlist(adapter=RemoteMelodyAdapter(verify_tls=verify_tls)))


def load_combined_fixture_mutopia_corpus(*, verify_tls: bool = True) -> list[Melody]:
    return [*load_fixture_corpus(), *load_mutopia_corpus(verify_tls=verify_tls)]


def load_guitar_famous_corpus() -> list[Melody]:
    directory = Path("data") / "raw" / "guitar_famous"
    if not directory.exists():
        return []
    result = load_melody_directory(directory, recursive=False)
    return [_apply_guitar_metadata(melody) for melody in result.melodies]


def _load_cached_mutopia_corpus() -> list[Melody]:
    candidate_paths = (
        Path("data") / "normalized" / "mutopia_reviewed100_seed39_index.json",
        Path("data") / "normalized" / "mutopia_reviewed100_seed35_index.json",
        Path("data") / "normalized" / "mutopia_reviewed25_index.json",
        Path("data") / "normalized" / "mutopia_pilot_index.json",
        Path("data") / "normalized" / "mutopia_index.json",
    )
    for path in candidate_paths:
        if not path.exists():
            continue
        try:
            record = load_local_melody_index_record(path)
            melodies = [_melody_from_index_entry(entry) for entry in record.get("entries", []) if isinstance(entry, dict)]
        except Exception:
            continue
        if melodies:
            return melodies
    return []


def _melody_from_index_entry(entry: dict[str, object]) -> Melody:
    melody_id = str(entry.get("melody_id") or "").strip()
    title = str(entry.get("title") or melody_id).strip() or melody_id
    composer = entry.get("composer")
    source = str(entry.get("source") or "mutopia").strip() or "mutopia"
    pitch_fingerprint = str(entry.get("pitch_fingerprint") or "")
    pitches = tuple(int(part) for part in pitch_fingerprint.split("-") if part)
    metadata = dict(entry.get("metadata") or {})
    source_metadata = entry.get("source_metadata")
    if isinstance(source_metadata, dict):
        metadata.setdefault("source_metadata", source_metadata)
    return Melody.from_pitches(
        melody_id=melody_id,
        title=title,
        pitches=pitches,
        composer=str(composer) if composer is not None else None,
        source=source,
        metadata=metadata,
    )


def _apply_guitar_metadata(melody: Melody) -> Melody:
    basename = Path(melody.melody_id).name
    mapping = {
        "carcassi-op60-03.mid": ("Etude 3", "M. Carcassi"),
        "sorf_op35_no3.mid": ("Op. 35, Study No. 3", "F. Sor"),
        "GiulianiOp100No10.mid": ("24 Studies for the Guitar, No. 10", "M. Giuliani"),
        "fur-elise-guitar.mid": ("Fur Elise", "L. van Beethoven"),
        "spanish-romance.mid": ("Spanish Romance", "Anonymous"),
    }
    mapping.update(_load_guitar_metadata_file())
    title, composer = mapping.get(basename, (melody.title, melody.composer or None))
    metadata = dict(melody.metadata)
    source_metadata = dict(metadata.get("source_metadata") or {})
    source_metadata.update(
        {
            "source_name": "guitar_famous",
            "work_title": title,
            "composer": composer,
            "rights_status": "open",
        }
    )
    metadata["source_metadata"] = source_metadata
    return Melody.from_notes(
        melody_id=f"guitar_famous:{basename}",
        title=title,
        notes=melody.notes,
        composer=composer,
        source="guitar_famous",
        metadata=metadata,
    )


def _load_guitar_metadata_file() -> dict[str, tuple[str, str | None]]:
    path = Path("data") / "raw" / "guitar_famous" / "metadata.json"
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        return {}
    mapping: dict[str, tuple[str, str | None]] = {}
    for filename, item in payload.items():
        if not isinstance(filename, str) or not isinstance(item, dict):
            continue
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        composer = item.get("composer")
        mapping[filename] = (title.strip(), composer.strip() if isinstance(composer, str) and composer.strip() else None)
    return mapping
