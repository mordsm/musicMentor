import unittest

from app.sources.network_sources import MUTOPIA_NETWORK_SOURCE, network_source_catalog_to_dict


class NetworkSourcesTest(unittest.TestCase):
    def test_mutopia_is_selected_as_first_network_source(self) -> None:
        self.assertEqual(MUTOPIA_NETWORK_SOURCE.source_id, "mutopia")
        self.assertEqual(MUTOPIA_NETWORK_SOURCE.rights_status, "open")
        self.assertEqual(MUTOPIA_NETWORK_SOURCE.ingestion_status, "selected_for_first_network_ingestion")
        self.assertIn("mid", MUTOPIA_NETWORK_SOURCE.supported_formats)

    def test_network_source_catalog_exports_json_shape(self) -> None:
        payload = network_source_catalog_to_dict()

        self.assertEqual(payload["sources"][0]["source_id"], "mutopia")
        self.assertIn("license_summary", payload["sources"][0])


if __name__ == "__main__":
    unittest.main()
