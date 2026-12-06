import unittest

from app.sources.corpus_policy import corpus_expansion_policy_to_dict, evaluate_mutopia_expansion_status


def entry(entry_id: str, *, rights_status: str = "open") -> dict[str, object]:
    return {
        "entry_id": entry_id,
        "title": entry_id,
        "composer": "Traditional",
        "source_url": f"https://www.mutopiaproject.org/{entry_id}.mid",
        "cache_path": f"data/cache/{entry_id}.mid",
        "checksum_sha256": "abc",
        "status": "indexed",
        "indexed_melody_ids": [f"mutopia:{entry_id}:cached.mid"],
        "note_count": 12,
        "ngram_count": 9,
        "rights_status": rights_status,
        "message": None,
    }


def manifest(count: int, *, rights_status: str = "open") -> dict[str, object]:
    entries = [entry(f"entry-{index}", rights_status=rights_status) for index in range(count)]
    return {
        "source_id": "mutopia",
        "generated_at": "2026-08-12T00:00:00+00:00",
        "entry_count": count,
        "indexed_count": count,
        "entries": entries,
    }


class CorpusPolicyTest(unittest.TestCase):
    def test_policy_exports_stage_ladder(self) -> None:
        payload = corpus_expansion_policy_to_dict()

        self.assertEqual(payload["source_id"], "mutopia")
        self.assertEqual(payload["stages"][0]["stage_id"], "pilot_6")
        self.assertEqual(payload["stages"][1]["target_entries"], 25)

    def test_six_entry_manifest_is_pilot_stage(self) -> None:
        status = evaluate_mutopia_expansion_status(manifest(6), top5_accuracy=1.0)

        self.assertEqual(status.current_stage.stage_id, "pilot_6")
        self.assertEqual(status.next_stage.stage_id, "reviewed_25")
        self.assertTrue(status.ready_for_next_stage)

    def test_missing_top5_accuracy_blocks_expansion(self) -> None:
        status = evaluate_mutopia_expansion_status(manifest(6))

        self.assertFalse(status.ready_for_next_stage)
        self.assertIn("top5_accuracy not provided for expansion gate", status.blockers)

    def test_rights_status_blocks_expansion(self) -> None:
        status = evaluate_mutopia_expansion_status(manifest(6, rights_status="review_required"), top5_accuracy=1.0)

        self.assertFalse(status.ready_for_next_stage)
        self.assertIn("rights_status not open: entry-0", status.blockers)

    def test_larger_manifest_maps_to_reviewed_stage(self) -> None:
        status = evaluate_mutopia_expansion_status(manifest(25), top5_accuracy=1.0)

        self.assertEqual(status.current_stage.stage_id, "reviewed_25")
        self.assertEqual(status.next_stage.stage_id, "reviewed_100")


if __name__ == "__main__":
    unittest.main()
