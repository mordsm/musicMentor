"""Dynamic Personalization & Observation-Driven Adaptation Layer for MusicMentor.

Integrates Active Knowledge Architecture principles strictly within MusicMentor's
evidence-honesty invariants (§3):
- Real-time depth modulation (concise / balanced / detailed) driven by objective MIDI
  pace signals and learner activity, NEVER speculative emotion labels.
- Explicit learner-chosen energy mode (calm / focused / short) for zero-waste pacing.
- Observation-based adaptive hesitation threshold (median inter-note pace instead of
  a rigid one-size-fits-all clock) and natural stopping offers at completed phrase peaks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Literal

EnergyMode = Literal["calm", "focused", "short"]
CommunicationDepth = Literal["concise", "balanced", "detailed"]
PaceRegime = Literal["sprint", "steady", "recovery_needed"]

VALID_ENERGY_MODES: frozenset[str] = frozenset({"calm", "focused", "short"})
VALID_COMMUNICATION_STYLES: frozenset[str] = frozenset({"concise", "balanced", "detailed"})


def normalize_energy_mode(value: str | None) -> EnergyMode:
    cleaned = str(value or "calm").strip().lower()
    if cleaned in VALID_ENERGY_MODES:
        return cleaned  # type: ignore[return-value]
    return "calm"


def normalize_communication_style(value: str | None) -> CommunicationDepth:
    cleaned = str(value or "balanced").strip().lower()
    if cleaned in VALID_COMMUNICATION_STYLES:
        return cleaned  # type: ignore[return-value]
    return "balanced"


@dataclass
class SessionPaceTracker:
    """Tracks strictly objective in-session MIDI pace & activity signals per learner."""

    energy_mode: EnergyMode = "calm"
    preferred_style: CommunicationDepth = "balanced"
    last_note_time_s: float | None = None
    inter_note_intervals_s: list[float] = field(default_factory=list)
    clean_note_streak: int = 0
    recent_outcomes: list[bool] = field(default_factory=list)  # True=correct, False=wrong (rolling window)
    units_completed: int = 0
    natural_stop_offered: bool = False

    def record_note(self, now_s: float, *, correct: bool) -> None:
        if self.last_note_time_s is not None:
            dt = now_s - self.last_note_time_s
            # Ignore long pauses between attempts (> 15s) or instant chord bounces (< 0.04s)
            if 0.04 <= dt <= 15.0:
                self.inter_note_intervals_s.append(round(dt, 3))
                if len(self.inter_note_intervals_s) > 24:
                    self.inter_note_intervals_s = self.inter_note_intervals_s[-24:]
        self.last_note_time_s = now_s

        if correct:
            self.clean_note_streak += 1
        else:
            self.clean_note_streak = 0

        self.recent_outcomes.append(bool(correct))
        if len(self.recent_outcomes) > 10:
            self.recent_outcomes = self.recent_outcomes[-10:]

    def reset_attempt_clock(self) -> None:
        """Reset inter-note clock across demos/pauses so pause time never skews pace."""
        self.last_note_time_s = None

    @property
    def median_inter_note_s(self) -> float | None:
        if len(self.inter_note_intervals_s) < 3:
            return None
        return round(float(median(self.inter_note_intervals_s)), 3)

    @property
    def pace_regime(self) -> PaceRegime:
        """Objective pace classification — never an emotion diagnosis (§3)."""
        recent_errors = sum(1 for ok in self.recent_outcomes[-6:] if not ok)
        if recent_errors >= 3:
            return "recovery_needed"

        # Detect meaningful slowdown in latest 3 intervals vs earlier baseline
        if len(self.inter_note_intervals_s) >= 8:
            baseline = float(median(self.inter_note_intervals_s[:-3]))
            latest = float(median(self.inter_note_intervals_s[-3:]))
            if baseline > 0 and latest >= max(2.8, baseline * 2.2) and recent_errors >= 1:
                return "recovery_needed"

        med = self.median_inter_note_s
        if self.clean_note_streak >= 4 and (med is None or med <= 1.6):
            return "sprint"
        if self.energy_mode == "focused" and recent_errors == 0 and self.clean_note_streak >= 2:
            return "sprint"
        return "steady"

    def compute_adaptive_hesitation_s(self, base_timeout_s: float = 10.0) -> float:
        """Compute observation-driven hesitation threshold (always >= 10.0s before offering another demo)."""
        min_floor = max(10.0, float(base_timeout_s))
        med = self.median_inter_note_s
        if med is not None:
            adaptive = max(min_floor, min(18.0, med * 3.5))
            if self.energy_mode == "calm":
                adaptive = min(18.0, adaptive * 1.1)
        else:
            adaptive = min_floor

        if self.energy_mode == "focused":
            adaptive = max(min_floor, adaptive * 0.85)
        elif self.energy_mode == "short":
            adaptive = max(min_floor, adaptive * 0.9)
        return round(max(10.0, adaptive), 2)

    def select_communication_depth(self, *, explicit_detail_requested: bool = False) -> CommunicationDepth:
        """Modulate Emma's explanation richness in real time based on pace & explicit preference."""
        if explicit_detail_requested:
            return "detailed"
        regime = self.pace_regime
        if regime == "recovery_needed":
            return "detailed"
        if self.energy_mode in {"focused", "short"} or regime == "sprint":
            return "concise"
        return self.preferred_style

    def recommended_demo_tempo(self, default_tempo: float = 1.0, slow_tempo: float = 0.7) -> float:
        """Choose comfortable demonstration tempo from explicit energy mode and observed pace."""
        if self.pace_regime == "recovery_needed":
            return round(max(0.65, slow_tempo), 2)
        if self.energy_mode == "calm":
            return round(min(default_tempo, 0.9), 2)
        return round(default_tempo, 2)

    def should_offer_natural_stop(self, *, elapsed_session_s: float, target_minutes: int, just_succeeded: bool) -> bool:
        """Offer a natural stopping point ONLY at a completed phrase peak (never mid-phrase)."""
        if self.natural_stop_offered or not just_succeeded:
            return False
        effective_target_min = 5 if self.energy_mode == "short" else max(5, int(target_minutes))
        return elapsed_session_s >= effective_target_min * 60.0

    def to_dict(self, *, base_timeout_s: float = 10.0) -> dict[str, object]:
        return {
            "energy_mode": self.energy_mode,
            "preferred_style": self.preferred_style,
            "pace_regime": self.pace_regime,
            "communication_depth": self.select_communication_depth(),
            "median_inter_note_s": self.median_inter_note_s,
            "clean_note_streak": self.clean_note_streak,
            "adaptive_hesitation_s": self.compute_adaptive_hesitation_s(base_timeout_s),
            "units_completed": self.units_completed,
            "natural_stop_offered": self.natural_stop_offered,
        }
