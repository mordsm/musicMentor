"""Run a synthetic streaming-pitch diagnostic without a microphone."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evaluation.live_synthetic import generated_cases, evaluate_live_case


if __name__ == "__main__":
    for case in generated_cases():
        print(json.dumps(evaluate_live_case(case), sort_keys=True))
