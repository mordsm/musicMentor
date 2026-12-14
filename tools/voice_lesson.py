"""Experimental local Hebrew voice lesson; requires an existing local STT model."""
import argparse
import sys
from pathlib import Path
from uuid import uuid4
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.lesson.voice_lesson import VoiceLesson, LiveAttempt
from app.evaluation.live_latency import summarize_detection_delays
from app.api.exercise import evaluate_exercise, ExerciseStatus
from app.melody.models import Melody
from app.progress.attempt_history import AttemptHistory
from app.performance_input.live_microphone import run_live_capture
from app.playback import play_demonstration
from app.sources.fixtures import FixtureMelodySource
from app.speech import SpeechUnavailable
from app.speech.winrt import speak_hebrew_winrt
from app.speech.recognition import LocalHebrewSpeechInput
from app.speech.model_discovery import find_local_model
from app.speech.stop_monitor import VoiceStopMonitor


class VoiceStopRequested(Exception):
    pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="Experimental local Hebrew voice lesson")
    parser.add_argument("--model", help="Existing local faster-whisper model directory; defaults to cached base model")
    parser.add_argument("--manual-commands", action="store_true", help="Use typed answers and commands")
    parser.add_argument("--voice-stop", action="store_true", help="Experimentally monitor for a spoken stop during music")
    parser.add_argument("--device", type=int)
    parser.add_argument("--output-device", type=int)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--feedback-mode", choices=("immediate", "segment"), default="segment",
                        help="Stop for a detected mismatch or review the complete timed segment")
    parser.add_argument("--allow-unverified-live", action="store_true",
                        help="Opt in to experimental immediate feedback before real-device calibration")
    parser.add_argument("--history", help="Opt-in SQLite attempt history; no audio is stored")
    parser.add_argument("--melody-id", default="fixture_001")
    args = parser.parse_args(argv)
    if not 0 < args.seconds <= 28:
        parser.error("--seconds must be greater than 0 and at most 28")
    if args.feedback_mode == "immediate" and not args.allow_unverified_live:
        parser.error("immediate mode requires --allow-unverified-live until real-device calibration")
    if args.voice_stop and args.manual_commands:
        parser.error("--voice-stop requires local speech recognition")
    reference = next((m for m in FixtureMelodySource().load() if m.melody_id == args.melody_id), None)
    if reference is None:
        parser.error("unknown exercise")
    recognizer = None
    if not args.manual_commands:
        model_path = args.model or find_local_model()
        if model_path is None:
            print("No local speech model found; provide --model or use --manual-commands.", file=sys.stderr)
            return 1
        try:
            recognizer = LocalHebrewSpeechInput(model_path, device=args.device)
        except Exception as exc:
            print(f"Speech input unavailable: {exc}. Use --manual-commands for typed control.", file=sys.stderr)
            return 1
    speech_available = True
    def say(text):
        nonlocal speech_available
        print(text, flush=True)
        if speech_available:
            try:
                speak_hebrew_winrt(text, device=args.output_device)
            except SpeechUnavailable as exc:
                print(f"Spoken output unavailable; text remains available: {exc}", file=sys.stderr)
                speech_available = False
    def listen():
        if recognizer is None:
            return input("Type command or answer: ")
        print("Listening for speech for four seconds; press Ctrl+C to stop.", flush=True)
        try:
            text = recognizer.listen()
            print(f"Recognized: {text}", flush=True)
            return text
        except Exception as exc:
            print(f"Speech recognition unavailable: {exc}", file=sys.stderr)
            return input("Type command or answer: ")
    def capture(coach):
        notes, correction, detection_times = [], [], []
        def on_note(note, now):
            notes.append(note)
            detection_times.append(now)
            if args.feedback_mode == "segment":
                return False
            feedback = coach.observe(note, now)
            if coach.uncertain:
                return True
            if feedback is not None:
                correction.append(feedback)
                print(f"Live mismatch at {now:.3f}s: expected {feedback.expected}, detected {feedback.played} (unvalidated)", flush=True)
                return True
            return False
        monitor = VoiceStopMonitor(recognizer) if args.voice_stop else None
        if monitor is not None:
            monitor.start()
        try:
            elapsed = run_live_capture(str(uuid4()), on_note, seconds=args.seconds, device=args.device,
                                       on_audio=monitor.feed if monitor else None,
                                       stop_event=monitor.stop_requested if monitor else None)
        finally:
            if monitor is not None:
                monitor.close()
        if monitor is not None:
            if monitor.failure is not None or monitor.dropped:
                print("Voice-stop monitoring was incomplete; use Ctrl+C to stop.", file=sys.stderr)
            if monitor.stop_requested.is_set():
                raise VoiceStopRequested()
        timing = summarize_detection_delays(notes, detection_times)
        print(f"Finalized note timing (experimental): {timing}", flush=True)
        performed = Melody.from_notes(str(uuid4()), "live attempt", tuple(notes))
        result = evaluate_exercise(coach.reference, performed, minimum_confidence=coach.min_confidence) if args.feedback_mode == "segment" else None
        if args.history and notes and not correction and not coach.uncertain:
            if result is None:
                result = evaluate_exercise(coach.reference, performed, minimum_confidence=coach.min_confidence)
            if result.status == ExerciseStatus.READY:
                history = AttemptHistory(args.history)
                try:
                    history.record(performed.melody_id, coach.reference.melody_id, "microphone_live", result)
                finally:
                    history.close()
        return LiveAttempt(tuple(notes), correction[0] if correction else None, elapsed, coach.uncertain,
                           tuple(detection_times), result if args.feedback_mode == "segment" else None)
    lesson = VoiceLesson(reference, say=say, listen=listen,
                         demonstrate=lambda notes, scale: play_demonstration(notes, tempo_scale=scale, device=args.output_device),
                         capture=capture, correct=lambda: input("Type corrected answer: "))
    try:
        print("Experimental live pitch feedback is unvalidated. Use headphones to reduce echo.", flush=True)
        if not lesson.intake():
            return 0
        lesson.demonstrate(reference.notes, lesson.tempo_scale)
        while True:
            lesson.say("אפשר לומר תרגל, הדגם, לאט יותר, למה או עצור.")
            command = lesson.listen()
            if not command:
                lesson.say("לא שמעתי פקודה. אפשר לנסות שוב.")
                continue
            if command.strip().strip(".,!?;:׃…") in ("תקן", "תקן פקודה"):
                command = input("Type a corrected command: ")
            if not lesson.dispatch(command):
                break
    except (KeyboardInterrupt, EOFError):
        print("Lesson stopped.")
        return 0
    except VoiceStopRequested:
        print("Lesson stopped by voice command.")
        return 0
    except Exception as exc:
        print(f"Lesson stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
