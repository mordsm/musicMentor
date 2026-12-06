"""MusicXML adapter using `music21` when available."""

from __future__ import annotations

from typing import List

from app.melody.models import Melody, NoteEvent


class MusicXMLSourceAdapter:
    source_name = "musicxml"

    def load_from_file(self, path: str) -> List[Melody]:
        try:
            import music21 as m21
        except Exception as exc:  # pragma: no cover - optional dependency
            raise ImportError("music21 is required for MusicXML import") from exc

        score = m21.converter.parse(path)
        notes: list[NoteEvent] = []
        start = 0.0
        for n in score.recurse().notes:  # type: ignore[attr-defined]
            if isinstance(n, m21.note.Note):
                midi = int(n.pitch.midi)
                dur = float(n.duration.quarterLength or 1.0)
                notes.append(NoteEvent(pitch=midi, start_time=start, duration=dur))
                start += dur

        melody = Melody.from_notes(melody_id=f"musicxml:{path}", title="musicxml_import", notes=tuple(notes), source=self.source_name)
        return [melody]
