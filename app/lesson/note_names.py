"""Plain Hebrew note names with MIDI numbers to avoid octave ambiguity."""

_NAMES = ("דו", "דו דיאז", "רה", "רה דיאז", "מי", "פה", "פה דיאז",
          "סול", "סול דיאז", "לה", "לה דיאז", "סי")


def hebrew_note_name(pitch: int) -> str:
    if not isinstance(pitch, int) or isinstance(pitch, bool) or not 0 <= pitch <= 127:
        raise ValueError("pitch must be a MIDI note between 0 and 127")
    return f"{_NAMES[pitch % 12]}, אוקטבה {pitch // 12 - 1} (MIDI {pitch})"
