"""Benchmark Mutopia-derived queries against the combined corpus."""

from __future__ import annotations

import argparse
import json
from collections import Counter

from app.common.json_store import write_json
from app.evaluation.benchmark import format_failure_report
from app.evaluation.combined_corpus_benchmark import (
    CombinedCorpusBenchmarkResult,
    combined_corpus_benchmark_result_to_dict,
    run_combined_corpus_benchmark,
)
from app.evaluation.query_windows import melody_query_windows
from app.melody.models import Melody
from app.sources.corpus import load_combined_fixture_mutopia_corpus, load_mutopia_corpus


def run_mutopia_corpus_benchmark(
    *,
    query_melodies: list[Melody] | None = None,
    candidate_melodies: list[Melody] | None = None,
    variations_per_melody: int = 2,
    query_window_notes: int | None = None,
    windows_per_melody: int = 2,
    verify_tls: bool = True,
) -> CombinedCorpusBenchmarkResult:
    if query_melodies is None:
        query_melodies = load_mutopia_corpus(verify_tls=verify_tls)
    prebuilt_queries = False
    if query_window_notes is not None:
        query_melodies = melody_query_windows(
            query_melodies,
            max_notes=query_window_notes,
            windows_per_melody=windows_per_melody,
        )
        prebuilt_queries = True
    if candidate_melodies is None:
        candidate_melodies = load_combined_fixture_mutopia_corpus(verify_tls=verify_tls)
    return run_combined_corpus_benchmark(
        query_melodies=query_melodies,
        candidate_melodies=candidate_melodies,
        variations_per_melody=variations_per_melody,
        prebuilt_queries=prebuilt_queries,
        verify_tls=verify_tls,
    )


def mutopia_corpus_benchmark_result_to_dict(
    result: CombinedCorpusBenchmarkResult,
    query_melodies: list[Melody],
) -> dict[str, object]:
    payload = combined_corpus_benchmark_result_to_dict(result)
    payload["query_sources"] = dict(sorted(Counter(melody.source for melody in query_melodies).items()))
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Mutopia-derived queries against fixture + Mutopia candidates.")
    parser.add_argument("--variations-per-melody", type=int, default=2)
    parser.add_argument("--query-window-notes", type=int, help="Use fixed-size query windows instead of mutation variants.")
    parser.add_argument("--windows-per-melody", type=int, default=2)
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

    verify_tls = not args.allow_insecure_tls
    query_melodies = load_mutopia_corpus(verify_tls=verify_tls)
    result = run_mutopia_corpus_benchmark(
        query_melodies=query_melodies,
        variations_per_melody=args.variations_per_melody,
        query_window_notes=args.query_window_notes,
        windows_per_melody=args.windows_per_melody,
        verify_tls=verify_tls,
    )

    if args.json:
        payload = mutopia_corpus_benchmark_result_to_dict(result, query_melodies)
        if args.output:
            write_json(args.output, payload)
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return

    if args.output:
        raise SystemExit("--output requires --json")

    print(f"queries={result.query_count}")
    print("query_sources=" + ",".join(f"{source}:{count}" for source, count in sorted(Counter(melody.source for melody in query_melodies).items())))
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
