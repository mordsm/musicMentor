import unittest

from app.melody.models import Melody
from app.sources import FixtureMelodySource
from app.sources.quality import SourceQualitySeverity, format_quality_report, has_quality_errors, validate_melody_source
from tools.source_quality_report import load_source_melodies


class SourceQualityTest(unittest.TestCase):
    def test_fixture_source_has_no_quality_errors(self) -> None:
        issues = validate_melody_source(FixtureMelodySource().load())

        self.assertFalse(has_quality_errors(issues))

    def test_duplicate_id_is_error(self) -> None:
        melody = Melody.from_pitches("dup", "Duplicate", (60, 62, 64))

        issues = validate_melody_source([melody, melody])

        self.assertTrue(any(issue.code == "duplicate_id" for issue in issues))
        self.assertTrue(has_quality_errors(issues))

    def test_pitch_out_of_range_is_error(self) -> None:
        melody = Melody.from_pitches("bad_pitch", "Bad Pitch", (60, 128, 64))

        issues = validate_melody_source([melody])

        self.assertTrue(any(issue.code == "pitch_out_of_range" for issue in issues))

    def test_duplicate_pitch_sequence_is_warning(self) -> None:
        first = Melody.from_pitches("first", "First", (60, 62, 64))
        second = Melody.from_pitches("second", "Second", (60, 62, 64))

        issues = validate_melody_source([first, second])

        duplicate_sequence = next(issue for issue in issues if issue.code == "duplicate_pitch_sequence")
        self.assertEqual(duplicate_sequence.severity, SourceQualitySeverity.WARNING)

    def test_quality_report_formats_empty_and_nonempty_reports(self) -> None:
        self.assertEqual(format_quality_report(()), "No source quality issues found.")

        melody = Melody.from_pitches("short", "", (60, 62))
        report = format_quality_report(validate_melody_source([melody]))

        self.assertIn("too_few_notes", report)
        self.assertIn("missing_title", report)

    def test_source_quality_loader_supports_fixture_source(self) -> None:
        melodies = load_source_melodies("fixture")

        self.assertEqual(len(melodies), len(FixtureMelodySource().load()))

    def test_source_quality_loader_requires_path_for_file_sources(self) -> None:
        with self.assertRaises(ValueError):
            load_source_melodies("midi")
        with self.assertRaises(ValueError):
            load_source_melodies("musicxml")

    def test_source_quality_loader_rejects_unknown_source(self) -> None:
        with self.assertRaises(ValueError):
            load_source_melodies("unknown")


if __name__ == "__main__":
    unittest.main()
