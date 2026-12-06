"""Remote melody adapter with simple caching and delegation to local adapters."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import List
from urllib.parse import urlparse

from app.melody.models import Melody


class RemoteMelodyAdapter:
    """Fetch remote MIDI/MusicXML resources and convert to `Melody`.

    Uses a local cache directory under `data/cache` and delegates parsing to
    the existing `MidiSourceAdapter` and `MusicXMLSourceAdapter`.
    """

    cache_dir = Path("data") / "cache"

    def __init__(self, session=None, user_agent: str | None = None, verify_tls: bool = True) -> None:
        # session is optional requests-like session; if None we'll import requests lazily
        self._session = session
        self._user_agent = user_agent or "MusicMentor/1.0 (+https://example.local)"
        self._verify_tls = verify_tls

    def _ensure_cache(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path_for(self, url: str, ext: str | None = None) -> Path:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        suffix = ext or Path(urlparse(url).path).suffix or ""
        return self.cache_dir / f"{digest}{suffix}"

    def fetch_url_to_cache(self, url: str) -> Path:
        """Fetch a URL and store it in the local cache, returning the file path."""
        self._ensure_cache()
        cache_path = self._cache_path_for(url)
        if cache_path.exists():
            return cache_path

        try:
            import requests
        except Exception as exc:  # pragma: no cover - network optional
            raise ImportError("requests is required to fetch remote resources") from exc

        headers = {"User-Agent": self._user_agent}
        session = self._session or requests
        resp = session.get(url, headers=headers, stream=True, verify=self._verify_tls)
        resp.raise_for_status()

        # Try to determine extension from URL path
        path = urlparse(url).path
        ext = Path(path).suffix
        if not ext:
            # fallback to content-type header
            ct = resp.headers.get("content-type", "")
            if "xml" in ct:
                ext = ".xml"
            elif "midi" in ct or "mid" in ct:
                ext = ".mid"

        if ext:
            cache_path = self._cache_path_for(url, ext=ext)

        with open(cache_path, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    fh.write(chunk)

        return cache_path

    def load_from_url(self, url: str) -> List[Melody]:
        """Fetch `url` (or use cached) and parse into `Melody` instances.

        Supported file types are determined by extension: `.mid` -> MIDI, `.xml`/.musicxml -> MusicXML.
        """
        path = self.fetch_url_to_cache(url)
        suffix = path.suffix.lower()
        if suffix in {".mid", ".midi"}:
            from app.sources.midi_adapter import MidiSourceAdapter

            return self._attach_remote_metadata(MidiSourceAdapter().load_from_file(str(path)), url, path)
        if suffix in {".xml", ".musicxml"}:
            from app.sources.musicxml_adapter import MusicXMLSourceAdapter

            return self._attach_remote_metadata(MusicXMLSourceAdapter().load_from_file(str(path)), url, path)

        raise ValueError(f"unsupported remote resource type: {suffix}")

    def _attach_remote_metadata(self, melodies: List[Melody], url: str, path: Path) -> List[Melody]:
        updated = []
        for melody in melodies:
            metadata = dict(melody.metadata)
            metadata.setdefault("source_url", url)
            metadata.setdefault("source_path", str(path))
            updated.append(
                Melody.from_notes(
                    melody_id=melody.melody_id,
                    title=melody.title,
                    notes=melody.notes,
                    composer=melody.composer,
                    source=melody.source,
                    metadata=metadata,
                )
            )
        return updated
