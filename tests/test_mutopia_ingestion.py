import unittest
from datetime import UTC, datetime

from app.melody.models import Melody
from app.sources.index import build_local_melody_index
from app.sources.mutopia import (
    MUTOPIA_ALLOWLIST,
    get_mutopia_allowlist_entry,
    ingest_mutopia_allowlist,
    mutopia_allowlist_to_dict,
)
from app.sources.sync_manifest import build_mutopia_sync_manifest


class FakeRemoteAdapter:
    def load_from_url(self, url: str) -> list[Melody]:
        return [
            Melody.from_pitches(
                melody_id="cached.mid",
                title="cached",
                pitches=(60, 62, 64, 65),
                source="midi",
                metadata={"source_path": "data/cache/cached.mid"},
            )
        ]


class MutopiaIngestionTest(unittest.TestCase):
    def test_allowlist_contains_amazing_grace_entry(self) -> None:
        entry = get_mutopia_allowlist_entry("amazing-mutopia")

        self.assertEqual(entry.title, "Amazing Grace")
        self.assertIn("mutopiaproject.org", entry.midi_url)
        self.assertEqual(entry.collection, "Traditional/amazing-mutopia")

    def test_unknown_allowlist_entry_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            get_mutopia_allowlist_entry("missing")

    def test_pilot_allowlist_contains_multiple_mutopia_midi_entries(self) -> None:
        self.assertGreaterEqual(len(MUTOPIA_ALLOWLIST), 47)
        for entry in MUTOPIA_ALLOWLIST:
            self.assertTrue(entry.midi_url.startswith("https://www.mutopiaproject.org/"))
            self.assertTrue(entry.midi_url.endswith(".mid"))
            self.assertTrue(entry.collection)
            self.assertIn("Mutopia Project", entry.attribution)

    def test_mutopia_ingestion_attaches_open_network_metadata(self) -> None:
        melodies = ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter())

        self.assertEqual(len(melodies), 1)
        self.assertTrue(melodies[0].melody_id.startswith("mutopia:amazing-mutopia"))
        self.assertEqual(melodies[0].source, "mutopia")
        self.assertEqual(melodies[0].metadata["source_metadata"]["source_type"], "network")
        self.assertEqual(melodies[0].metadata["source_metadata"]["rights_status"], "open")
        self.assertIn("mutopiaproject.org", melodies[0].metadata["source_metadata"]["source_url"])

    def test_mutopia_ingestion_can_build_local_index(self) -> None:
        melodies = ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter())
        index = build_local_melody_index(melodies)

        self.assertEqual(index.melody_count, 1)
        self.assertEqual(index.entries[0].source_metadata.rights_status, "open")
        self.assertEqual(index.entries[0].source_metadata.source_name, "Mutopia Project")

    def test_mutopia_allowlist_exports_json_shape(self) -> None:
        payload = mutopia_allowlist_to_dict()

        self.assertEqual(payload["source"]["source_id"], "mutopia")
        self.assertEqual(payload["entries"][0]["entry_id"], "amazing-mutopia")

    def test_mutopia_sync_manifest_tracks_indexed_allowlist_entry(self) -> None:
        entry = get_mutopia_allowlist_entry("amazing-mutopia")
        melodies = ingest_mutopia_allowlist(("amazing-mutopia",), adapter=FakeRemoteAdapter())
        index = build_local_melody_index(melodies)

        manifest = build_mutopia_sync_manifest(
            (entry,),
            index,
            generated_at=datetime(2026, 8, 12, tzinfo=UTC),
        )
        payload = manifest.to_dict()

        self.assertEqual(payload["source_id"], "mutopia")
        self.assertEqual(payload["entry_count"], 1)
        self.assertEqual(payload["indexed_count"], 0)
        self.assertEqual(payload["entries"][0]["entry_id"], "amazing-mutopia")
        self.assertEqual(payload["entries"][0]["status"], "indexed_missing_cache")
        self.assertEqual(payload["entries"][0]["rights_status"], "open")
        self.assertEqual(payload["entries"][0]["note_count"], 4)
        self.assertEqual(payload["entries"][0]["cache_path"], "data/cache/cached.mid")


if __name__ == "__main__":
    unittest.main()
