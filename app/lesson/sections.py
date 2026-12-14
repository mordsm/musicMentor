"""Select a contiguous practice section without changing the source exercise."""
from dataclasses import replace
from app.melody.models import Melody


def select_section(reference: Melody, first: int, last: int) -> Melody:
    if not 1 <= first <= last <= len(reference.notes):
        raise ValueError("section indices must be within the exercise")
    selected = reference.notes[first - 1:last]
    origin = selected[0].start_time
    notes = tuple(replace(note, start_time=note.start_time - origin) for note in selected)
    return Melody.from_notes(
        melody_id=f"{reference.melody_id}#notes-{first}-{last}",
        title=f"{reference.title} ({first}-{last})", notes=notes,
        composer=reference.composer, source=reference.source,
        metadata={**reference.metadata, "parent_melody_id": reference.melody_id,
                  "first_note": first, "last_note": last},
    )
