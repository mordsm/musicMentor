"""Enhanced candidate retriever combining n-grams, contour and rhythm similarity."""

from __future__ import annotations

from collections import Counter
from typing import List

from app.melody.models import Melody
from app.recognition.matching.simple import contains_subsequence, rhythm_similarity


class EnhancedCandidateRetriever:
    def __init__(self, melodies: List[Melody]) -> None:
        self._melodies = melodies

    def retrieve(self, query: Melody, limit: int = 20) -> List[Melody]:
        priority_candidates = [melody for melody in self._melodies if melody.source == "guitar_famous"]
        exact_pitch_matches = [
            melody
            for melody in self._melodies
            if len(query.pitches) >= 8 and contains_subsequence(melody.pitches, query.pitches)
        ]
        if exact_pitch_matches:
            return _dedupe_melodies([*exact_pitch_matches, *priority_candidates])[:limit]

        query_ngrams = Counter(query.ngrams)
        scored = []

        for melody in self._melodies:
            # ngram overlap
            overlap = 0
            if query_ngrams and melody.ngrams:
                overlap = sum((query_ngrams & Counter(melody.ngrams)).values())

            # contour overlap bonus (set intersection size)
            contour_bonus = len(set(query.contour) & set(melody.contour))

            # rhythm similarity in [0,1]
            rhythm_sim = rhythm_similarity(query.rhythm, melody.rhythm)

            # Combine scores with heuristic weights. We normalize components to avoid bias
            # towards longer melodies: overlap is divided by max possible ngrams
            norm_overlap = 0.0
            if query.ngrams and melody.ngrams:
                norm_overlap = overlap / max(1, len(query.ngrams))

            score = norm_overlap * 0.6 + (contour_bonus / (1 + max(len(query.contour), len(melody.contour)))) * 0.2 + rhythm_sim * 0.2

            scored.append((score, norm_overlap, rhythm_sim, melody))

        # Sort primarily by combined score, then by overlap and rhythm to break ties
        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return _dedupe_melodies([*priority_candidates, *(melody for _score, _o, _r, melody in scored)])[:limit]


def _dedupe_melodies(melodies: list[Melody]) -> list[Melody]:
    seen: set[str] = set()
    unique: list[Melody] = []
    for melody in melodies:
        if melody.melody_id in seen:
            continue
        seen.add(melody.melody_id)
        unique.append(melody)
    return unique
