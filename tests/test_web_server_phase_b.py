"""Integration tests for Phase B loopback web server and single-source PieceV1 API."""

from __future__ import annotations

from http.client import HTTPConnection
import json
import threading

import pytest

from app.web.server import create_mentor_web_server, validate_loopback_host


def _get(port: int, path: str) -> tuple[int, bytes]:
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def test_loopback_host_guard_rejects_public_bind() -> None:
    assert validate_loopback_host("127.0.0.1") == "127.0.0.1"
    assert validate_loopback_host("localhost") == "localhost"
    with pytest.raises(ValueError, match="non-loopback"):
        validate_loopback_host("0.0.0.0")
    with pytest.raises(ValueError, match="non-loopback"):
        validate_loopback_host("192.168.1.10")


def test_phase_b_web_server_serves_piece_api_and_static_assets() -> None:
    server = create_mentor_web_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # Health endpoint
        status, body = _get(port, "/api/health")
        assert status == 200
        health = json.loads(body.decode("utf-8"))
        assert health["status"] == "ok"
        assert health["phase"] in {"B", "C", "D"}
        assert health["loopback_only"] is True
        assert health["hardware_gate_0b"] == "OPEN"

        # Piece listing
        status, body = _get(port, "/api/pieces")
        assert status == 200
        listing = json.loads(body.decode("utf-8"))
        assert len(listing["pieces"]) >= 1
        mary_id = listing["pieces"][0]["id"]
        assert mary_id == "mary_had_a_little_lamb_c_major_rh"

        # Single-source piece payload
        status, body = _get(port, f"/api/pieces/{mary_id}")
        assert status == 200
        detail = json.loads(body.decode("utf-8"))
        piece = detail["piece"]
        assert piece["schema_version"] == 1
        assert piece["bar_count"] == 8
        assert piece["note_count"] == 26
        assert len(piece["bars"]) == 8
        assert len(piece["phrases"]) == 4

        # HTML page (RTL Hebrew + LTR staff/keyboard)
        status, body = _get(port, "/")
        assert status == 200
        html = body.decode("utf-8")
        assert 'lang="he" dir="rtl"' in html
        assert 'id="staff-viewport" class="staff-viewport" dir="ltr"' in html
        assert "/static/vendor/vexflow.js" in html

        # Vendored VexFlow asset served locally
        status, body = _get(port, "/static/vendor/vexflow.js")
        assert status == 200
        assert "VexFlow" in body[:256].decode("utf-8", errors="replace")

        # Path traversal rejected
        status, _ = _get(port, "/static/../../pyproject.toml")
        assert status == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
