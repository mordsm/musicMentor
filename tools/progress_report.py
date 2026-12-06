"""Print a progress summary from persisted progress events JSON."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.progress.persistence import load_progress_events, save_progress_summaries
from app.progress.reporting import format_progress_report
from app.progress.summary import summarize_progress_by_melody


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize MusicMentor progress events.")
    parser.add_argument("events", help="Path to a progress events JSON file.")
    parser.add_argument("--summary-output", help="Optional path to write progress summaries as JSON.")
    args = parser.parse_args()

    summaries = summarize_progress_by_melody(load_progress_events(args.events))
    if args.summary_output:
        save_progress_summaries(args.summary_output, summaries)
    print(format_progress_report(summaries))


if __name__ == "__main__":
    main()

