"""Scientific pitch spelling validation, MIDI conversion, and Hebrew display names."""

from __future__ import annotations

import re

_SPELLING_RE = re.compile(r"^([A-G])(##|#|bb|b)?(-?\d+)$")

_NATURAL_OFFSETS: dict[str, int] = {
    "C": 0,
    "D": 2,
    "E": 4,
    "F": 5,
    "G": 7,
    "A": 9,
    "B": 11,
}

_ACCIDENTAL_OFFSETS: dict[str, int] = {
    "": 0,
    "#": 1,
    "##": 2,
    "b": -1,
    "bb": -2,
}

_HEBREW_LETTER_NAMES: dict[str, str] = {
    "C": "דו",
    "D": "רה",
    "E": "מי",
    "F": "פה",
    "G": "סול",
    "A": "לה",
    "B": "סי",
}

_HEBREW_ACCIDENTAL_NAMES: dict[str, str] = {
    "": "",
    "#": " דיאז",
    "##": " דיאז כפול",
    "b": " במול",
    "bb": " במול כפול",
}


def parse_spelling(spelling: str) -> tuple[str, str, int]:
    """Parse scientific pitch spelling into (letter, accidental, octave)."""
    if not isinstance(spelling, str):
        raise ValueError("spelling must be a string")
    match = _SPELLING_RE.match(spelling)
    if match is None:
        raise ValueError(
            f"invalid pitch spelling {spelling!r}; expected format like 'C4', 'F#4', 'Bb3', or 'B#3'"
        )
    letter, accidental, octave_str = match.groups()
    return letter, accidental or "", int(octave_str)


def parse_spelling_to_midi(spelling: str) -> int:
    """Convert scientific pitch spelling (including enharmonics) to MIDI 0..127."""
    letter, accidental, octave = parse_spelling(spelling)
    midi = (octave + 1) * 12 + _NATURAL_OFFSETS[letter] + _ACCIDENTAL_OFFSETS[accidental]
    if not 0 <= midi <= 127:
        raise ValueError(
            f"spelling {spelling!r} maps to MIDI {midi}, outside valid range 0..127"
        )
    return midi


def hebrew_name_from_spelling(spelling: str, *, include_octave: bool = True) -> str:
    """Return accurate Hebrew note name preserving musical spelling (sharps/flats)."""
    letter, accidental, octave = parse_spelling(spelling)
    base = f"{_HEBREW_LETTER_NAMES[letter]}{_HEBREW_ACCIDENTAL_NAMES[accidental]}"
    if not include_octave:
        return base
    return f"{base} {octave}"


def spelling_to_vexflow(spelling: str) -> tuple[str, str | None]:
    """Convert scientific pitch spelling into VexFlow (key, accidental) pair."""
    letter, accidental, octave = parse_spelling(spelling)
    key = f"{letter.lower()}{accidental}/{octave}"
    return key, (accidental if accidental else None)
