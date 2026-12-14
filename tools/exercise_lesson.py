"""Run a selected exercise locally with a simulated or microphone input."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.exercise import ExerciseStatus
from app.audio.devices import list_audio_devices, format_audio_devices
from app.lesson import Lesson
from app.lesson.timed_capture import wait_for_capture
from math import isfinite
from app.performance_input import SimulatedMidiInput
from app.performance_input.microphone import MicrophoneInput
from app.progress.attempt_history import AttemptHistory
from app.sources.fixtures import FixtureMelodySource
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run one selected exercise locally.")
    parser.add_argument("--list-devices", action="store_true", help="List audio devices and exit")
    parser.add_argument("--melody-id", default="fixture_001")
    parser.add_argument("--input", choices=("simulated", "microphone"), default="simulated")
    parser.add_argument("--wrong-index", type=int, help="1-based simulated note to alter")
    parser.add_argument("--seconds", type=float, help="Automatically finish microphone capture after 0-28 seconds")
    parser.add_argument("--device", help="sounddevice input device name or numeric index")
    parser.add_argument("--demonstrate", action="store_true", help="Play target notes before capture")
    parser.add_argument("--tempo-scale", type=float, default=1.0, help="Duration multiplier for the demonstration")
    parser.add_argument("--output-device", help="sounddevice output device name or numeric index")
    parser.add_argument("--history", help="Opt-in SQLite history file; no audio is stored")
    args = parser.parse_args(argv)
    if args.list_devices:
        try:
            print(format_audio_devices(list_audio_devices()))
            return 0
        except Exception as exc:
            print(f"Device listing failed: {exc}", file=sys.stderr)
            return 1
    reference = next((m for m in FixtureMelodySource().load() if m.melody_id == args.melody_id), None)
    if reference is None:
        parser.error("unknown exercise")
    if args.wrong_index is not None and (args.input != "simulated" or not 1 <= args.wrong_index <= len(reference.notes)):
        parser.error("--wrong-index requires simulated input and a valid 1-based index")
    if args.seconds is not None and (args.input != "microphone" or not isfinite(args.seconds) or not 0 < args.seconds <= 28):
        parser.error("--seconds requires microphone input and a duration greater than 0 and at most 28")
    session_id = str(uuid4())
    if args.input == "simulated":
        notes = list(reference.notes)
        if args.wrong_index is not None:
            index = args.wrong_index - 1
            notes[index] = replace(notes[index], pitch=notes[index].pitch + 1)
        source = SimulatedMidiInput(tuple(notes), session_id)
    else:
        device = int(args.device) if args.device and args.device.isdecimal() else args.device
        source = MicrophoneInput(LibrosaMonophonicTranscriber(), session_id, device=device)

    lesson = Lesson(reference, source)
    lesson.demonstrate()
    print(f"Exercise: {reference.title}")
    print("Target MIDI notes:", " ".join(str(n.pitch) for n in reference.notes))
    if args.demonstrate:
        output_device = int(args.output_device) if args.output_device and args.output_device.isdecimal() else args.output_device
        try:
            from app.playback import play_demonstration
            play_demonstration(reference.notes, tempo_scale=args.tempo_scale, device=output_device)
        except Exception as exc:
            lesson.stop()
            print(f"Playback error: {exc}", file=sys.stderr)
            return 1
    if args.input == "microphone":
        print("Recording begins after Enter; play one note at a time.")
    try:
        if args.input == "microphone":
            input()
        lesson.begin_practice()
        if args.input == "microphone":
            if args.seconds is None:
                print("Press Enter to finish.")
                input()
            else:
                print(f"Recording for {args.seconds:g} seconds; Ctrl+C cancels.", flush=True)
                wait_for_capture(args.seconds)
        result = lesson.finish_practice(session_id)
    except (EOFError, KeyboardInterrupt):
        lesson.stop()
        print("Attempt cancelled.", file=sys.stderr)
        return 130
    except Exception as exc:
        lesson.stop()
        print(f"Input error: {exc}", file=sys.stderr)
        return 1
    lesson.stop()
    if result.status == ExerciseStatus.RETRY:
        print(f"Try again: {result.reason}")
        return 1
    alignment = result.alignment
    if args.history:
        try:
            history = AttemptHistory(args.history)
            try:
                history.record(session_id, reference.melody_id, args.input, result)
                count = len(history.list_attempts(reference.melody_id, args.input))
            finally:
                history.close()
            print(f"Saved attempt; {count} attempts for this exercise and input type.")
        except Exception as exc:
            print(f"Could not save attempt: {exc}", file=sys.stderr)
            return 1
    print(f"Correct: {alignment.correct_count}; wrong: {alignment.wrong_count}; missing: {alignment.missing_count}; extra: {alignment.extra_count}")
    for event in alignment.events:
        if event.event_type.value == "wrong":
            print(f"Note {event.reference_index + 1}: played {event.performed_note.pitch}, expected {event.reference_note.pitch}")
    if result.practice_session:
        for item in result.practice_session.items:
            print(item.recommendation.instruction)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
