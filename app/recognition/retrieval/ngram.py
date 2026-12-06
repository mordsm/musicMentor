"""N-gram based candidate retrieval."""

from __future__ import annotations

from collections import Counter

from app.melody.models import Melody


class NgramCandidateRetriever:
    def __init__(self, melodies: list[Melody]) -> None:
        self._melodies = melodies

    def retrieve(self, query: Melody, limit: int = 20) -> list[Melody]:
        query_ngrams = Counter(query.ngrams)
        if not query_ngrams:
            return self._melodies[:limit]

        scored = []
        for melody in self._melodies:
            overlap = sum((query_ngrams & Counter(melody.ngrams)).values())
            contour_bonus = len(set(query.contour) & set(melody.contour))
            scored.append((overlap, contour_bonus, melody))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [melody for overlap, _bonus, melody in scored[:limit] if overlap > 0] or self._melodies[:limit]

