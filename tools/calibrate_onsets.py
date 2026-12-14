"""Compare baseline and experimental repeated-note transcription on generated waveforms."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evaluation.onset_calibration import synthetic_cases, evaluate_case


def main():
    for case in synthetic_cases():
        for split in (False, True):
            print(json.dumps(evaluate_case(case, split=split), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
