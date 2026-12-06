"""Evaluate DtwMelodyMatcher against the fixture benchmark."""

from __future__ import annotations

import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources.fixtures import FixtureMelodySource
from app.evaluation.mutation import benchmark_queries
from app.recognition.matching.dtw import DtwMelodyMatcher
from app.recognition.orchestration.search import SearchOrchestrator


def main() -> None:
    melodies = FixtureMelodySource().load()
    matcher = DtwMelodyMatcher(w_interval=0.45, w_contour=0.15, w_rhythm=0.10, w_alignment=0.30)
    orchestrator = SearchOrchestrator(melodies, matcher=matcher)
    queries = benchmark_queries(melodies, variations_per_melody=5)

    top1_hits = 0
    top5_hits = 0
    ranks: list[int] = []

    for query in queries:
        result = orchestrator.search(query)
        ids = [match.melody.melody_id for match in result.matches]
        expected = query.metadata["reference_melody_id"]
        if ids and ids[0] == expected:
            top1_hits += 1
        if expected in ids:
            top5_hits += 1
            ranks.append(ids.index(expected) + 1)

    print(f"top1_accuracy={top1_hits / len(queries):.4f}")
    print(f"top5_accuracy={top5_hits / len(queries):.4f}")
    print(f"mean_rank={(sum(ranks) / len(ranks)) if ranks else 0:.4f}")


if __name__ == "__main__":
    main()
