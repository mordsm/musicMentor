from tools import evaluate_recording


def test_cli_rejects_bad_annotation_path(capsys):
    assert evaluate_recording.main(["audio.wav", "missing-notes.json"]) == 1
    assert "Evaluation failed" in capsys.readouterr().err
