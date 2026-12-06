"""Directory ingestion for local MusicXML and MIDI melody corpora."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.melody.models import Melody
from app.sources.midi_adapter import MidiSourceAdapter
from app.sources.metadata import attach_source_metadata, normalize_source_metadata
from app.sources.musicxml_adapter import MusicXMLSourceAdapter

MIDI_EXTENSIONS = {".mid", ".midi"}
MUSICXML_EXTENSIONS = {".musicxml", ".xml", ".mxl"}
SUPPORTED_SCORE_EXTENSIONS = MIDI_EXTENSIONS | MUSICXML_EXTENSIONS


class FileMelodyAdapter(Protocol):
    def load_from_file(self, path: str) -> list[Melody]:
        pass


@dataclass(frozen=True)
class DirectoryIngestionError:
    path: str
    source_type: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "source_type": self.source_type,
            "message": self.message,
        }


@dataclass(frozen=True)
class DirectoryIngestionResult:
    root: str
    scanned_file_count: int
    loaded_file_count: int
    melody_count: int
    melodies: tuple[Melody, ...]
    errors: tuple[DirectoryIngestionError, ...]


def discover_score_files(root: str | Path, *, recursive: bool = True) -> tuple[Path, ...]:
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f"source directory not found: {root}")
    if not root_path.is_dir():
        raise ValueError(f"source path must be a directory: {root}")

    iterator = root_path.rglob("*") if recursive else root_path.glob("*")
    return tuple(
        sorted(
            (
                path
                for path in iterator
                if path.is_file() and path.suffix.lower() in SUPPORTED_SCORE_EXTENSIONS
            ),
            key=lambda path: str(path).lower(),
        )
    )


def load_melody_directory(
    root: str | Path,
    *,
    recursive: bool = True,
    midi_adapter: FileMelodyAdapter | None = None,
    musicxml_adapter: FileMelodyAdapter | None = None,
) -> DirectoryIngestionResult:
    files = discover_score_files(root, recursive=recursive)
    midi_adapter = midi_adapter or MidiSourceAdapter()
    musicxml_adapter = musicxml_adapter or MusicXMLSourceAdapter()
    melodies: list[Melody] = []
    errors: list[DirectoryIngestionError] = []
    loaded_file_count = 0

    for file_path in files:
        source_type = source_type_for_path(file_path)
        adapter = midi_adapter if source_type == "midi" else musicxml_adapter
        try:
            loaded = adapter.load_from_file(str(file_path))
        except Exception as exc:
            errors.append(
                DirectoryIngestionError(
                    path=str(file_path),
                    source_type=source_type,
                    message=str(exc),
                )
            )
            continue

        melodies.extend(
            attach_source_metadata(
                melody,
                normalize_source_metadata(
                    melody,
                    source_type=source_type,
                    source_name=source_type,
                    source_path=file_path,
                    collection=Path(root).name,
                ),
            )
            for melody in loaded
        )
        loaded_file_count += 1

    return DirectoryIngestionResult(
        root=str(Path(root)),
        scanned_file_count=len(files),
        loaded_file_count=loaded_file_count,
        melody_count=len(melodies),
        melodies=tuple(melodies),
        errors=tuple(errors),
    )


def source_type_for_path(path: str | Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in MIDI_EXTENSIONS:
        return "midi"
    if suffix in MUSICXML_EXTENSIONS:
        return "musicxml"
    raise ValueError(f"unsupported score file extension: {suffix}")


def directory_ingestion_result_to_dict(result: DirectoryIngestionResult) -> dict[str, object]:
    return {
        "root": result.root,
        "scanned_file_count": result.scanned_file_count,
        "loaded_file_count": result.loaded_file_count,
        "melody_count": result.melody_count,
        "melodies": [
            {
                "melody_id": melody.melody_id,
                "title": melody.title,
                "source": melody.source,
                "note_count": len(melody.notes),
                "metadata": melody.metadata,
                "source_metadata": melody.metadata.get("source_metadata", {}),
            }
            for melody in result.melodies
        ],
        "errors": [error.to_dict() for error in result.errors],
    }
