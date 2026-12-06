import unittest

from app.melody.models import Melody
from app.sources.index import build_local_melody_index
from app.sources.metadata import attach_source_metadata, normalize_source_metadata, rights_status_from_license


class SourceMetadataTest(unittest.TestCase):
    def test_rights_status_from_license(self) -> None:
        self.assertEqual(rights_status_from_license("Public Domain"), "open")
        self.assertEqual(rights_status_from_license("CC-BY 4.0"), "open")
        self.assertEqual(rights_status_from_license("unknown commercial source"), "review_required")
        self.assertEqual(rights_status_from_license(None), "unknown")

    def test_normalize_source_metadata_uses_melody_and_metadata_fields(self) -> None:
        melody = Melody.from_pitches(
            "m1",
            "Etude",
            (60, 62, 64),
            composer="Composer",
            source="musicxml",
            metadata={
                "source_url": "https://example.test/score",
                "license": "CC0",
                "collection": "test-set",
                "attribution": "Example Archive",
            },
        )

        metadata = normalize_source_metadata(melody, source_path="scores/etude.musicxml")

        self.assertEqual(metadata.source_type, "musicxml")
        self.assertEqual(metadata.source_path, "scores/etude.musicxml")
        self.assertEqual(metadata.source_url, "https://example.test/score")
        self.assertEqual(metadata.collection, "test-set")
        self.assertEqual(metadata.composer, "Composer")
        self.assertEqual(metadata.work_title, "Etude")
        self.assertEqual(metadata.rights_status, "open")

    def test_attach_source_metadata_preserves_melody_and_adds_metadata(self) -> None:
        melody = Melody.from_pitches("m1", "Etude", (60, 62, 64), source="musicxml")
        source_metadata = normalize_source_metadata(melody, license="Public Domain")

        updated = attach_source_metadata(melody, source_metadata)

        self.assertEqual(updated.pitches, melody.pitches)
        self.assertEqual(updated.metadata["source_metadata"]["rights_status"], "open")

    def test_local_index_includes_normalized_source_metadata(self) -> None:
        melody = Melody.from_pitches(
            "m1",
            "Etude",
            (60, 62, 64, 65),
            source="musicxml",
            metadata={"license": "CC-BY 4.0", "source_path": "scores/etude.musicxml"},
        )

        index = build_local_melody_index([melody])
        payload = index.to_dict()

        self.assertEqual(payload["entries"][0]["source_metadata"]["rights_status"], "open")
        self.assertEqual(payload["entries"][0]["source_metadata"]["source_path"], "scores/etude.musicxml")


if __name__ == "__main__":
    unittest.main()
