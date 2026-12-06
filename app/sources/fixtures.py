"""Small deterministic melody fixture set for the first benchmark."""

from __future__ import annotations

from app.melody.models import Melody


FIXTURE_MELODIES: tuple[tuple[str, str, tuple[int, ...]], ...] = (
    ("fixture_001", "Ascending Step Study", (60, 62, 64, 65, 67, 69, 71, 72)),
    ("fixture_002", "Descending Step Study", (72, 71, 69, 67, 65, 64, 62, 60)),
    ("fixture_003", "Arpeggio Rise", (60, 64, 67, 72, 67, 64, 60)),
    ("fixture_004", "Minor Turn", (69, 71, 72, 71, 69, 67, 65, 64)),
    ("fixture_005", "Folk Arc", (64, 67, 69, 67, 64, 62, 60, 62, 64)),
    ("fixture_006", "Small Wave", (60, 62, 61, 63, 62, 64, 63, 65)),
    ("fixture_007", "Wide Leap Return", (60, 67, 64, 72, 69, 76, 72, 67)),
    ("fixture_008", "Repeated Anchor", (60, 60, 67, 67, 69, 69, 67, 65)),
    ("fixture_009", "Chromatic Climb", (60, 61, 62, 63, 64, 65, 66, 67)),
    ("fixture_010", "Pentatonic Shape", (60, 62, 64, 67, 69, 67, 64, 62)),
    ("fixture_011", "Question Phrase", (65, 67, 69, 70, 69, 67, 69, 72)),
    ("fixture_012", "Answer Phrase", (72, 69, 67, 65, 64, 62, 64, 65)),
    ("fixture_013", "Slow Bell", (60, 67, 72, 67, 60, 55, 60)),
    ("fixture_014", "Neighbor Notes", (64, 65, 64, 62, 64, 65, 67, 65)),
    ("fixture_015", "Triad Ladder", (60, 64, 67, 62, 65, 69, 64, 67, 71)),
    ("fixture_016", "Falling Fifths", (76, 69, 74, 67, 72, 65, 71, 64)),
    ("fixture_017", "Modal Drift", (62, 65, 67, 69, 67, 65, 64, 62)),
    ("fixture_018", "Short Motif Chain", (60, 62, 64, 60, 62, 65, 60, 62, 67)),
    ("fixture_019", "Rhythm Starter", (67, 67, 69, 71, 72, 71, 69, 67)),
    ("fixture_020", "Closing Cadence", (72, 71, 69, 67, 65, 64, 62, 60, 55, 60)),
    ("fixture_021", "Ascending Step Variant A", (60, 62, 64, 65, 67, 69, 70, 72)),
    ("fixture_022", "Ascending Step Variant B", (60, 62, 64, 67, 65, 69, 71, 72)),
    ("fixture_023", "Arpeggio Rise Variant", (60, 64, 67, 71, 67, 64, 60)),
    ("fixture_024", "Pentatonic Shape Variant", (60, 62, 65, 67, 69, 67, 65, 62)),
    ("fixture_025", "Question Phrase Variant", (65, 67, 69, 72, 69, 67, 69, 72)),
    ("fixture_026", "Answer Phrase Variant", (72, 69, 67, 64, 65, 62, 64, 65)),
    ("fixture_027", "Short Motif Variant A", (60, 62, 64, 60, 62, 64, 60, 62, 65)),
    ("fixture_028", "Short Motif Variant B", (60, 62, 65, 60, 62, 65, 60, 62, 67)),
    ("fixture_029", "Closing Cadence Variant A", (72, 71, 69, 67, 64, 65, 62, 60, 55, 60)),
    ("fixture_030", "Closing Cadence Variant B", (72, 71, 69, 65, 67, 64, 62, 60, 55, 60)),
)


class FixtureMelodySource:
    source_name = "fixture"

    def load(self) -> list[Melody]:
        melodies = []
        for melody_id, title, pitches in FIXTURE_MELODIES:
            melodies.append(
                Melody.from_pitches(
                    melody_id=melody_id,
                    title=title,
                    pitches=pitches,
                    source=self.source_name,
                )
            )
        return melodies
