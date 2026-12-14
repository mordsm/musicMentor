from types import SimpleNamespace
from app.evaluation.onset_calibration import evaluate_case, synthetic_cases
from app.melody.models import Melody


def test_calibration_reports_variant_and_measured_results():
    seen = []
    class Fake:
        def __init__(self, config):
            seen.append(config.split_repeated_onsets)
        def transcribe_samples(self, samples, sample_rate):
            return Melody.from_notes("x", "x", ())
    result = evaluate_case(synthetic_cases(1000)[0], split=True, transcriber_factory=Fake)
    assert seen == [True] and result["detected"] == 0 and result["f1"] == 0
    assert result["seconds"] >= 0
