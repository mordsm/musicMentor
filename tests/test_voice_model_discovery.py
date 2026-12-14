from app.speech.model_discovery import find_local_model


def test_discover_existing_single_snapshot_and_ignore_incomplete(tmp_path):
    root = tmp_path / "models--Systran--faster-whisper-base" / "snapshots"
    model = root / "abc"
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    assert find_local_model(tmp_path) is None
    (model / "config.json").write_text("{}")
    assert find_local_model(tmp_path) == model
    second = root / "def"
    second.mkdir()
    (second / "model.bin").write_bytes(b"x")
    (second / "config.json").write_text("{}")
    assert find_local_model(tmp_path) is None
    ref = root.parent / "refs" / "main"
    ref.parent.mkdir()
    ref.write_text("abc")
    assert find_local_model(tmp_path) == model
