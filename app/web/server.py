"""Loopback-only HTTP + SSE server serving Music Mentor V1.3 API, MIDI bridge, and UI."""

from __future__ import annotations

import json
import mimetypes
import queue
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import unquote, urlparse

from app.content import PieceV1, list_content_pieces, piece_to_ui_payload
from app.content.projections import slice_piece_events
from app.content.schema import NoteContentEvent
from app.midi import MidiBridgeService
from app.practice_v1 import (
    DEFAULT_RHYTHM_TOLERANCE_BEATS,
    IndependentTestBlock,
    PerformedNote,
    align_sequences_v1,
    evaluate_practice_attempt,
)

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


def _parse_performed_notes(raw_notes: object) -> list[PerformedNote]:
    if not isinstance(raw_notes, list):
        raise ValueError("performed_notes must be a list")
    out: list[PerformedNote] = []
    for idx, item in enumerate(raw_notes):
        if not isinstance(item, dict):
            raise ValueError(f"performed_notes[{idx}] must be an object")
        pitch = item.get("pitch")
        onset_s = item.get("onset_s", 0.0)
        if not isinstance(pitch, int) or isinstance(pitch, bool) or not 0 <= pitch <= 127:
            raise ValueError(f"performed_notes[{idx}].pitch must be an integer 0..127")
        duration_s = item.get("duration_s")
        out.append(
            PerformedNote(
                pitch=pitch,
                onset_s=float(onset_s),
                duration_s=float(duration_s) if duration_s is not None else None,
                velocity=int(item["velocity"]) if item.get("velocity") is not None else None,
                channel=int(item["channel"]) if item.get("channel") is not None else None,
                overlapped=bool(item.get("overlapped", False)),
            )
        )
    return out


def create_mentor_web_handler(
    pieces: Sequence[PieceV1] | None = None,
    *,
    midi_bridge: MidiBridgeService | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create HTTP + SSE handler backed by PieceV1 content, MIDI bridge, and V1.3 evaluator."""
    loaded_pieces = tuple(pieces) if pieces is not None else list_content_pieces()
    pieces_by_id = {piece.id: piece for piece in loaded_pieces}
    bridge = midi_bridge if midi_bridge is not None else MidiBridgeService()
    blocks_lock = threading.RLock()
    independent_blocks: dict[tuple[str, str | None], IndependentTestBlock] = {}

    def _get_block(piece_id: str, phrase_id: str | None) -> IndependentTestBlock:
        key = (piece_id, phrase_id)
        if key not in independent_blocks:
            independent_blocks[key] = IndependentTestBlock(piece_id=piece_id, phrase_id=phrase_id)
        return independent_blocks[key]

    class MentorWebHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._write_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "phase": "C",
                        "loopback_only": True,
                        "hardware_gate_0b": "OPEN",
                        "piece_count": len(loaded_pieces),
                        "midi_status": bridge.get_status().to_dict(),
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

            if path == "/api/midi/devices":
                self._write_json(HTTPStatus.OK, bridge.list_devices())
                return

            if path == "/api/midi/stream":
                self._handle_midi_sse()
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

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                payload = self._read_json_body()
            except ValueError as exc:
                self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/midi/connect":
                device_name = payload.get("device_name")
                if not isinstance(device_name, str) or not device_name.strip():
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": "device_name must be a non-empty string"})
                    return
                channel_raw = payload.get("channel")
                allowed_channels: set[int] | None = None
                if channel_raw is not None and channel_raw != "":
                    try:
                        ch = int(channel_raw)
                        if not 0 <= ch <= 15:
                            raise ValueError()
                        allowed_channels = {ch}
                    except Exception:
                        self._write_json(HTTPStatus.BAD_REQUEST, {"error": "channel must be an integer 0..15"})
                        return
                try:
                    status = bridge.connect_hardware(device_name, allowed_channels=allowed_channels)
                except RuntimeError as exc:
                    self._write_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, {"status": status.to_dict()})
                return

            if path == "/api/midi/disconnect":
                status = bridge.disconnect()
                self._write_json(HTTPStatus.OK, {"status": status.to_dict()})
                return

            if path == "/api/midi/simulate":
                action = str(payload.get("action", "packet"))
                if action == "disconnect":
                    reason = str(payload.get("reason") or "Simulated USB MIDI disconnect")
                    bridge.simulate_disconnect(reason)
                    self._write_json(HTTPStatus.OK, {"simulated": True, "disconnected": True, "status": bridge.get_status().to_dict()})
                    return

                if action == "note_on":
                    pitch = int(payload["pitch"])
                    vel = int(payload.get("velocity", 96))
                    ch = int(payload.get("channel", 0)) & 0x0F
                    data = [0x90 | ch, pitch & 0x7F, vel & 0x7F, 0]
                elif action == "note_off":
                    pitch = int(payload["pitch"])
                    ch = int(payload.get("channel", 0)) & 0x0F
                    data = [0x80 | ch, pitch & 0x7F, 0, 0]
                elif action == "packet":
                    raw_data = payload.get("data")
                    if not isinstance(raw_data, list) or len(raw_data) < 3:
                        self._write_json(HTTPStatus.BAD_REQUEST, {"error": "data must be a MIDI packet list of >=3 ints"})
                        return
                    data = [int(x) for x in raw_data]
                else:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": f"unsupported simulate action {action!r}"})
                    return

                ev = bridge.inject_simulated_packet(
                    data,
                    device_ts_ms=payload.get("device_ts_ms"),
                    host_monotonic_s=payload.get("host_monotonic_s"),
                    source_event_id=payload.get("source_event_id"),
                )
                self._write_json(
                    HTTPStatus.OK,
                    {
                        "simulated": True,
                        "event": ev.to_dict() if ev is not None else None,
                        "status": bridge.get_status().to_dict(),
                    },
                )
                return

            if path == "/api/practice/evaluate":
                try:
                    piece = self._require_piece(payload)
                    phrase_id = payload.get("phrase_id") or None
                    mode = str(payload.get("mode", "wait_for_note"))
                    performed = _parse_performed_notes(payload.get("performed_notes", []))
                    hints_used = int(payload.get("hints_used", 0))
                    speed_scale = float(payload.get("speed_scale", 1.0))
                    count_in_end_s = float(payload.get("count_in_end_s", 0.0))
                    tolerance_beats = float(payload.get("tolerance_beats", DEFAULT_RHYTHM_TOLERANCE_BEATS))
                    latency_offset_s = float(payload.get("latency_offset_s", 0.0))
                    disconnected = bool(payload.get("disconnected", False))

                    result = evaluate_practice_attempt(
                        piece,
                        mode=mode,
                        performed_notes=performed,
                        phrase_id=phrase_id,
                        hints_used=hints_used,
                        speed_scale=speed_scale,
                        count_in_end_s=count_in_end_s,
                        tolerance_beats=tolerance_beats,
                        latency_offset_s=latency_offset_s,
                        disconnected=disconnected,
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, {"evaluation": result})
                return

            if path == "/api/practice/independent-block":
                try:
                    piece = self._require_piece(payload)
                    phrase_id = payload.get("phrase_id") or None
                    action = str(payload.get("action", "record"))
                    with blocks_lock:
                        block = _get_block(piece.id, phrase_id)
                        if action == "reset":
                            block.tries.clear()
                            block.status = "IN_PROGRESS"
                            self._write_json(
                                HTTPStatus.OK,
                                {
                                    "block": {
                                        "block_status": block.status,
                                        "independent_passes": block.independent_pass_count,
                                        "valid_tries": len(block.tries),
                                    }
                                },
                            )
                            return
                        if action == "intervene":
                            block.on_demo_or_coaching_intervened()
                            self._write_json(
                                HTTPStatus.OK,
                                {
                                    "block": {
                                        "block_status": block.status,
                                        "independent_passes": block.independent_pass_count,
                                        "valid_tries": len(block.tries),
                                    }
                                },
                            )
                            return
                        if action == "record":
                            performed = _parse_performed_notes(payload.get("performed_notes", []))
                            hints_used = int(payload.get("hints_used", 0))
                            disconnected = bool(payload.get("disconnected", False))
                            evaluation = evaluate_practice_attempt(
                                piece,
                                mode="independent_test",
                                performed_notes=performed,
                                phrase_id=phrase_id,
                                hints_used=hints_used,
                                disconnected=disconnected,
                            )
                            if disconnected:
                                block_res = block.record_attempt(
                                    align_sequences_v1(
                                        tuple(ev for ev in slice_piece_events(piece, phrase_id)[0] if isinstance(ev, NoteContentEvent)),
                                        performed,
                                    ),
                                    hints_used=hints_used,
                                    disconnected=True,
                                )
                            else:
                                events, _, _ = slice_piece_events(piece, phrase_id)
                                target_notes = tuple(ev for ev in events if isinstance(ev, NoteContentEvent))
                                alignment = align_sequences_v1(target_notes, performed)
                                block_res = block.record_attempt(alignment, hints_used=hints_used, disconnected=False)
                            self._write_json(HTTPStatus.OK, {"evaluation": evaluation, "block": block_res})
                            return
                        raise ValueError(f"unsupported independent-block action {action!r}")
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

            self._write_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def _require_piece(self, payload: dict[str, Any]) -> PieceV1:
            piece_id = payload.get("piece_id")
            if not isinstance(piece_id, str) or piece_id not in pieces_by_id:
                raise ValueError(f"unknown piece_id {piece_id!r}")
            return pieces_by_id[piece_id]

        def _handle_midi_sse(self) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            sub = bridge.subscribe()
            try:
                while True:
                    try:
                        msg = sub.get(timeout=10.0)
                        frame = f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(frame)
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                bridge.unsubscribe(sub)

        def _read_json_body(self) -> dict[str, Any]:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length == 0:
                return {}
            raw = self.rfile.read(content_length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError("request body must be valid JSON") from exc
            if not isinstance(parsed, dict):
                raise ValueError("request body must be a JSON object")
            return parsed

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
    midi_bridge: MidiBridgeService | None = None,
) -> ThreadingHTTPServer:
    """Create a loopback-bound ThreadingHTTPServer instance."""
    safe_host = validate_loopback_host(host)
    server = ThreadingHTTPServer((safe_host, port), create_mentor_web_handler(pieces=pieces, midi_bridge=midi_bridge))
    server.daemon_threads = True
    return server


def run_mentor_web_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> None:
    bridge = MidiBridgeService()
    server = create_mentor_web_server(host=host, port=port, midi_bridge=bridge)
    bound_host, bound_port = server.server_address[:2]
    print(f"Music Mentor V1.3 (Phase C) listening on http://{bound_host}:{bound_port} (loopback only)")
    try:
        server.serve_forever()
    finally:
        bridge.disconnect()
        server.server_close()
