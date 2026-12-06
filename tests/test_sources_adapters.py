import importlib.util
import tempfile
import unittest
from pathlib import Path


class SourceAdaptersTest(unittest.TestCase):
    def test_midi_adapter_import_or_skip(self) -> None:
        if importlib.util.find_spec("mido") is None:
            self.skipTest("mido is not installed")
        from app.sources.midi_adapter import MidiSourceAdapter

        adapter = MidiSourceAdapter()
        self.assertTrue(hasattr(adapter, "load_from_file"))

    def test_musicxml_adapter_import_or_skip(self) -> None:
        if importlib.util.find_spec("music21") is None:
            self.skipTest("music21 is not installed")
        from app.sources.musicxml_adapter import MusicXMLSourceAdapter

        adapter = MusicXMLSourceAdapter()
        self.assertTrue(hasattr(adapter, "load_from_file"))

    def test_musicxml_sample_fixture_loads_or_skip(self) -> None:
        if importlib.util.find_spec("music21") is None:
            self.skipTest("music21 is not installed")
        from app.sources.musicxml_adapter import MusicXMLSourceAdapter
        from app.sources.quality import has_quality_errors, validate_melody_source

        fixture_path = Path("data/raw/musicxml/simple_scale.musicxml")
        melodies = MusicXMLSourceAdapter().load_from_file(str(fixture_path))

        self.assertEqual(len(melodies), 1)
        self.assertEqual(melodies[0].pitches, (60, 62, 64, 65))
        self.assertFalse(has_quality_errors(validate_melody_source(melodies)))

    def test_generated_midi_sample_fixture_loads_or_skip(self) -> None:
        if importlib.util.find_spec("mido") is None:
            self.skipTest("mido is not installed")
        from app.sources.midi_adapter import MidiSourceAdapter
        from app.sources.quality import has_quality_errors, validate_melody_source
        from tests.fixtures.midi import write_simple_midi

        with tempfile.TemporaryDirectory() as directory:
            fixture_path = Path(directory) / "simple_scale.mid"
            write_simple_midi(fixture_path)
            melodies = MidiSourceAdapter().load_from_file(str(fixture_path))

        self.assertEqual(len(melodies), 1)
        self.assertEqual(melodies[0].pitches, (60, 62, 64, 65))
        self.assertFalse(has_quality_errors(validate_melody_source(melodies)))


if __name__ == "__main__":
    unittest.main()
