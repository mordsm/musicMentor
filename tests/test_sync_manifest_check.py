import unittest

from app.sources.sync_manifest import check_corpus_sync_manifest_record, diff_corpus_sync_manifest_records


def manifest_with_entries(*entries: dict[str, object]) -> dict[str, object]:
    return {
        "source_id": "mutopia",
        "generated_at": "2026-08-12T00:00:00+00:00",
        "entry_count": len(entries),
        "indexed_count": len([entry for entry in entries if entry.get("status") == "indexed"]),
        "entries": list(entries),
    }


def entry(
    entry_id: str,
    *,
    checksum: str = "abc",
    status: str = "indexed",
    cache_path: str = "data/cache/example.mid",
) -> dict[str, object]:
    return {
        "entry_id": entry_id,
        "title": entry_id,
        "composer": "Traditional",
        "source_url": f"https://www.mutopiaproject.org/{entry_id}.mid",
        "cache_path": cache_path,
        "checksum_sha256": checksum,
        "status": status,
        "indexed_melody_ids": [f"mutopia:{entry_id}:example.mid"],
        "note_count": 8,
        "ngram_count": 5,
        "rights_status": "open",
        "message": None,
    }


class SyncManifestCheckTest(unittest.TestCase):
    def test_manifest_check_accepts_indexed_entry_without_cache_verification(self) -> None:
        check = check_corpus_sync_manifest_record(manifest_with_entries(entry("amazing-mutopia")))

        self.assertTrue(check.ok)
        self.assertEqual(check.as_lines(), ("manifest_ok=true",))

    def test_manifest_check_reports_missing_cache_file_when_verifying_cache(self) -> None:
        check = check_corpus_sync_manifest_record(
            manifest_with_entries(entry("amazing-mutopia")),
            verify_cache=True,
        )

        self.assertFalse(check.ok)
        self.assertEqual(check.issues[0].code, "missing_cache_file")

    def test_manifest_check_reports_unindexed_and_missing_checksum(self) -> None:
        check = check_corpus_sync_manifest_record(
            manifest_with_entries(entry("amazing-mutopia", checksum="", status="not_indexed", cache_path=""))
        )

        codes = {issue.code for issue in check.issues}
        self.assertEqual(codes, {"entry_not_indexed", "missing_cache_path", "missing_checksum"})

    def test_manifest_diff_reports_added_and_removed_entries(self) -> None:
        before = manifest_with_entries(entry("old-entry"))
        after = manifest_with_entries(entry("new-entry"))

        diff = diff_corpus_sync_manifest_records(before, after)

        self.assertTrue(diff.changed)
        self.assertEqual([change.code for change in diff.changes], ["entry_added", "entry_removed"])

    def test_manifest_diff_reports_checksum_and_status_changes(self) -> None:
        before = manifest_with_entries(entry("amazing-mutopia", checksum="abc", status="indexed"))
        after = manifest_with_entries(entry("amazing-mutopia", checksum="def", status="indexed_missing_cache"))

        diff = diff_corpus_sync_manifest_records(before, after)

        changes = {(change.code, change.before, change.after) for change in diff.changes}
        self.assertIn(("checksum_changed", "abc", "def"), changes)
        self.assertIn(("status_changed", "indexed", "indexed_missing_cache"), changes)


if __name__ == "__main__":
    unittest.main()
