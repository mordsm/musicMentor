"""Interfaces for converting source material into canonical melodies."""

from __future__ import annotations

from typing import Protocol

from app.melody.models import Melody


class MelodySourceAdapter(Protocol):
    """Adapter for MIDI, MusicXML, ABC, APIs, or test fixtures."""

    source_name: str

    def load(self) -> list[Melody]:
        """Return canonical melodies from the source."""

