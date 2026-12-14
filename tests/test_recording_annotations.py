import json
import pytest
from app.evaluation.recording_calibration import load_annotations


def test_annotation_validation_and_order(tmp_path):
    path = tmp_path / "notes.json"
    path.write_text(json.dumps([{"pitch": 60, "start_time": .1}, {"pitch": 62, "start_time": .5}]))
    assert [n.pitch for n in load_annotations(path)] == [60, 62]
    for invalid in ([], [{"pitch": 60, "start_time": -1}], [{"pitch": 128, "start_time": 0}],
                    [{"pitch": 60, "start_time": 1}, {"pitch": 61, "start_time": 0}]):
        path.write_text(json.dumps(invalid))
        with pytest.raises(ValueError):
            load_annotations(path)
