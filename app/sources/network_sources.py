"""Catalog of reviewed network melody source candidates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NetworkSourceCandidate:
    source_id: str
    name: str
    homepage_url: str
    access_pattern: str
    supported_formats: tuple[str, ...]
    license_summary: str
    rights_status: str
    ingestion_status: str
    notes: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "name": self.name,
            "homepage_url": self.homepage_url,
            "access_pattern": self.access_pattern,
            "supported_formats": list(self.supported_formats),
            "license_summary": self.license_summary,
            "rights_status": self.rights_status,
            "ingestion_status": self.ingestion_status,
            "notes": list(self.notes),
        }


MUTOPIA_NETWORK_SOURCE = NetworkSourceCandidate(
    source_id="mutopia",
    name="Mutopia Project",
    homepage_url="https://www.mutopiaproject.org/",
    access_pattern="browse pages and /ftp/ directories with per-piece generated MIDI and LilyPond source files",
    supported_formats=("mid", "ly"),
    license_summary="Mutopia states that all music is available under Creative Commons licenses that designate free cultural works.",
    rights_status="open",
    ingestion_status="selected_for_first_network_ingestion",
    notes=(
        "Prefer MIDI files first because MusicMentor already has a MIDI adapter.",
        "Keep attribution, license, source URL, and collection metadata on every imported melody.",
        "Do not ingest from MuseScore.com or downloader projects as the first source because rights and access terms are less clean for automated ingestion.",
    ),
)


NETWORK_SOURCE_CANDIDATES: tuple[NetworkSourceCandidate, ...] = (MUTOPIA_NETWORK_SOURCE,)


def network_source_catalog_to_dict() -> dict[str, object]:
    return {"sources": [candidate.to_dict() for candidate in NETWORK_SOURCE_CANDIDATES]}
