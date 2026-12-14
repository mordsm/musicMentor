import pytest
from app.evaluation.live_latency import summarize_detection_delays
from app.melody.models import NoteEvent


def test_delays_are_measured_after_final_note_end():
    notes = [NoteEvent(60, 1, .5), NoteEvent(62, 2, .5)]
    metrics = summarize_detection_delays(notes, [1.6, 2.8])
    assert metrics["count"] == 2
    assert metrics["p50_seconds"] == pytest.approx(.2)
    assert metrics["p95_seconds"] == pytest.approx(.29)
    assert summarize_detection_delays([], [])["p50_seconds"] is None
    with pytest.raises(ValueError):
        summarize_detection_delays(notes, [1.4, 2.8])
