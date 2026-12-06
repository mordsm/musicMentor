import tempfile
import unittest
from pathlib import Path

from app.melody.models import Melody
from app.sources.index import (
    build_local_melody_index,
    load_local_melody_index_record,
    ngram_key,
    pitch_fingerprint,
    save_local_melody_index,
)


class LocalMelodyIndexTest(unittest.TestCase):
    def test_build_local_melody_index_creates_entries_and_ngram_lookup(self) -> None:
        melodies = [
            Melody.from_pitches("a", "A", (60, 62, 64, 65), source="test"),
            Melody.from_pitches("b", "B", (65, 64, 62, 60), source="test"),
        ]

        index = build_local_melody_index(melodies)

        self.assertEqual(index.melody_count, 2)
        self.assertEqual(index.entries[0].pitch_fingerprint, "60-62-64-65")
        self.assertIn("a", index.melody_ids_for_ngram(melodies[0].ngrams[0]))
        self.assertEqual(index.entries[0].ngram_count, 1)

    def test_index_records_quality_issues(self) -> None:
        melodies = [
            Melody.from_pitches("dup", "A", (60, 62, 64), source="test"),
            Melody.from_pitches("dup", "B", (65, 67, 69), source="test"),
        ]

        index = build_local_melody_index(melodies)

        self.assertTrue(any(issue.code == "duplicate_id" for issue in index.quality_issues))

    def test_index_can_save_and_load_json_record(self) -> None:
        melodies = [Melody.from_pitches("a", "A", (60, 62, 64, 65), source="test")]
        index = build_local_melody_index(melodies)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "index.json"
            save_local_melody_index(path, index)
            record = load_local_melody_index_record(path)

        self.assertEqual(record["melody_count"], 1)
        self.assertEqual(record["entries"][0]["melody_id"], "a")

    def test_pitch_and_ngram_keys_are_stable(self) -> None:
        melody = Melody.from_pitches("a", "A", (60, 62, 64, 65), source="test")

        self.assertEqual(pitch_fingerprint(melody), "60-62-64-65")
        self.assertEqual(ngram_key(melody.ngrams[0]), "2,2,1")


if __name__ == "__main__":
    unittest.main()
