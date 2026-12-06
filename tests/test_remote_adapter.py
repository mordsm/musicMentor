import importlib.util
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from app.melody.models import Melody


class RemoteAdapterTest(unittest.TestCase):
    def test_remote_adapter_delegates_and_caches(self) -> None:
        if importlib.util.find_spec("requests") is None:
            self.skipTest("requests is not installed")

        from app.sources.remote_adapter import RemoteMelodyAdapter

        class DummyResp:
            def __init__(self, content: bytes, headers=None):
                self._content = content
                self.status_code = 200
                self.headers = headers or {}

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise Exception("http error")

            def iter_content(self, chunk_size=8192):
                yield self._content

        def fake_get(url, headers=None, stream=None, verify=None):
            return DummyResp(
                b"<score-partwise version=\"3.1\"></score-partwise>",
                headers={"content-type": "application/xml"},
            )

        def fake_load_from_file(self, path: str):
            return [
                Melody.from_pitches(melody_id="remote_1", title="remote", pitches=(60, 62, 64), source="remote")
            ]

        import requests
        from app.sources.musicxml_adapter import MusicXMLSourceAdapter

        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = RemoteMelodyAdapter()
            adapter.cache_dir = Path(tmp_dir) / "cache"

            with patch.object(requests, "get", fake_get), patch.object(
                MusicXMLSourceAdapter,
                "load_from_file",
                fake_load_from_file,
            ):
                melodies = adapter.load_from_url("https://example.test/some.musicxml")

        self.assertTrue(melodies)
        self.assertIsInstance(melodies[0], Melody)
        self.assertEqual(melodies[0].metadata["source_url"], "https://example.test/some.musicxml")
        self.assertTrue(melodies[0].metadata["source_path"].endswith(".musicxml"))

    def test_remote_adapter_can_disable_tls_verification_for_explicit_opt_in(self) -> None:
        if importlib.util.find_spec("requests") is None:
            self.skipTest("requests is not installed")

        from app.sources.remote_adapter import RemoteMelodyAdapter

        captured = {}

        class DummyResp:
            headers = {"content-type": "application/xml"}

            def raise_for_status(self):
                return None

            def iter_content(self, chunk_size=8192):
                yield b"<score-partwise version=\"3.1\"></score-partwise>"

        def fake_get(url, headers=None, stream=None, verify=None):
            captured["verify"] = verify
            return DummyResp()

        import requests

        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = RemoteMelodyAdapter(verify_tls=False)
            adapter.cache_dir = Path(tmp_dir) / "cache"
            with patch.object(requests, "get", fake_get):
                adapter.fetch_url_to_cache("https://example.test/some.musicxml")

        self.assertFalse(captured["verify"])


if __name__ == "__main__":
    unittest.main()
