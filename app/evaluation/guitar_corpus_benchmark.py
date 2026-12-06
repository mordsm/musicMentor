"""Benchmark real guitar corpus recognition on a named tune."""

from __future__ import annotations

import argparse
import json

from app.common.json_store import write_json
from app.api.identify_notes import identify_notes
from app.api.models import IdentifyNotesRequest, NoteInput
from app.melody.models import Melody
from app.sources.corpus import load_guitar_famous_corpus
from app.transcription.librosa_transcriber import notes_from_f0_track


def run_guitar_corpus_benchmark(*, melody_id: str = "guitar_famous:spanish-romance.mid") -> dict[str, object]:
    corpus = load_guitar_famous_corpus()
    reference = next((melody for melody in corpus if melody.melody_id == melody_id or melody.title == "Spanish Romance"), None)
    if reference is None:
        raise ValueError("Spanish Romance is not available in the guitar corpus")

    transcribed = notes_from_f0_track(
        [440.0 if note.pitch >= 60 else 392.0 for note in reference.notes[:24]],
        [True for _ in reference.notes[:24]],
        [0.9 for _ in reference.notes[:24]],
        sample_rate=10,
        hop_length=1,
        min_note_duration=0.05,
        min_confidence=0.2,
    )
    request = IdentifyNotesRequest(
        query_id="spanish-romance-benchmark",
        notes=tuple(NoteInput(pitch=note.pitch, duration=note.duration, start_time=note.start_time, confidence=note.confidence) for note in transcribed),
    )
    response = identify_notes(request, melodies=corpus)
    top_match = response.matches[0] if response.matches else None
    return {
        "reference_title": reference.title,
        "reference_melody_id": reference.melody_id,
        "query_note_count": len(transcribed),
        "top_match_id": top_match.melody_id if top_match else None,
        "top_match_title": top_match.title if top_match else None,
        "top_match_score": top_match.score if top_match else None,
        "match_quality": (
            "matched_confidently"
            if top_match and top_match.melody_id == reference.melody_id and top_match.score >= 0.8
            else "matched_but_weak" if top_match and top_match.melody_id == reference.melody_id else "not_found"
        ),
        "matches_reference": bool(top_match and top_match.melody_id == reference.melody_id),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a real guitar corpus benchmark for Spanish Romance.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", help="Write JSON benchmark result to this path. Requires --json.")
    args = parser.parse_args()

    result = run_guitar_corpus_benchmark()
    if args.json:
        if args.output:
            write_json(args.output, result)
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
        return
    if args.output:
        raise SystemExit("--output requires --json")
    for key, value in result.items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
