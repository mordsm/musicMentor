"""Grid search for DtwMelodyMatcher weights."""

from __future__ import annotations

import sys
from pathlib import Path
from itertools import product
from time import perf_counter

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.sources.fixtures import FixtureMelodySource
from app.evaluation.mutation import benchmark_queries
from app.recognition.matching.dtw import DtwMelodyMatcher
from app.recognition.orchestration.search import SearchOrchestrator


def evaluate(weights: tuple[float, float, float, float], melodies):
    matcher = DtwMelodyMatcher(
        w_interval=weights[0],
        w_contour=weights[1],
        w_rhythm=weights[2],
        w_alignment=weights[3],
    )
    orchestrator = SearchOrchestrator(melodies, matcher=matcher)
    queries = benchmark_queries(melodies, variations_per_melody=5)
    top1 = 0
    top5 = 0
    ranks = []
    start = perf_counter()
    for q in queries:
        result = orchestrator.search(q)
        ids = [m.melody.melody_id for m in result.matches]
        expected = q.metadata["reference_melody_id"]
        if ids and ids[0] == expected:
            top1 += 1
        if expected in ids:
            top5 += 1
            ranks.append(ids.index(expected) + 1)
    duration = perf_counter() - start
    return {
        "weights": weights,
        "top1": top1 / len(queries),
        "top5": top5 / len(queries),
        "mean_rank": sum(ranks) / len(ranks) if ranks else float("inf"),
        "duration": duration,
    }


def main():
    melodies = FixtureMelodySource().load()
    results = []
    vals = [0.1, 0.2, 0.3, 0.4, 0.5]
    for w_interval, w_contour, w_rhythm in product(vals, repeat=3):
        total = w_interval + w_contour + w_rhythm
        if total >= 1.0:
            continue
        w_alignment = round(1.0 - total, 4)
        weights = (w_interval, w_contour, w_rhythm, w_alignment)
        results.append(evaluate(weights, melodies))
        print(f"evaluated {weights} top1={results[-1]['top1']:.4f} top5={results[-1]['top5']:.4f} mean_rank={results[-1]['mean_rank']:.4f}")

    results.sort(key=lambda item: (item["top1"], -item["mean_rank"]), reverse=True)
    print("\nTop results:")
    for item in results[:10]:
        print(
            f"weights={item['weights']} top1={item['top1']:.4f} top5={item['top5']:.4f} mean_rank={item['mean_rank']:.4f} duration={item['duration']:.2f}s"
        )


if __name__ == "__main__":
    main()
