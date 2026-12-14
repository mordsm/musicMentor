"""V1.3 Hint accounting rules (exact weights and independent-test conversion)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

HINT_WEIGHTS: dict[str, int] = {
    "show_note_name": 1,
    "highlight_key_or_note": 1,
    "replay_note_or_phrase": 1,
    "extra_full_demo": 1,
}

GUIDED_MAX_HINTS = 3


@dataclass(frozen=True)
class HintEvent:
    hint_types: tuple[str, ...]
    weight: int
    note_index: int | None = None


@dataclass
class HintLedger:
    """Tracks answered help requests per attempt.

    Per V1.3:
    - Each answered help request counts as 1 even if combining multiple modalities.
    - A repeated request counts again (+1).
    - Normal staff display is never a hint (0).
    - Any hint during an independent test converts the attempt to guided.
    """

    events: list[HintEvent] = field(default_factory=list)

    @property
    def total_hints(self) -> int:
        return sum(ev.weight for ev in self.events)

    def record_request(
        self,
        hint_types: str | Sequence[str],
        *,
        note_index: int | None = None,
    ) -> HintEvent:
        normalized = (hint_types,) if isinstance(hint_types, str) else tuple(hint_types)
        if not normalized:
            raise ValueError("hint request must specify at least one hint type")
        for ht in normalized:
            if ht not in HINT_WEIGHTS:
                raise ValueError(f"unknown hint type {ht!r}; allowed: {sorted(HINT_WEIGHTS)}")
        # One answered request counts once (weight = 1) even if multi-modal.
        event = HintEvent(hint_types=normalized, weight=1, note_index=note_index)
        self.events.append(event)
        return event

    def to_dict(self) -> dict[str, object]:
        return {
            "total_hints": self.total_hints,
            "events": [
                {"hint_types": list(e.hint_types), "weight": e.weight, "note_index": e.note_index}
                for e in self.events
            ],
        }
