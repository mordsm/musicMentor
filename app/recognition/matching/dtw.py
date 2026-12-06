"""DTW-based melody matcher for improved alignment scoring."""

from __future__ import annotations

from math import inf
from typing import Sequence

from app.melody.models import Melody
from app.recognition.matching.simple import MatchScore, phrase_location_score, sequence_score, rhythm_similarity


def _dtw_matrix(n: int, m: int) -> list[list[float]]:
    return [[inf] * (m + 1) for _ in range(n + 1)]


def _interval_contour_cost(
    query_intervals: Sequence[int],
    candidate_intervals: Sequence[int],
    query_contour: Sequence[str],
    candidate_contour: Sequence[str],
    i: int,
    j: int,
) -> float:
    interval_diff = abs(query_intervals[i] - candidate_intervals[j])
    contour_penalty = 0.0 if query_contour[i] == candidate_contour[j] else 0.3
    return interval_diff + contour_penalty


def _dtw_distance(a: Sequence[float], b: Sequence[float]) -> float:
    if not a and not b:
        return 0.0
    if not a or not b:
        return float("inf")

    n, m = len(a), len(b)
    dtw = _dtw_matrix(n, m)
    dtw[0][0] = 0.0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(a[i - 1] - b[j - 1])
            dtw[i][j] = cost + min(dtw[i - 1][j], dtw[i][j - 1], dtw[i - 1][j - 1])

    return dtw[n][m]


def dtw_distance(a: Sequence[float], b: Sequence[float]) -> float:
    """Public wrapper kept for backward compatibility with tests.

    Delegates to internal `_dtw_distance` which computes full-sequence DTW.
    """
    return _dtw_distance(a, b)


def _dtw_distance_subsequence(a: Sequence[float], b: Sequence[float]) -> float:
    if not a and not b:
        return 0.0
    if not a or not b:
        return float("inf")

    n, m = len(a), len(b)
    dtw = _dtw_matrix(n, m)
    for j in range(m + 1):
        dtw[0][j] = 0.0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(a[i - 1] - b[j - 1])
            dtw[i][j] = cost + min(dtw[i - 1][j], dtw[i][j - 1], dtw[i - 1][j - 1])

    return min(dtw[n][1:])


def _dtw_distance_subsequence_with_contour(
    short_intervals: Sequence[int],
    long_intervals: Sequence[int],
    short_contour: Sequence[str],
    long_contour: Sequence[str],
) -> float:
    if not short_intervals and not long_intervals:
        return 0.0
    if not short_intervals or not long_intervals:
        return float("inf")

    n, m = len(short_intervals), len(long_intervals)
    dtw = _dtw_matrix(n, m)
    for j in range(m + 1):
        dtw[0][j] = 0.0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = _interval_contour_cost(
                short_intervals,
                long_intervals,
                short_contour,
                long_contour,
                i - 1,
                j - 1,
            )
            dtw[i][j] = cost + min(dtw[i - 1][j], dtw[i][j - 1], dtw[i - 1][j - 1])

    return min(dtw[n][1:])


def dtw_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0

    dist = _dtw_distance(a, b)
    norm = (len(a) + len(b)) / 2.0
    if norm <= 0:
        return 0.0
    score = 1.0 / (1.0 + dist / norm)
    return max(0.0, min(1.0, score))


def dtw_similarity_with_contour(query: Melody, candidate: Melody) -> float:
    if not query.normalized_intervals and not candidate.normalized_intervals:
        return 1.0
    if not query.normalized_intervals or not candidate.normalized_intervals:
        return 0.0

    if len(query.normalized_intervals) <= len(candidate.normalized_intervals):
        dist = _dtw_distance_subsequence_with_contour(
            query.normalized_intervals,
            candidate.normalized_intervals,
            query.contour,
            candidate.contour,
        )
    else:
        dist = _dtw_distance_subsequence_with_contour(
            candidate.normalized_intervals,
            query.normalized_intervals,
            candidate.contour,
            query.contour,
        )

    norm = (len(query.normalized_intervals) + len(candidate.normalized_intervals)) / 2.0
    if norm <= 0:
        return 0.0
    score = 1.0 / (1.0 + dist / norm)
    return max(0.0, min(1.0, score))


class DtwMelodyMatcher:
    """Matcher that uses DTW alignment for an improved alignment component."""

    def __init__(
        self,
        w_interval: float = 0.42,
        w_contour: float = 0.23,
        w_rhythm: float = 0.10,
        w_alignment: float = 0.25,
    ) -> None:
        total = w_interval + w_contour + w_rhythm + w_alignment
        if abs(total - 1.0) > 1e-6:
            raise ValueError("matcher weights must sum to 1.0")
        self.w_interval = w_interval
        self.w_contour = w_contour
        self.w_rhythm = w_rhythm
        self.w_alignment = w_alignment

    def compare(self, query: Melody, candidate: Melody) -> MatchScore:
        interval_score = sequence_score(query.normalized_intervals, candidate.normalized_intervals)
        contour_score = sequence_score(query.contour, candidate.contour)
        rhythm_score = rhythm_similarity(query.rhythm, candidate.rhythm)
        alignment_score = dtw_similarity_with_contour(query, candidate)
        pitch_score = sequence_score(query.pitches, candidate.pitches)
        location_score = phrase_location_score(query, candidate)

        overall = (
            interval_score * self.w_interval
            + contour_score * self.w_contour
            + rhythm_score * self.w_rhythm
            + alignment_score * self.w_alignment
        )

        return MatchScore(
            overall=round(overall, 4),
            interval_score=round(interval_score, 4),
            contour_score=round(contour_score, 4),
            rhythm_score=round(rhythm_score, 4),
            alignment_score=round(alignment_score, 4),
            pitch_score=round(pitch_score, 4),
            location_score=round(location_score, 4),
        )
