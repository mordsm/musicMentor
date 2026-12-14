"""Unit and golden-fixture tests for PieceV1 content layer (Phase B)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from app.content import (
    ContentValidationError,
    hebrew_name_from_spelling,
    load_default_piece,
    parse_spelling_to_midi,
    piece_to_melody,
    piece_to_ui_payload,
    spelling_to_vexflow,
    validate_piece_payload,
)
from app.playback import render_demonstration

GOLDEN_FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "mary_had_a_little_lamb_golden.json"


def _minimal_valid_piece() -> dict:
    return {
        "schema_version": 1,
        "id": "demo_c4",
        "revision": 1,
        "title_he": "תרגיל דו",
        "source": "original exercise",
        "license": "project-owned",
        "tempo_bpm": 60,
        "meter": [4, 4],
        "clef": "treble",
        "hand": "right",
        "events": [
            {"kind": "note", "pitch": 60, "spelling": "C4", "onset_beats": 0, "duration_beats": 2, "fingering": 1},
            {"kind": "rest", "onset_beats": 2, "duration_beats": 2},
        ],
        "phrases": [{"id": "p1", "start_beat": 0, "end_beat": 4}],
    }


def test_spelling_to_midi_handles_enharmonics_and_octaves() -> None:
    assert parse_spelling_to_midi("C4") == 60
    assert parse_spelling_to_midi("B#3") == 60
    assert parse_spelling_to_midi("Dbb4") == 60
    assert parse_spelling_to_midi("Cb4") == 59
    assert parse_spelling_to_midi("C#4") == 61
    assert parse_spelling_to_midi("Db4") == 61
    assert parse_spelling_to_midi("C-1") == 0
    assert parse_spelling_to_midi("G9") == 127

    with pytest.raises(ValueError, match="outside valid range"):
        parse_spelling_to_midi("G#9")
    with pytest.raises(ValueError, match="invalid pitch spelling"):
        parse_spelling_to_midi("H4")


def test_hebrew_and_vexflow_preserve_musical_spelling() -> None:
    assert hebrew_name_from_spelling("C4") == "דו 4"
    assert hebrew_name_from_spelling("B#3") == "סי דיאז 3"
    assert hebrew_name_from_spelling("Bb3") == "סי במול 3"
    assert spelling_to_vexflow("B#3") == ("b#/3", "#")
    assert spelling_to_vexflow("Bb3") == ("bb/3", "b")
    assert spelling_to_vexflow("C4") == ("c/4", None)


def test_valid_piece_accepts_enharmonic_b_sharp_3_for_midi_60() -> None:
    payload = _minimal_valid_piece()
    payload["events"][0]["spelling"] = "B#3"
    payload["events"][0]["pitch"] = 60
    piece = validate_piece_payload(payload)
    assert piece.note_events[0].spelling == "B#3"
    assert piece.note_events[0].pitch == 60


def test_rejects_pitch_spelling_mismatch() -> None:
    payload = _minimal_valid_piece()
    payload["events"][0]["spelling"] = "D4"
    payload["events"][0]["pitch"] = 60
    with pytest.raises(ContentValidationError, match="pitch/spelling mismatch"):
        validate_piece_payload(payload)


def test_rejects_midi_out_of_range_and_boolean_pitch() -> None:
    payload = _minimal_valid_piece()
    payload["events"][0]["pitch"] = 128
    with pytest.raises(ContentValidationError, match="0..127"):
        validate_piece_payload(payload)

    payload_bool = _minimal_valid_piece()
    payload_bool["events"][0]["pitch"] = True
    with pytest.raises(ContentValidationError, match="0..127"):
        validate_piece_payload(payload_bool)


def test_rejects_unsupported_meter_pickup_overlap_gap_and_barline_crossing() -> None:
    # Unsupported meter
    p_meter = _minimal_valid_piece()
    p_meter["meter"] = [3, 4]
    with pytest.raises(ContentValidationError, match="only supports \\[4, 4\\]"):
        validate_piece_payload(p_meter)

    # Pickup measure (first onset != 0)
    p_pickup = _minimal_valid_piece()
    p_pickup["events"][0]["onset_beats"] = 1
    p_pickup["events"][1]["onset_beats"] = 3
    p_pickup["events"][1]["duration_beats"] = 1
    with pytest.raises(ContentValidationError, match="onset_beats=0"):
        validate_piece_payload(p_pickup)

    # Overlap
    p_overlap = _minimal_valid_piece()
    p_overlap["events"][1]["onset_beats"] = 1.5
    with pytest.raises(ContentValidationError, match="overlaps"):
        validate_piece_payload(p_overlap)

    # Gap without explicit rest
    p_gap = _minimal_valid_piece()
    p_gap["events"][0]["duration_beats"] = 1
    with pytest.raises(ContentValidationError, match="uncovered gap"):
        validate_piece_payload(p_gap)

    # Incomplete bar
    p_short = _minimal_valid_piece()
    p_short["events"][1]["duration_beats"] = 1
    with pytest.raises(ContentValidationError, match="complete 4/4 bars"):
        validate_piece_payload(p_short)

    # Barline crossing (ties unsupported in V1)
    p_cross = _minimal_valid_piece()
    p_cross["events"] = [
        {"kind": "note", "pitch": 60, "spelling": "C4", "onset_beats": 0, "duration_beats": 3},
        {"kind": "note", "pitch": 62, "spelling": "D4", "onset_beats": 3, "duration_beats": 2},
        {"kind": "rest", "onset_beats": 5, "duration_beats": 3},
    ]
    p_cross["phrases"] = [{"id": "p1", "start_beat": 0, "end_beat": 8}]
    with pytest.raises(ContentValidationError, match="crosses barline"):
        validate_piece_payload(p_cross)


def test_rejects_invalid_phrase_boundaries_and_unsupported_v1_fields() -> None:
    # Phrase slicing mid-note
    p_slice = _minimal_valid_piece()
    p_slice["phrases"] = [{"id": "p1", "start_beat": 0, "end_beat": 1}]
    with pytest.raises(ContentValidationError, match="event boundaries"):
        validate_piece_payload(p_slice)

    # Unsupported top-level V1 feature
    p_poly = _minimal_valid_piece()
    p_poly["polyphony"] = True
    with pytest.raises(ContentValidationError, match="unsupported V1 feature"):
        validate_piece_payload(p_poly)

    # Unsupported event-level tie
    p_tie = _minimal_valid_piece()
    p_tie["events"][0]["tie"] = True
    with pytest.raises(ContentValidationError, match="unsupported V1 field"):
        validate_piece_payload(p_tie)


def test_mary_had_a_little_lamb_matches_independent_golden_fixture() -> None:
    golden = json.loads(GOLDEN_FIXTURE_PATH.read_text(encoding="utf-8"))
    piece = load_default_piece()

    assert piece.schema_version == 1
    assert piece.meter == tuple(golden["meter"])
    assert piece.clef == golden["clef"]
    assert piece.hand == golden["hand"]
    assert piece.bar_count == golden["bar_count"]
    assert piece.total_beats == golden["total_beats"]
    assert "public domain" in piece.source.lower()
    assert "CC0" in piece.license or "project-owned" in piece.license

    notes = piece.note_events
    assert [n.spelling for n in notes] == golden["expected_spellings"]
    assert [n.pitch for n in notes] == golden["expected_midi_pitches"]
    assert [n.duration_beats for n in notes] == golden["expected_durations_beats"]

    ui_payload = piece_to_ui_payload(piece)
    assert [len(bar["events"]) for bar in ui_payload["bars"]] == golden["expected_bars_note_counts"]

    # Verify phrase ranges and single-source projection consistency
    for expected_phrase in golden["expected_phrase_ranges"]:
        mel = piece_to_melody(piece, phrase_id=expected_phrase["id"], tempo_scale=1.0)
        assert len(mel.notes) == expected_phrase["note_count"]
        assert mel.metadata["start_beat"] == expected_phrase["start_beat"]
        assert mel.metadata["end_beat"] == expected_phrase["end_beat"]


def test_single_source_projection_slowdown_changes_tempo_not_pitch() -> None:
    piece = load_default_piece()
    normal = piece_to_melody(piece, tempo_scale=1.0)
    half_speed = piece_to_melody(piece, tempo_scale=0.5)

    assert normal.pitches == half_speed.pitches
    assert len(normal.notes) == len(piece.note_events)
    for n_norm, n_slow in zip(normal.notes, half_speed.notes, strict=True):
        assert n_slow.pitch == n_norm.pitch
        assert n_slow.start_time == pytest.approx(n_norm.start_time * 2.0, abs=1e-5)
        assert n_slow.duration == pytest.approx(n_norm.duration * 2.0, abs=1e-5)

    # Also verify compatibility with existing Python playback renderer
    audio = render_demonstration(normal.notes, tempo_scale=1.0, sample_rate=22050)
    assert len(audio) > 0


def test_ui_payload_preserves_rests_and_single_source_timing() -> None:
    piece = validate_piece_payload(copy.deepcopy(_minimal_valid_piece()))
    payload = piece_to_ui_payload(piece)
    assert payload["bar_count"] == 1
    assert payload["events"][0]["kind"] == "note"
    assert payload["events"][0]["vexflow_key"] == "c/4"
    assert payload["events"][0]["vexflow_duration"] == "h"
    assert payload["events"][0]["is_middle_c"] is True
    assert payload["events"][1]["kind"] == "rest"
    assert payload["events"][1]["vexflow_duration"] == "hr"
