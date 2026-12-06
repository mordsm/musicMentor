import tempfile
import unittest
from pathlib import Path

from app.melody.models import Melody
from app.sources.directory import (
    directory_ingestion_result_to_dict,
    discover_score_files,
    load_melody_directory,
    source_type_for_path,
)


class FakeFileAdapter:
    def __init__(self, source: str) -> None:
        self.source = source

    def load_from_file(self, path: str) -> list[Melody]:
        return [
            Melody.from_pitches(
                melody_id=f"{self.source}:{Path(path).stem}",
                title=Path(path).stem,
                pitches=(60, 62, 64),
                source=self.source,
                metadata={"path": path},
            )
        ]


class FailingFileAdapter:
    def load_from_file(self, path: str) -> list[Melody]:
        raise ValueError("cannot parse test file")


class DirectoryIngestionTest(unittest.TestCase):
    def test_source_type_for_path_detects_supported_extensions(self) -> None:
        self.assertEqual(source_type_for_path("song.mid"), "midi")
        self.assertEqual(source_type_for_path("song.midi"), "midi")
        self.assertEqual(source_type_for_path("song.musicxml"), "musicxml")
        self.assertEqual(source_type_for_path("song.xml"), "musicxml")
        self.assertEqual(source_type_for_path("song.mxl"), "musicxml")

    def test_discover_score_files_finds_supported_files_recursively(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            (root / "a.mid").write_text("", encoding="utf-8")
            (nested / "b.musicxml").write_text("", encoding="utf-8")
            (root / "ignore.txt").write_text("", encoding="utf-8")

            files = discover_score_files(root)

        self.assertEqual([path.name for path in files], ["a.mid", "b.musicxml"])

    def test_load_melody_directory_uses_file_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.mid").write_text("", encoding="utf-8")
            (root / "b.musicxml").write_text("", encoding="utf-8")

            result = load_melody_directory(
                root,
                midi_adapter=FakeFileAdapter("midi"),
                musicxml_adapter=FakeFileAdapter("musicxml"),
            )

        self.assertEqual(result.scanned_file_count, 2)
        self.assertEqual(result.loaded_file_count, 2)
        self.assertEqual(result.melody_count, 2)
        self.assertEqual(tuple(melody.source for melody in result.melodies), ("midi", "musicxml"))
        self.assertEqual(result.errors, ())

    def test_load_melody_directory_collects_file_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bad.musicxml").write_text("", encoding="utf-8")

            result = load_melody_directory(
                root,
                midi_adapter=FakeFileAdapter("midi"),
                musicxml_adapter=FailingFileAdapter(),
            )

        self.assertEqual(result.loaded_file_count, 0)
        self.assertEqual(result.melody_count, 0)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0].source_type, "musicxml")

    def test_directory_ingestion_result_exports_json_shape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.mid").write_text("", encoding="utf-8")
            result = load_melody_directory(root, midi_adapter=FakeFileAdapter("midi"))

        payload = directory_ingestion_result_to_dict(result)

        self.assertEqual(payload["scanned_file_count"], 1)
        self.assertEqual(payload["melody_count"], 1)
        self.assertEqual(payload["melodies"][0]["source"], "midi")


if __name__ == "__main__":
    unittest.main()
