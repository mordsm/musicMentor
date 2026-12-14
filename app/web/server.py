"""Loopback-only HTTP server serving Music Mentor V1.3 content API and static UI."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote, urlparse

from app.content import PieceV1, list_content_pieces, piece_to_ui_payload

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8085
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
STATIC_DIR = Path(__file__).resolve().parent / "static"


def validate_loopback_host(host: str) -> str:
    """Enforce ADR-001 security boundary: never bind to public network interfaces."""
    normalized = host.strip().lower()
    if normalized not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(
            f"refusing to bind non-loopback host {host!r}; allowed hosts are {sorted(ALLOWED_LOOPBACK_HOSTS)}"
        )
    return normalized


def _resolve_static_path(relative_path: str) -> Path | None:
    cleaned = unquote(relative_path).lstrip("/")
    if not cleaned:
        return None
    base = STATIC_DIR.resolve()
    candidate = (base / cleaned).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def _guess_content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".js":
        return "application/javascript; charset=utf-8"
    if suffix == ".css":
        return "text/css; charset=utf-8"
    if suffix == ".html":
        return "text/html; charset=utf-8"
    if suffix == ".json":
        return "application/json; charset=utf-8"
    if suffix == ".svg":
        return "image/svg+xml"
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def create_mentor_web_handler(
    pieces: Sequence[PieceV1] | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create HTTP handler backed by validated PieceV1 single-source content."""
    loaded_pieces = tuple(pieces) if pieces is not None else list_content_pieces()
    pieces_by_id = {piece.id: piece for piece in loaded_pieces}

    class MentorWebHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._write_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "phase": "B",
                        "loopback_only": True,
                        "hardware_gate_0b": "OPEN",
                        "piece_count": len(loaded_pieces),
                    },
                )
                return

            if path == "/api/pieces":
                summaries = [
                    {
                        "id": p.id,
                        "revision": p.revision,
                        "schema_version": p.schema_version,
                        "title_he": p.title_he,
                        "tempo_bpm": p.tempo_bpm,
                        "meter": list(p.meter),
                        "clef": p.clef,
                        "hand": p.hand,
                        "bar_count": p.bar_count,
                        "note_count": len(p.note_events),
                        "source": p.source,
                        "license": p.license,
                    }
                    for p in loaded_pieces
                ]
                self._write_json(HTTPStatus.OK, {"pieces": summaries})
                return

            if path.startswith("/api/pieces/"):
                piece_id = unquote(path.removeprefix("/api/pieces/")).strip("/")
                piece = pieces_by_id.get(piece_id)
                if piece is None:
                    self._write_json(HTTPStatus.NOT_FOUND, {"error": f"piece not found: {piece_id}"})
                    return
                self._write_json(HTTPStatus.OK, {"piece": piece_to_ui_payload(piece)})
                return

            if path in {"/", "/index.html"}:
                index_file = _resolve_static_path("index.html")
                if index_file is None:
                    self._write_json(HTTPStatus.NOT_FOUND, {"error": "index.html missing"})
                    return
                self._write_file(index_file)
                return

            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            if path.startswith("/static/"):
                rel = path.removeprefix("/static/")
                target = _resolve_static_path(rel)
                if target is None:
                    self._write_json(HTTPStatus.NOT_FOUND, {"error": "static asset not found"})
                    return
                self._write_file(target)
                return

            self._write_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def log_message(self, format: str, *args: object) -> None:
            return

        def _write_json(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _write_file(self, path: Path) -> None:
            body = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", _guess_content_type(path))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return MentorWebHandler


def create_mentor_web_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    pieces: Sequence[PieceV1] | None = None,
) -> ThreadingHTTPServer:
    """Create a loopback-bound ThreadingHTTPServer instance."""
    safe_host = validate_loopback_host(host)
    return ThreadingHTTPServer((safe_host, port), create_mentor_web_handler(pieces=pieces))


def run_mentor_web_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> None:
    server = create_mentor_web_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    print(f"Music Mentor V1.3 (Phase B) listening on http://{bound_host}:{bound_port} (loopback only)")
    try:
        server.serve_forever()
    finally:
        server.server_close()
