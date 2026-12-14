import pytest
from app.lesson.sections import select_section
from app.melody.models import Melody, NoteEvent


def test_section_preserves_gaps_and_parent_identity():
    ref = Melody.from_notes("piece", "Piece", (NoteEvent(60, 1, .5), NoteEvent(62, 3, 1), NoteEvent(64, 5, .5)))
    section = select_section(ref, 2, 3)
    assert section.pitches == (62, 64)
    assert [n.start_time for n in section.notes] == [0, 2]
    assert section.melody_id == "piece#notes-2-3"
    assert section.metadata["parent_melody_id"] == "piece"
    assert ref.notes[1].start_time == 3


@pytest.mark.parametrize("first,last", [(0, 2), (2, 1), (1, 4)])
def test_invalid_ranges_are_rejected(first, last):
    ref = Melody.from_pitches("id", "title", [60, 62, 64])
    with pytest.raises(ValueError):
        select_section(ref, first, last)
