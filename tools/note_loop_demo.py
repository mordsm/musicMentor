"""Run the note-based MusicMentor product loop against fixture melodies."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.api.models import IdentifyNotesRequest, NoteInput
from app.api.note_practice_loop import (
    NotePracticeLoopResult,
    note_practice_loop_result_to_dict,
    run_note_practice_loop,
)
from app.sources.fixtures import FixtureMelodySource


def build_request(melody_id: str, *, wrong_index: int | None = None, pitch_shift: int = 1) -> IdentifyNotesRequest:
    melodies = FixtureMelodySource().load()
    melody = next((candidate for candidate in melodies if candidate.melody_id == melody_id), None)
    if melody is None:
        raise ValueError(f"fixture melody not found: {melody_id}")

    pitches = list(melody.pitches)
    if wrong_index is not None:
        if wrong_index < 1 or wrong_index > len(pitches):
            raise ValueError("--wrong-index is 1-based and must point to an existing note")
        pitches[wrong_index - 1] += pitch_shift

    return IdentifyNotesRequest(
        query_id=f"demo:{melody_id}",
        notes=tuple(NoteInput(pitch=pitch) for pitch in pitches),
    )


def format_note_loop_result(result: NotePracticeLoopResult) -> str:
    lines = [f"status={result.status.value}"]
    if result.identify_response.matches:
        top = result.identify_response.matches[0]
        lines.append(f"top_match={top.melody_id} title={top.title} score={top.score:.4f}")
    if result.identify_response.needs_confirmation:
        options = ",".join(match.melody_id for match in result.identify_response.ambiguity_group)
        lines.append(f"confirmation_options={options}")
    lines.append(f"observations={len(result.observations)}")
    if result.practice_session is not None:
        lines.append(f"practice_session={result.practice_session.session_id} items={len(result.practice_session.items)}")
        for item in result.practice_session.items:
            recommendation = item.recommendation
            lines.append(
                f"item={item.item_id} mode={recommendation.mode.value} "
                f"target={recommendation.target} priority={recommendation.priority:.4f}"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a fixture-based MusicMentor note loop demo.")
    parser.add_argument("--melody-id", default="fixture_001", help="Fixture melody id to use as the performed query.")
    parser.add_argument("--wrong-index", type=int, help="1-based note index to shift for a demo mistake.")
    parser.add_argument("--pitch-shift", type=int, default=1, help="Semitone shift applied to --wrong-index.")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable JSON result.")
    args = parser.parse_args()

    melodies = FixtureMelodySource().load()
    result = run_note_practice_loop(
        build_request(args.melody_id, wrong_index=args.wrong_index, pitch_shift=args.pitch_shift),
        melodies=melodies,
    )
    if args.json:
        print(json.dumps(note_practice_loop_result_to_dict(result), indent=2, sort_keys=True))
    else:
        print(format_note_loop_result(result))


if __name__ == "__main__":
    main()
