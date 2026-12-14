"""Compare an audio file with manually annotated pitch/onset ground truth."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evaluation.recording_calibration import evaluate_recording, load_annotations


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate a local recording; no audio is copied or uploaded.")
    parser.add_argument("audio")
    parser.add_argument("annotations", help="JSON list of pitch and start_time records")
    parser.add_argument("--split", action="store_true", help="Use experimental onset splitting")
    parser.add_argument("--tolerance", type=float, default=.15, help="Onset tolerance in seconds")
    args = parser.parse_args(argv)
    try:
        report = evaluate_recording(args.audio, load_annotations(args.annotations), split=args.split, tolerance=args.tolerance)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
