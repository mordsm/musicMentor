"""Baseline fuzzy melody matcher."""

from __future__ import annotations

from dataclasses import dataclass
from collections import Counter
from difflib import SequenceMatcher
from math import sqrt

from app.melody.models import Melody


@dataclass(frozen=True)
class MatchScore:
    overall: float
    interval_score: float
    contour_score: float
    rhythm_score: float
    alignment_score: float
    pitch_score: float = 0.0
    pitch_class_score: float = 0.0
    location_score: float = 0.0


class SimpleMelodyMatcher:
    """First measurable matcher for MelodyMatch.

    Weights are configurable to support tuning without changing algorithmic
    code paths. Defaults preserve previous weighting.
    """

    def __init__(
        self,
        w_interval: float = 0.30,
        w_contour: float = 0.15,
        w_rhythm: float = 0.10,
        w_alignment: float = 0.20,
        w_pitch_class: float = 0.25,
    ) -> None:
        total = w_interval + w_contour + w_rhythm + w_alignment + w_pitch_class
        if abs(total - 1.0) > 1e-6:
            if total <= 0:
                raise ValueError("matcher weights must sum to a positive value")
            w_interval /= total
            w_contour /= total
            w_rhythm /= total
            w_alignment /= total
            w_pitch_class /= total
        self.w_interval = w_interval
        self.w_contour = w_contour
        self.w_rhythm = w_rhythm
        self.w_alignment = w_alignment
        self.w_pitch_class = w_pitch_class

    def compare(self, query: Melody, candidate: Melody) -> MatchScore:
        pitch_class_score = max(
            max_partial_sequence_score(_pitch_classes(query.pitches), _pitch_classes(candidate.pitches)),
            pitch_class_histogram_score(query.pitches, candidate.pitches),
        )
        interval_score = max(
            max_partial_sequence_score(query.normalized_intervals, candidate.normalized_intervals),
            pitch_class_score,
        )
        contour_score = max_partial_sequence_score(query.contour, candidate.contour)
        rhythm_score = rhythm_similarity(query.rhythm, candidate.rhythm)
        alignment_score = max_partial_sequence_score(query.normalized_intervals, candidate.normalized_intervals)
        pitch_score = max_partial_sequence_score(query.pitches, candidate.pitches)
        location_score = phrase_location_score(query, candidate)
        overall = (
            interval_score * self.w_interval
            + contour_score * self.w_contour
            + rhythm_score * self.w_rhythm
            + alignment_score * self.w_alignment
            + pitch_class_score * self.w_pitch_class
        )
        return MatchScore(
            overall=round(overall, 4),
            interval_score=round(interval_score, 4),
            contour_score=round(contour_score, 4),
            rhythm_score=round(rhythm_score, 4),
            alignment_score=round(alignment_score, 4),
            pitch_score=round(pitch_score, 4),
            pitch_class_score=round(pitch_class_score, 4),
            location_score=round(location_score, 4),
        )


def sequence_score(left: tuple[object, ...], right: tuple[object, ...]) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return SequenceMatcher(a=left, b=right, autojunk=False).ratio()


def _pitch_classes(pitches: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(pitch % 12 for pitch in pitches)


def pitch_class_histogram_score(query: tuple[int, ...], candidate: tuple[int, ...]) -> float:
    if not query or not candidate:
        return 0.0
    query_counts = Counter(_pitch_classes(query))
    candidate_counts = Counter(_pitch_classes(candidate))
    keys = set(query_counts) | set(candidate_counts)
    dot = sum(query_counts[key] * candidate_counts[key] for key in keys)
    query_norm = sqrt(sum(value * value for value in query_counts.values()))
    candidate_norm = sqrt(sum(value * value for value in candidate_counts.values()))
    if query_norm <= 0 or candidate_norm <= 0:
        return 0.0
    return dot / (query_norm * candidate_norm)


def max_partial_sequence_score(query: tuple[object, ...], candidate: tuple[object, ...]) -> float:
    if not query or not candidate:
        return 0.0
    if len(candidate) < len(query):
        return sequence_score(query, candidate)
    if contains_subsequence(candidate, query):
        return 1.0

    best = 0.0
    window = len(query)
    for start in range(len(candidate) - window + 1):
        best = max(best, sequence_score(query, candidate[start : start + window]))
    return best


def best_partial_sequence_start(query: tuple[int, ...], candidate: tuple[int, ...]) -> int | None:
    if not query or not candidate or len(candidate) < len(query):
        return None
    exact_start = subsequence_start(candidate, query)
    if exact_start is not None:
        return exact_start
    best = -1.0
    best_start = 0
    window = len(query)
    for start in range(len(candidate) - window + 1):
        score = sequence_score(query, candidate[start : start + window])
        if score > best:
            best = score
            best_start = start
    return best_start


def phrase_location_score(query: Melody, candidate: Melody) -> float:
    expected_start = query.metadata.get("source_start_index")
    if not isinstance(expected_start, int):
        return 0.0
    actual_start = best_partial_sequence_start(query.pitches, candidate.pitches)
    if actual_start is None:
        return 0.0
    max_distance = max(1, len(candidate.notes) - 1)
    return max(0.0, 1.0 - abs(actual_start - expected_start) / max_distance)


def contains_subsequence(candidate: tuple[object, ...], query: tuple[object, ...]) -> bool:
    return subsequence_start(candidate, query) is not None


def subsequence_start(candidate: tuple[object, ...], query: tuple[object, ...]) -> int | None:
    if not query:
        return 0
    if len(candidate) < len(query):
        return None
    first = query[0]
    last_start = len(candidate) - len(query)
    for start in range(last_start + 1):
        if candidate[start] == first and candidate[start : start + len(query)] == query:
            return start
    return None


def rhythm_similarity(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    differences = [abs(left[index] - right[index]) for index in range(size)]
    mean_difference = sum(differences) / size
    length_penalty = abs(len(left) - len(right)) / max(len(left), len(right))
    return max(0.0, 1.0 - mean_difference - length_penalty * 0.25)
