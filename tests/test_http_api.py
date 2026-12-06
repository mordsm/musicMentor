import http.client
import base64
import json
from pathlib import Path
import threading
import unittest
from http import HTTPStatus
from http.server import ThreadingHTTPServer

from app.api.http import (
    AUDIO_LOOP_PATH,
    CORPUS_PATH,
    IDENTIFY_NOTES_PATH,
    NOTE_LOOP_PATH,
    audio_loop_request_from_payload,
    create_note_loop_handler,
    handle_audio_loop_payload,
    handle_identify_notes_payload,
    handle_note_loop_payload,
    identify_notes_request_from_payload,
    query_window_options_from_payload,
)
from app.melody.models import Melody
from app.sources.fixtures import FixtureMelodySource
from app.sources.corpus import load_guitar_famous_corpus


class FakeAudioTranscriber:
    def transcribe_audio_file(self, path: str) -> Melody:
        return Melody.from_pitches(
            melody_id="fake_audio",
            title="fake audio",
            pitches=(60, 62, 65, 65, 67, 69, 71, 72),
            source="fake_audio_transcriber",
            metadata={"strategy": "fake-test-transcriber"},
        )


class UploadedAudioTranscriber:
    def transcribe_audio_file(self, path: str) -> Melody:
        return Melody.from_pitches(
            melody_id=Path(path).stem,
            title="uploaded audio",
            pitches=(60, 62, 65, 67),
            source="uploaded_audio_transcriber",
            metadata={"strategy": "upload-test-transcriber"},
        )


class HttpApiTest(unittest.TestCase):
    def test_root_page_serves_upload_ui(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request("GET", "/")
            response = connection.getresponse()
            body = response.read().decode("utf-8")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertIn("MusicMentor Upload", body)
        self.assertIn("Drag and drop an audio file", body)
        self.assertIn('data-copy-notes="played"', body)
        self.assertIn("Copy tabs", body)
        self.assertIn("<div>Tab</div>", body)
        self.assertIn("guitarTabForPitch", body)

    def test_corpus_endpoint_serves_catalog(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request("GET", CORPUS_PATH)
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertGreater(len(payload["catalog"]), 0)
        self.assertNotIn("notes", payload["catalog"][0])

    def test_corpus_piece_endpoint_serves_notes(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request("GET", f"{CORPUS_PATH}/piece?melody_id=guitar_famous:spanish-romance.mid")
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertEqual(payload["piece"]["title"], "Spanish Romance")
        self.assertGreater(len(payload["piece"]["notes"]), 0)

    def test_guitar_corpus_includes_fur_elise(self) -> None:
        corpus = load_guitar_famous_corpus()

        fur_elise = next((melody for melody in corpus if melody.melody_id == "guitar_famous:fur-elise-guitar.mid"), None)

        self.assertIsNotNone(fur_elise)
        assert fur_elise is not None
        self.assertEqual(fur_elise.title, "Fur Elise")
        self.assertEqual(fur_elise.composer, "L. van Beethoven")
        self.assertGreater(len(fur_elise.notes), 0)

    def test_audio_loop_endpoint_reports_transcription_not_implemented(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler(transcriber=FakeAudioTranscriber()))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request(
                "POST",
                AUDIO_LOOP_PATH,
                body=json.dumps(
                    {
                        "query_id": "audio-http",
                        "instrument": "piano",
                        "audio": {"uri": "file:///tmp/performance.wav", "content_type": "audio/wav"},
                    }
                ),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertEqual(payload["status"], "transcribed")
        self.assertEqual(payload["query_id"], "audio-http")
        self.assertEqual(payload["audio"]["uri"], "file:///tmp/performance.wav")
        self.assertEqual(payload["transcription"]["note_count"], 8)
        self.assertIn(payload["practice_loop"]["status"], {"ready", "needs_confirmation"})

    def test_audio_loop_endpoint_accepts_base64_uploads(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler(transcriber=UploadedAudioTranscriber()))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        body = json.dumps(
            {
                "query_id": "audio-upload",
                "instrument": "guitar",
                "audio": {
                    "uri": "sample.wav",
                    "filename": "sample.wav",
                    "content_type": "audio/wav",
                    "data_base64": base64.b64encode(b"RIFFTESTDATA").decode("utf-8"),
                },
            }
        ).encode("utf-8")

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request(
                "POST",
                AUDIO_LOOP_PATH,
                body=body,
                headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
            )
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertEqual(payload["status"], "transcribed")
        self.assertEqual(payload["query_id"], "audio-upload")
        self.assertEqual(payload["audio"]["content_type"], "audio/wav")
        self.assertTrue(payload["corpus"]["real_tunes_only"])
        self.assertTrue(payload["reference"]["title"])
        self.assertTrue(payload["reference"]["melody_id"])
        self.assertEqual(payload["transcription"]["strategy"], "upload-test-transcriber")
        self.assertIn(payload["practice_loop"]["status"], {"ready", "needs_confirmation"})

    def test_audio_loop_payload_runs_transcribed_notes_through_practice_loop(self) -> None:
        status, payload = handle_audio_loop_payload(
            {
                "query_id": "audio-contract",
                "instrument": "violin",
                "audio": {"uri": "file:///tmp/performance.wav", "content_type": "audio/wav"},
                "metadata": {"source": "test"},
            },
            melodies=FixtureMelodySource().load(),
            transcriber=FakeAudioTranscriber(),
        )

        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["status"], "transcribed")
        self.assertEqual(payload["audio"]["content_type"], "audio/wav")
        self.assertEqual(payload["transcription"]["strategy"], "fake-test-transcriber")
        self.assertEqual(payload["practice_loop"]["identify"]["matches"][0]["melody_id"], "fixture_001")

    def test_audio_loop_payload_reports_transcription_not_implemented_when_dependency_missing(self) -> None:
        class MissingDependencyTranscriber:
            def transcribe_audio_file(self, path: str) -> Melody:
                raise RuntimeError("audio transcription requires installing the 'audio' extra")

        status, payload = handle_audio_loop_payload(
            {
                "query_id": "audio-contract",
                "audio": {"uri": "file:///tmp/performance.wav", "content_type": "audio/wav"},
            },
            transcriber=MissingDependencyTranscriber(),
        )

        self.assertEqual(status, HTTPStatus.NOT_IMPLEMENTED)
        self.assertEqual(payload["status"], "transcription_not_implemented")
        self.assertEqual(payload["audio"]["uri"], "file:///tmp/performance.wav")

    def test_audio_loop_payload_rejects_missing_audio(self) -> None:
        status, payload = handle_audio_loop_payload({"query_id": "missing-audio"})

        self.assertEqual(status, HTTPStatus.BAD_REQUEST)
        self.assertIn("audio", payload["error"])

    def test_audio_loop_request_accepts_future_audio_shape(self) -> None:
        request = audio_loop_request_from_payload(
            {
                "query_id": "audio-shape",
                "instrument": "flute",
                "audio": {"uri": "file:///tmp/performance.m4a", "content_type": "audio/mp4"},
                "metadata": {"learner_id": 123},
            }
        )

        self.assertEqual(request["query_id"], "audio-shape")
        self.assertEqual(request["instrument"], "flute")
        self.assertEqual(request["audio"]["uri"], "file:///tmp/performance.m4a")
        self.assertEqual(request["metadata"]["learner_id"], "123")

    def test_identify_notes_endpoint_accepts_http_post(self) -> None:
        melodies = FixtureMelodySource().load()
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler(melodies))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request(
                "POST",
                IDENTIFY_NOTES_PATH,
                body=json.dumps({"query_id": "identify-http", "notes": [{"pitch": pitch} for pitch in melodies[0].pitches]}),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertEqual(payload["query_id"], "identify-http")
        self.assertEqual(payload["matches"][0]["melody_id"], "fixture_001")
        self.assertNotIn("practice_session", payload)

    def test_note_loop_endpoint_accepts_http_post(self) -> None:
        melodies = FixtureMelodySource().load()
        pitches = list(melodies[0].pitches)
        pitches[2] += 1
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_note_loop_handler(melodies))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            connection = http.client.HTTPConnection(server.server_address[0], server.server_address[1], timeout=5)
            connection.request(
                "POST",
                NOTE_LOOP_PATH,
                body=json.dumps({"query_id": "http-post-clear", "notes": [{"pitch": pitch} for pitch in pitches]}),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertEqual(payload["status"], "ready")
        self.assertEqual(payload["practice_session"]["items"][0]["recommendation"]["mode"], "slow_notes")

    def test_identify_notes_payload_returns_identification_json_only(self) -> None:
        melodies = FixtureMelodySource().load()

        status, payload = handle_identify_notes_payload(
            {
                "query_id": "identify-only",
                "notes": [{"pitch": pitch} for pitch in melodies[0].pitches],
            },
            melodies=melodies,
        )

        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["query_id"], "identify-only")
        self.assertEqual(payload["matches"][0]["melody_id"], "fixture_001")
        self.assertNotIn("practice_session", payload)
        self.assertNotIn("observations", payload)

    def test_note_loop_payload_returns_product_loop_json(self) -> None:
        melodies = FixtureMelodySource().load()
        pitches = list(melodies[0].pitches)
        pitches[2] += 1

        status, payload = handle_note_loop_payload(
            {
                "query_id": "http-loop-clear",
                "notes": [{"pitch": pitch} for pitch in pitches],
            },
            melodies=melodies,
        )

        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["status"], "ready")
        self.assertEqual(payload["identify"]["matches"][0]["melody_id"], "fixture_001")
        self.assertIsNotNone(payload["alignment"])
        self.assertGreater(len(payload["alignment"]["events"]), 0)
        self.assertIn("performed_note", payload["alignment"]["events"][0])
        self.assertIn("reference_note", payload["alignment"]["events"][0])
        self.assertEqual(payload["observations"][0]["problem_type"], "pitch_error")
        self.assertEqual(payload["practice_session"]["items"][0]["recommendation"]["mode"], "slow_notes")

    def test_note_loop_payload_rejects_missing_notes(self) -> None:
        status, payload = handle_note_loop_payload({})

        self.assertEqual(status, HTTPStatus.BAD_REQUEST)
        self.assertIn("notes", payload["error"])

    def test_request_payload_accepts_optional_note_fields(self) -> None:
        request = identify_notes_request_from_payload(
            {
                "query_id": "with-details",
                "metadata": {"source": "test"},
                "notes": [{"pitch": 60, "duration": 0.5, "start_time": 1.0, "confidence": 0.9}],
            }
        )

        self.assertEqual(request.query_id, "with-details")
        self.assertEqual(request.metadata["source"], "test")
        self.assertEqual(request.notes[0].duration, 0.5)
        self.assertEqual(request.notes[0].start_time, 1.0)
        self.assertEqual(request.notes[0].confidence, 0.9)

    def test_request_payload_accepts_query_window_options(self) -> None:
        request = identify_notes_request_from_payload(
            {
                "query_id": "with-window",
                "query_window": {"enabled": False, "max_notes": 16, "min_trigger_notes": 32},
                "notes": [{"pitch": 60}, {"pitch": 62}],
            }
        )

        self.assertFalse(request.query_window.enabled)
        self.assertEqual(request.query_window.max_notes, 16)
        self.assertEqual(request.query_window.min_trigger_notes, 32)

    def test_query_window_options_reject_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            query_window_options_from_payload({"max_notes": 1})
        with self.assertRaises(ValueError):
            query_window_options_from_payload({"min_trigger_notes": 12, "max_notes": 24})


if __name__ == "__main__":
    unittest.main()
