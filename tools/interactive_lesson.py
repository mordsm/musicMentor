"""Interactive manual Hebrew lesson with optional microphone and playback."""
import argparse
import sys
from pathlib import Path
from dataclasses import replace
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.audio.devices import list_audio_devices, format_audio_devices
from app.lesson import Lesson
from app.lesson.timed_capture import wait_for_capture
from math import isfinite
from app.lesson.commands import Command, parse_command
from app.lesson.feedback import hebrew_feedback
from app.lesson.delivery import deliver_feedback
from app.lesson.sections import select_section
from app.lesson.suggestions import suggest_section
from app.lesson.next_step import describe_next_step
from app.learning.next_step import next_step
from app.performance_input import SimulatedMidiInput
from app.performance_input.microphone import MicrophoneInput
from app.progress.attempt_history import AttemptHistory
from app.progress.attempt_summary import describe_history
from app.api.exercise import ExerciseStatus
from app.sources.fixtures import FixtureMelodySource
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber


def main(argv=None):
    parser = argparse.ArgumentParser(description="Interactive text-guided lesson")
    parser.add_argument("--list-devices", action="store_true", help="List audio devices and exit")
    parser.add_argument("--output-device", help="sounddevice output name or numeric index")
    parser.add_argument("--input", choices=("simulated", "microphone"), default="simulated")
    parser.add_argument("--melody-id", default="fixture_001")
    parser.add_argument("--device")
    parser.add_argument("--seconds", type=float, help="Automatically finish microphone capture after 0-28 seconds")
    parser.add_argument("--speak", action="store_true", help="Speak feedback using an installed Windows Hebrew voice")
    parser.add_argument("--demo-wrong-index", type=int, help="Inject one simulated error on the first attempt")
    parser.add_argument("--history", help="Opt-in SQLite history file; no audio is stored")
    args = parser.parse_args(argv)
    if args.list_devices:
        try:
            print(format_audio_devices(list_audio_devices()))
            return 0
        except Exception as exc:
            print(f"Device listing failed: {exc}", file=sys.stderr)
            return 1
    if args.seconds is not None and (args.input != "microphone" or not isfinite(args.seconds) or not 0 < args.seconds <= 28):
        parser.error("--seconds requires microphone input and a duration greater than 0 and at most 28")
    reference = next((m for m in FixtureMelodySource().load() if m.melody_id == args.melody_id), None)
    if reference is None:
        parser.error("unknown exercise")
    if args.demo_wrong_index is not None and (args.input != "simulated" or not 1 <= args.demo_wrong_index <= len(reference.notes)):
        parser.error("--demo-wrong-index requires a valid simulated note index")
    full_reference = reference
    scale = 1.0
    last_feedback = None
    suggestion = None
    paused = False
    demo_error_pending = args.demo_wrong_index is not None
    print("תרגיל:", reference.title, "| תווים:", *reference.pitches, flush=True)
    print("פקודות: תרגל, הדגם, לאט יותר, למה, עצור", flush=True)
    if args.input == "simulated":
        print("מצב סימולציה: לא מתבצעת האזנה לנגינה.")
    print("היסטוריה: הקלידו היסטוריה.")
    print("לבחירת קטע: קטע; לחזרה: תרגיל מלא.")
    print("להמלצה: מה הבא.")
    while True:
        try:
            raw_command = input("> ")
            command = parse_command(raw_command)
            if command == Command.STOP:
                print("השיעור הסתיים.")
                return 0
            if paused:
                if raw_command.strip().strip(".,!?;:׃…") == "המשך":
                    paused = False
                    print("ממשיכים בשיעור.")
                else:
                    print("השיעור מושהה. כתוב המשך או עצור.")
                continue
            if command == Command.PAUSE:
                paused = True
                print("השיעור מושהה. כתוב המשך כדי לחזור.")
                continue
            if command == Command.UNKNOWN:
                print("פקודה לא מוכרת. אפשר לכתוב תרגל, הדגם, לאט יותר, למה או עצור.")
                continue
            if command == Command.FOCUS:
                if suggestion is None:
                    print("No focused section is currently suggested.")
                    continue
                reference = select_section(reference, suggestion.first, suggestion.last)
                suggestion = None
                last_feedback = None
                print("Focused section:", reference.title, "| notes:", *reference.pitches)
                continue
            if command == Command.SECTION:
                raw = input("First and last note numbers (e.g. 2 4): ").split()
                try:
                    if len(raw) != 2:
                        raise ValueError("enter two note numbers")
                    candidate = select_section(full_reference, int(raw[0]), int(raw[1]))
                except ValueError:
                    print("Invalid section; selection unchanged.")
                    continue
                reference = candidate
                suggestion = None
                last_feedback = None
                print("Section:", reference.title, "| notes:", *reference.pitches)
                continue
            if command == Command.FULL:
                reference = full_reference
                suggestion = None
                last_feedback = None
                print("Exercise:", reference.title, "| notes:", *reference.pitches)
                continue
            if command == Command.NEXT:
                if not args.history:
                    print("Specify --history to use saved attempts.")
                else:
                    history = AttemptHistory(args.history)
                    try:
                        rows = history.list_attempts(reference.melody_id, args.input)
                    finally:
                        history.close()
                    print(describe_next_step(next_step(rows, source=args.input)))
                continue
            if command == Command.HISTORY:
                if not args.history:
                    print("Specify --history to save attempts.")
                else:
                    history = AttemptHistory(args.history)
                    try:
                        print(describe_history(history.list_attempts(reference.melody_id, args.input)))
                    finally:
                        history.close()
                continue
            if command == Command.WHY:
                print(last_feedback or "עדיין לא בוצע תרגיל; אין ניתוח להסביר.")
                continue
            if command == Command.SLOWER:
                scale = min(4.0, scale * 1.25)
                print(f"מהירות ההדגמה עודכנה (מכפיל משך {scale:.2f}).")
                continue
            if command == Command.DEMONSTRATE:
                from app.playback import play_demonstration
                output_device = int(args.output_device) if args.output_device and args.output_device.isdecimal() else args.output_device
                play_demonstration(reference.notes, tempo_scale=scale, device=output_device)
                print("ההדגמה הסתיימה.")
                continue
            session_id = str(uuid4())
            if args.input == "microphone":
                device = int(args.device) if args.device and args.device.isdecimal() else args.device
                source = MicrophoneInput(LibrosaMonophonicTranscriber(), session_id, device=device)
                print("Press Enter to start recording. Audio stays in memory.")
                input()
            else:
                notes = list(reference.notes)
                if demo_error_pending:
                    index = args.demo_wrong_index - 1
                    if index >= len(notes):
                        print("Demo error index is outside the selected section.")
                        continue
                    notes[index] = replace(notes[index], pitch=notes[index].pitch + 1)
                    demo_error_pending = False
                source = SimulatedMidiInput(tuple(notes), session_id)
            lesson = Lesson(reference, source)
            lesson.demonstrate()
            try:
                lesson.begin_practice()
                if args.input == "microphone":
                    if args.seconds is None:
                        print("Press Enter to finish.")
                        input()
                    else:
                        print(f"Recording for {args.seconds:g} seconds; Ctrl+C cancels.", flush=True)
                        wait_for_capture(args.seconds)
                result = lesson.finish_practice(session_id)
            finally:
                lesson.stop()
            last_feedback = hebrew_feedback(result)
            if args.speak:
                args.speak = deliver_feedback(last_feedback, speech=True)
            else:
                deliver_feedback(last_feedback)
            suggestion = suggest_section(result, len(reference.notes))
            if suggestion is not None:
                print(f"Suggested section: {suggestion.first}-{suggestion.last}; type מיקוד to select it.")
            if args.history and result.status == ExerciseStatus.READY:
                try:
                    history = AttemptHistory(args.history)
                    try:
                        history.record(session_id, reference.melody_id, args.input, result)
                    finally:
                        history.close()
                    print("הניסיון נשמר; ההקלטה לא נשמרה.")
                except Exception as exc:
                    print(f"Could not save attempt: {exc}", file=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            print("\nהשיעור הסתיים.")
            return 0
        except Exception as exc:
            print(f"לא ניתן להשלים את הפעולה: {exc}", file=sys.stderr)
            print("בדקו את ההתקן ונסו שוב.")


if __name__ == "__main__":
    raise SystemExit(main())
