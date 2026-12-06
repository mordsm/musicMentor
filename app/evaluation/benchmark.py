"""Benchmark runner for the first MelodyMatch vertical slice."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass

from app.evaluation.mutation import benchmark_queries
from app.common.json_store import write_json
from app.melody.models import Melody
from app.recognition.orchestration.search import SearchOrchestrator
from app.sources.fixtures import FixtureMelodySource


@dataclass(frozen=True)
class BenchmarkResult:
    query_count: int
    top1_accuracy: float
    top5_accuracy: float
    mean_rank: float
    mean_latency_ms: float
    ambiguous_query_count: int
    failures: tuple["BenchmarkFailure", ...]


@dataclass(frozen=True)
class BenchmarkFailure:
    query_id: str
    mutation_type: str
    expected_melody_id: str
    expected_title: str
    top_match_id: str | None
    top_match_title: str | None
    expected_rank: int | None
    failure_type: str
    top_score: float | None
    expected_score: float | None
    score_gap: float | None

    def to_dict(self) -> dict[str, object]:
        return {
            "query_id": self.query_id,
            "mutation_type": self.mutation_type,
            "expected_melody_id": self.expected_melody_id,
            "expected_title": self.expected_title,
            "top_match_id": self.top_match_id,
            "top_match_title": self.top_match_title,
            "expected_rank": self.expected_rank,
            "failure_type": self.failure_type,
            "top_score": self.top_score,
            "expected_score": self.expected_score,
            "score_gap": self.score_gap,
        }


def benchmark_result_to_dict(result: BenchmarkResult) -> dict[str, object]:
    return {
        "query_count": result.query_count,
        "top1_accuracy": result.top1_accuracy,
        "top5_accuracy": result.top5_accuracy,
        "mean_rank": result.mean_rank,
        "mean_latency_ms": result.mean_latency_ms,
        "ambiguous_query_count": result.ambiguous_query_count,
        "top1_misses": len(result.failures),
        "failures": [failure.to_dict() for failure in result.failures],
    }


def run_benchmark(melodies: list[Melody] | None = None, variations_per_melody: int = 5) -> BenchmarkResult:
    if melodies is None:
        melodies = FixtureMelodySource().load()

    orchestrator = SearchOrchestrator(melodies)
    queries = benchmark_queries(melodies, variations_per_melody=variations_per_melody)
    top1_hits = 0
    top5_hits = 0
    ambiguous_query_count = 0
    ranks = []
    latencies = []
    failures = []
    melody_titles = {melody.melody_id: melody.title for melody in melodies}

    for query in queries:
        expected_id = query.metadata["reference_melody_id"]
        mutation_type = query.metadata["mutation_type"]
        result = orchestrator.search(query)
        if result.is_ambiguous:
            ambiguous_query_count += 1
        latencies.append(result.latency_ms)
        match_ids = [match.melody.melody_id for match in result.matches]
        expected_rank = match_ids.index(expected_id) + 1 if expected_id in match_ids else None
        if match_ids and match_ids[0] == expected_id:
            top1_hits += 1
        if expected_id in match_ids:
            top5_hits += 1
            ranks.append(expected_rank or 0)
        if not match_ids or match_ids[0] != expected_id:
            top_match = result.matches[0] if result.matches else None
            expected_match = next((match for match in result.matches if match.melody.melody_id == expected_id), None)
            top_score = top_match.score.overall if top_match else None
            expected_score = expected_match.score.overall if expected_match else None
            failures.append(
                BenchmarkFailure(
                    query_id=query.melody_id,
                    mutation_type=mutation_type,
                    expected_melody_id=expected_id,
                    expected_title=melody_titles[expected_id],
                    top_match_id=top_match.melody.melody_id if top_match else None,
                    top_match_title=top_match.melody.title if top_match else None,
                    expected_rank=expected_rank,
                    failure_type=classify_failure(
                        expected_rank,
                        top_score,
                        expected_score,
                        is_ambiguous=result.is_ambiguous,
                        ambiguity_ids=tuple(match.melody.melody_id for match in result.ambiguity_group),
                        expected_id=expected_id,
                    ),
                    top_score=top_score,
                    expected_score=expected_score,
                    score_gap=round(top_score - expected_score, 4)
                    if top_score is not None and expected_score is not None
                    else None,
                )
            )

    query_count = len(queries)
    mean_rank = sum(ranks) / len(ranks) if ranks else 0.0
    mean_latency = sum(latencies) / len(latencies) if latencies else 0.0
    return BenchmarkResult(
        query_count=query_count,
        top1_accuracy=round(top1_hits / query_count, 4),
        top5_accuracy=round(top5_hits / query_count, 4),
        mean_rank=round(mean_rank, 4),
        mean_latency_ms=round(mean_latency, 4),
        ambiguous_query_count=ambiguous_query_count,
        failures=tuple(failures),
    )


def classify_failure(
    expected_rank: int | None,
    top_score: float | None = None,
    expected_score: float | None = None,
    *,
    is_ambiguous: bool = False,
    ambiguity_ids: tuple[str, ...] = (),
    expected_id: str | None = None,
) -> str:
    if expected_rank is None:
        return "RETRIEVAL_OR_MATCHING_FAILURE"
    if is_ambiguous and expected_id in ambiguity_ids:
        return "AMBIGUOUS_MATCH"
    if top_score is not None and expected_score is not None and abs(top_score - expected_score) <= 0.0001:
        return "AMBIGUOUS_MATCH"
    if expected_rank > 1:
        return "RANKING_FAILURE"
    return "NONE"


def format_failure_report(result: BenchmarkResult, limit: int = 10) -> str:
    lines = []
    lines.append(f"top1_misses={len(result.failures)}")
    by_mutation = Counter(failure.mutation_type for failure in result.failures)
    if by_mutation:
        lines.append("misses_by_mutation=" + ",".join(f"{name}:{count}" for name, count in sorted(by_mutation.items())))
    by_type = Counter(failure.failure_type for failure in result.failures)
    if by_type:
        lines.append("misses_by_type=" + ",".join(f"{name}:{count}" for name, count in sorted(by_type.items())))
    for failure in result.failures[:limit]:
        rank = "not_top5" if failure.expected_rank is None else str(failure.expected_rank)
        lines.append(
            "miss "
            f"query={failure.query_id} "
            f"mutation={failure.mutation_type} "
            f"expected={failure.expected_melody_id}({failure.expected_title}) "
            f"top={failure.top_match_id}({failure.top_match_title}) "
            f"expected_rank={rank} "
            f"type={failure.failure_type} "
            f"top_score={failure.top_score} "
            f"expected_score={failure.expected_score} "
            f"score_gap={failure.score_gap}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MelodyMatch fixture benchmark.")
    parser.add_argument(
        "--variations-per-melody",
        type=int,
        default=5,
        help="Number of synthetic query variations to generate for each reference melody.",
    )
    parser.add_argument(
        "--failures",
        action="store_true",
        help="Print a compact report of Top-1 misses.",
    )
    parser.add_argument(
        "--failure-limit",
        type=int,
        default=10,
        help="Maximum number of miss rows to print when --failures is set.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print benchmark result as JSON.",
    )
    parser.add_argument(
        "--output",
        help="Write JSON benchmark result to this path. Requires --json.",
    )
    args = parser.parse_args()

    result = run_benchmark(variations_per_melody=args.variations_per_melody)
    if args.json:
        payload = benchmark_result_to_dict(result)
        if args.output:
            write_json(args.output, payload)
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return

    if args.output:
        raise SystemExit("--output requires --json")

    print(f"queries={result.query_count}")
    print(f"top1_accuracy={result.top1_accuracy:.4f}")
    print(f"top5_accuracy={result.top5_accuracy:.4f}")
    print(f"mean_rank={result.mean_rank:.4f}")
    print(f"mean_latency_ms={result.mean_latency_ms:.4f}")
    print(f"ambiguous_queries={result.ambiguous_query_count}")
    if args.failures:
        print(format_failure_report(result, limit=args.failure_limit))


if __name__ == "__main__":
    main()
