"""MIDI source adapter using `mido` when available.

This adapter provides lightweight conversion from a MIDI file to the canonical
`Melody` model. It deliberately keeps parsing simple (monophonic extraction
by taking note_on events in sequence) so it can run without heavy post-processing.
"""

from __future__ import annotations

from typing import List

from app.melody.models import Melody, NoteEvent


class MidiSourceAdapter:
    source_name = "midi"

    def load_from_file(self, path: str) -> List[Melody]:
        try:
            import mido
        except Exception as exc:  # pragma: no cover - depends on optional dependency
            raise ImportError("mido is required for MIDI import") from exc

        midi = mido.MidiFile(path)
        notes: list[NoteEvent] = []
        time = 0.0
        for msg in midi:
            time += float(msg.time)
            # Simplified monophonic extraction: treat note_on with velocity>0 as event
            if getattr(msg, "type", None) == "note_on" and getattr(msg, "velocity", 0) > 0:
                notes.append(NoteEvent(pitch=int(msg.note), start_time=time, duration=1.0))

        melody = Melody.from_notes(melody_id=f"midi:{path}", title="midi_import", notes=tuple(notes), source=self.source_name)
        return [melody]
