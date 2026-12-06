"""Brute-force tuner for SimpleMelodyMatcher weights.

Runs a small grid search over interval/contour/rhythm/alignment weights that
sum to 1.0 and reports top configurations by top-1 accuracy on the fixture
benchmark. Keep runtimes short by testing a coarse grid.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from time import perf_counter

import sys
from pathlib import Path

# Ensure repository root is importable when running this script directly.
repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources.fixtures import FixtureMelodySource
from app.evaluation.mutation import benchmark_queries
from app.melody.models import Melody
from app.recognition.matching.simple import SimpleMelodyMatcher
from app.recognition.orchestration.search import SearchOrchestrator


@dataclass
class Result:
    weights: tuple[float, float, float, float]
    top1: float
    top5: float
    mean_rank: float
    duration_s: float


def evaluate_weights(melodies: list[Melody], weights: tuple[float, float, float, float]) -> Result:
    w_interval, w_contour, w_rhythm, w_alignment = weights
    matcher = SimpleMelodyMatcher(w_interval=w_interval, w_contour=w_contour, w_rhythm=w_rhythm, w_alignment=w_alignment)
    orchestrator = SearchOrchestrator(melodies, matcher=matcher)

    queries = benchmark_queries(melodies, variations_per_melody=5)
    top1_hits = 0
    top5_hits = 0
    ranks = []
    started = perf_counter()
    for q in queries:
        res = orchestrator.search(q)
        ids = [m.melody.melody_id for m in res.matches]
        expected = q.metadata["reference_melody_id"]
        if ids and ids[0] == expected:
            top1_hits += 1
        if expected in ids:
            top5_hits += 1
            ranks.append(ids.index(expected) + 1)
    duration = perf_counter() - started
    qcount = len(queries)
    mean_rank = sum(ranks) / len(ranks) if ranks else float("inf")
    return Result(weights=weights, top1=top1_hits / qcount, top5=top5_hits / qcount, mean_rank=mean_rank, duration_s=duration)


def main():
    melodies = FixtureMelodySource().load()
    # coarse grid for interval, contour, rhythm; alignment = 1-sum(others)
    vals = [0.1, 0.2, 0.3, 0.4, 0.5]
    candidates = []
    for w_interval, w_contour, w_rhythm in product(vals, repeat=3):
        s = w_interval + w_contour + w_rhythm
        if s >= 1.0:
            continue
        w_alignment = round(1.0 - s, 6)
        weights = (round(w_interval, 4), round(w_contour, 4), round(w_rhythm, 4), round(w_alignment, 4))
        candidates.append(weights)

    results = []
    for weights in candidates:
        r = evaluate_weights(melodies, weights)
        results.append(r)
        print(f"weights={weights} top1={r.top1:.4f} top5={r.top5:.4f} mean_rank={r.mean_rank:.2f} time={r.duration_s:.2f}s")

    results.sort(key=lambda x: (x.top1, -x.mean_rank), reverse=True)
    print("\nTop results:")
    for r in results[:10]:
        print(f"weights={r.weights} top1={r.top1:.4f} top5={r.top5:.4f} mean_rank={r.mean_rank:.2f} time={r.duration_s:.2f}s")


if __name__ == "__main__":
    main()
