"""Benchmark fixture queries against a combined fixture + Mutopia corpus."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass

from app.common.json_store import write_json
from app.evaluation.benchmark import BenchmarkFailure, benchmark_result_to_dict, classify_failure, format_failure_report
from app.evaluation.mutation import benchmark_queries
from app.melody.models import Melody
from app.recognition.orchestration.search import SearchOrchestrator
from app.sources.corpus import load_combined_fixture_mutopia_corpus, load_fixture_corpus


@dataclass(frozen=True)
class CombinedCorpusBenchmarkResult:
    query_count: int
    candidate_count: int
    candidate_sources: dict[str, int]
    top1_accuracy: float
    top5_accuracy: float
    mean_rank: float
    mean_latency_ms: float
    ambiguous_query_count: int
    failures: tuple[BenchmarkFailure, ...]


def run_combined_corpus_benchmark(
    *,
    query_melodies: list[Melody] | None = None,
    candidate_melodies: list[Melody] | None = None,
    variations_per_melody: int = 5,
    prebuilt_queries: bool = False,
    verify_tls: bool = True,
) -> CombinedCorpusBenchmarkResult:
    if query_melodies is None:
        query_melodies = load_fixture_corpus()
    if candidate_melodies is None:
        candidate_melodies = load_combined_fixture_mutopia_corpus(verify_tls=verify_tls)

    orchestrator = SearchOrchestrator(candidate_melodies)
    queries = query_melodies if prebuilt_queries else benchmark_queries(query_melodies, variations_per_melody=variations_per_melody)
    candidate_titles = {melody.melody_id: melody.title for melody in candidate_melodies}
    top1_hits = 0
    top5_hits = 0
    ambiguous_query_count = 0
    ranks = []
    latencies = []
    failures: list[BenchmarkFailure] = []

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
                    expected_title=candidate_titles[expected_id],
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
    return CombinedCorpusBenchmarkResult(
        query_count=query_count,
        candidate_count=len(candidate_melodies),
        candidate_sources=dict(sorted(Counter(melody.source for melody in candidate_melodies).items())),
        top1_accuracy=round(top1_hits / query_count, 4),
        top5_accuracy=round(top5_hits / query_count, 4),
        mean_rank=round(sum(ranks) / len(ranks), 4) if ranks else 0.0,
        mean_latency_ms=round(sum(latencies) / len(latencies), 4) if latencies else 0.0,
        ambiguous_query_count=ambiguous_query_count,
        failures=tuple(failures),
    )


def combined_corpus_benchmark_result_to_dict(result: CombinedCorpusBenchmarkResult) -> dict[str, object]:
    payload = benchmark_result_to_dict(result)  # type: ignore[arg-type]
    payload["candidate_count"] = result.candidate_count
    payload["candidate_sources"] = result.candidate_sources
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark fixture queries against fixture + Mutopia candidates.")
    parser.add_argument("--variations-per-melody", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", help="Write JSON benchmark result to this path. Requires --json.")
    parser.add_argument("--failures", action="store_true")
    parser.add_argument("--failure-limit", type=int, default=10)
    parser.add_argument(
        "--allow-insecure-tls",
        action="store_true",
        help="Disable TLS certificate verification if Mutopia cache is not already populated.",
    )
    args = parser.parse_args()

    result = run_combined_corpus_benchmark(variations_per_melody=args.variations_per_melody, verify_tls=not args.allow_insecure_tls)
    if args.json:
        payload = combined_corpus_benchmark_result_to_dict(result)
        if args.output:
            write_json(args.output, payload)
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return

    if args.output:
        raise SystemExit("--output requires --json")

    print(f"queries={result.query_count}")
    print(f"candidates={result.candidate_count}")
    print("candidate_sources=" + ",".join(f"{source}:{count}" for source, count in result.candidate_sources.items()))
    print(f"top1_accuracy={result.top1_accuracy:.4f}")
    print(f"top5_accuracy={result.top5_accuracy:.4f}")
    print(f"mean_rank={result.mean_rank:.4f}")
    print(f"mean_latency_ms={result.mean_latency_ms:.4f}")
    print(f"ambiguous_queries={result.ambiguous_query_count}")
    if args.failures:
        print(format_failure_report(result, limit=args.failure_limit))  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
