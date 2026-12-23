"""Loopback-only HTTP + SSE server for Music Mentor V1.3 (Phases B, C, and D)."""

from __future__ import annotations

import json
import mimetypes
import queue
import threading
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import parse_qs, unquote, urlparse

from app.content import PieceV1, list_content_pieces, piece_to_ui_payload
from app.content.projections import slice_piece_events
from app.content.schema import NoteContentEvent
from app.lesson_v1 import (
    build_lesson_micro_pieces,
    evaluate_diagnosis_v1,
    evaluate_retention_v1,
    get_diagnosis_spec,
    get_lesson_bundle_payload,
)
from app.midi import MidiBridgeService
from app.practice_v1 import (
    DEFAULT_RHYTHM_TOLERANCE_BEATS,
    IndependentTestBlock,
    PerformedNote,
    align_sequences_v1,
    evaluate_practice_attempt,
)
from app.profiles_v1 import ProfileStoreV1
from app.teacher_v1 import TeacherOrchestrator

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


def _notes_in_scope_metadata(piece: PieceV1, phrase_id: str | None) -> list[dict[str, object]]:
    events, _, _ = slice_piece_events(piece, phrase_id)
    seen: set[tuple[str, int]] = set()
    out: list[dict[str, object]] = []
    for ev in events:
        if isinstance(ev, NoteContentEvent):
            key = (ev.spelling, ev.pitch)
            if key not in seen:
                seen.add(key)
                out.append({"spelling": ev.spelling, "pitch": ev.pitch, "clef": piece.clef})
    return out


def create_mentor_web_handler(
    pieces: Sequence[PieceV1] | None = None,
    *,
    midi_bridge: MidiBridgeService | None = None,
    profile_store: ProfileStoreV1 | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create HTTP + SSE handler backed by PieceV1 content, MIDI bridge, evaluator, and profiles."""
    primary_pieces = tuple(pieces) if pieces is not None else list_content_pieces()
    micro_pieces = build_lesson_micro_pieces()
    all_pieces = (*primary_pieces, *micro_pieces)
    pieces_by_id = {piece.id: piece for piece in all_pieces}

    bridge = midi_bridge if midi_bridge is not None else MidiBridgeService()
    store = profile_store if profile_store is not None else ProfileStoreV1()
    blocks_lock = threading.RLock()
    teacher_lock = threading.RLock()
    teacher = TeacherOrchestrator(pieces_by_id=pieces_by_id, profile_store=store)
    sse_lock = threading.Lock()
    active_sse_stops: list[threading.Event] = []
    max_sse_clients = 2
    # Isolated per (profile_id, piece_id, phrase_id) so 2 learners never share test blocks!
    independent_blocks: dict[tuple[str, str, str | None], IndependentTestBlock] = {}

    def _get_block(profile_id: str, piece_id: str, phrase_id: str | None) -> IndependentTestBlock:
        key = (profile_id, piece_id, phrase_id)
        if key not in independent_blocks:
            independent_blocks[key] = IndependentTestBlock(piece_id=piece_id, phrase_id=phrase_id)
        return independent_blocks[key]

    class MentorWebHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def handle(self) -> None:
            try:
                super().handle()
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # Normal browser tab close / Ctrl+F5 keep-alive socket close on Windows (WinError 10053/10054)
                return
            except OSError as exc:
                if getattr(exc, "winerror", None) in {10053, 10054}:
                    return
                raise

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._write_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "phase": "D",
                        "loopback_only": True,
                        "hardware_gate_0b": "OPEN",
                        "piece_count": len(primary_pieces),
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
                    for p in primary_pieces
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

            if path == "/api/lesson/first":
                main_piece = primary_pieces[0] if primary_pieces else None
                bundle = get_lesson_bundle_payload(main_piece)
                for extra_piece in primary_pieces[1:]:
                    bundle["pieces"][extra_piece.id] = piece_to_ui_payload(extra_piece)
                bundle["catalog"] = [
                    {
                        "id": p.id,
                        "title_he": p.title_he,
                        "tempo_bpm": p.tempo_bpm,
                        "bar_count": p.bar_count,
                        "note_count": len(p.note_events),
                        "is_lesson_one": p.id == "mary_had_a_little_lamb_c_major_rh",
                        "category": "technique" if p.id.startswith("tech_") else "melody",
                    }
                    for p in primary_pieces
                ]
                bundle["diagnosis_spec"] = get_diagnosis_spec()
                self._write_json(HTTPStatus.OK, {"lesson": bundle})
                return

            if path == "/api/profiles":
                self._write_json(HTTPStatus.OK, {"profiles": store.list_profiles()})
                return

            if path.startswith("/api/profiles/"):
                tail = unquote(path.removeprefix("/api/profiles/")).strip("/")
                parts = tail.split("/")
                profile_id = parts[0]
                try:
                    if len(parts) == 1:
                        self._write_json(HTTPStatus.OK, {"profile": store.get_profile(profile_id)})
                        return
                    if len(parts) == 2 and parts[1] == "export":
                        exported = store.export_profile(profile_id)
                        body = json.dumps(exported, ensure_ascii=False, indent=2).encode("utf-8")
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header(
                            "Content-Disposition",
                            f'attachment; filename="music-mentor-{profile_id}.json"',
                        )
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                except ValueError as exc:
                    self._write_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                    return

            if path == "/api/vision/face":
                from app.web.vision_face import face_state
                self._write_json(HTTPStatus.OK, {"face": face_state()})
                return

            if path == "/api/midi/devices":
                self._write_json(HTTPStatus.OK, bridge.list_devices())
                return

            if path == "/api/midi/gate-0b-stats":
                self._write_json(HTTPStatus.OK, {"gate_0b": bridge.get_gate_0b_stats()})
                return

            if path == "/api/midi/stream":
                self._handle_midi_sse()
                return

            if path == "/api/teacher/state":
                qs = parse_qs(parsed.query)
                profile_id = (qs.get("profile_id") or ["learner_1"])[0]
                with teacher_lock:
                    self._write_json(HTTPStatus.OK, {"teacher": teacher.get_state(profile_id)})
                return

            if path == "/api/teacher/plan":
                qs = parse_qs(parsed.query)
                profile_id = (qs.get("profile_id") or ["learner_1"])[0]
                try:
                    with teacher_lock:
                        plan_doc = teacher.get_lesson_plan(profile_id)
                    memory_doc = store.get_teacher_memory(profile_id)
                    self._write_json(HTTPStatus.OK, {"plan": plan_doc, "memory": memory_doc})
                except ValueError as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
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

            # Profile management endpoints (strictly isolated per profile_id)
            if path.startswith("/api/profiles/"):
                tail = unquote(path.removeprefix("/api/profiles/")).strip("/")
                parts = tail.split("/")
                if len(parts) == 2:
                    profile_id, action = parts
                    try:
                        if action == "rename":
                            prof = store.rename_profile(profile_id, str(payload.get("display_name", "")))
                            self._write_json(HTTPStatus.OK, {"profile": prof})
                            return
                        if action == "step":
                            prof = store.set_current_step(profile_id, str(payload.get("step_id", "")))
                            self._write_json(HTTPStatus.OK, {"profile": prof})
                            return
                        if action == "reset":
                            prof = store.reset_profile(profile_id)
                            with blocks_lock:
                                for key in [k for k in independent_blocks if k[0] == profile_id]:
                                    del independent_blocks[key]
                            with teacher_lock:
                                teacher._sessions.pop(profile_id, None)
                            self._write_json(HTTPStatus.OK, {"profile": prof})
                            return
                        if action == "preferences":
                            prefs = store.update_preferences(
                                profile_id,
                                teacher_name=payload.get("teacher_name"),
                                preferred_voice=payload.get("preferred_voice"),
                                preferred_tempo_scale=payload.get("preferred_tempo_scale"),
                                lesson_length_min=payload.get("lesson_length_min"),
                                hint_preference=payload.get("hint_preference"),
                                energy_mode=payload.get("energy_mode"),
                                communication_style=payload.get("communication_style"),
                            )
                            self._write_json(HTTPStatus.OK, {"preferences": prefs})
                            return
                        if action == "enjoyment":
                            attempt_id = str(payload.get("attempt_id", ""))
                            rating = int(payload.get("rating", 0))
                            prof = store.set_attempt_enjoyment(profile_id, attempt_id, rating)
                            self._write_json(HTTPStatus.OK, {"profile": prof})
                            return
                    except (TypeError, ValueError) as exc:
                        self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return

            if path == "/api/lesson/diagnosis":
                try:
                    profile_id = str(payload.get("profile_id", "learner_1"))
                    skipped = bool(payload.get("skipped", False))
                    duration_s = float(payload.get("duration_s", 0.0))
                    task_pitches = payload.get("task_pitches") or {}
                    diag = evaluate_diagnosis_v1(task_pitches, skipped=skipped, duration_s=duration_s)
                    prof = store.save_diagnosis_result(
                        profile_id,
                        status=str(diag["status"]),
                        recommended_step=str(diag["recommended_step"]),
                        extended_range=bool(diag["extended_range"]),
                        observed_notes=list(diag["observed_notes"]),
                    )
                except (TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, {"diagnosis": diag, "profile": prof})
                return

            if path == "/api/lesson/retention":
                try:
                    profile_id = str(payload.get("profile_id", "learner_1"))
                    piece = self._require_piece(payload)
                    phrase_id = payload.get("phrase_id") or None
                    step_id = payload.get("step_id") or None
                    performed = _parse_performed_notes(payload.get("performed_notes", []))
                    hints_used = int(payload.get("hints_used", 0))
                    prior_demo_used = bool(payload.get("prior_demo_used", False))
                    disconnected = bool(payload.get("disconnected", False))

                    ret = evaluate_retention_v1(
                        piece,
                        performed_notes=performed,
                        phrase_id=phrase_id,
                        hints_used=hints_used,
                        prior_demo_used=prior_demo_used,
                        disconnected=disconnected,
                    )
                    prof = store.get_profile(profile_id)
                    if ret.get("scored"):
                        prof = store.record_retention_result(
                            profile_id,
                            retention_id=f"ret-{uuid.uuid4().hex[:10]}",
                            piece_id=piece.id,
                            phrase_id=phrase_id,
                            accuracy_ratio=str(ret["accuracy_ratio"]),
                            accuracy_percent=float(ret["accuracy_percent"]),
                            passed_80=bool(ret["passed_80"]),
                            hints_used=hints_used,
                            prior_demo_used=prior_demo_used,
                            skill_id=step_id,
                            notes_in_scope=_notes_in_scope_metadata(piece, phrase_id),
                            note=str(ret["headline_he"]),
                        )
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, {"retention": ret, "profile": prof})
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

            if path == "/api/midi/gate-0b-visual-latency":
                try:
                    lat = float(payload.get("latency_ms", -1))
                    ac_info = payload.get("audio_context_info")
                    bridge.record_visual_latency(lat, audio_context_info=ac_info if isinstance(ac_info, dict) else None)
                except (TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, {"recorded": True})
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
                    profile_id = payload.get("profile_id")
                    step_id = payload.get("step_id")
                    active_duration_s = float(payload.get("active_duration_s", 0.0))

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

                    response: dict[str, object] = {"evaluation": result}
                    if profile_id and mode != "free_practice":
                        attempt_id = f"att-{uuid.uuid4().hex[:10]}"
                        align = result.get("alignment") or {}
                        rhythm = result.get("rhythm") or {}
                        prof = store.record_attempt(
                            str(profile_id),
                            attempt_id=attempt_id,
                            lesson_id="lesson_mary_v1",
                            lesson_version=piece.revision,
                            piece_id=piece.id,
                            phrase_id=phrase_id,
                            step_id=str(step_id) if step_id else None,
                            mode=mode,
                            effective_mode=str(result.get("effective_mode", mode)),
                            active_duration_s=active_duration_s,
                            accuracy_ratio=align.get("accuracy_ratio"),
                            accuracy_percent=align.get("accuracy_percent"),
                            meets_90=bool(align.get("meets_90_percent", False)),
                            wrong_count=int(align.get("substitutions", 0)),
                            missing_count=int(align.get("deletions", 0)),
                            extra_count=int(align.get("insertions", 0)),
                            hints_used=hints_used,
                            rhythm_percent=rhythm.get("rhythm_accuracy_percent") if rhythm else None,
                            disconnected=disconnected,
                            independent_block_passed=False,
                            notes_in_scope=_notes_in_scope_metadata(piece, phrase_id),
                        )
                        response["attempt_id"] = attempt_id
                        response["profile"] = prof
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._write_json(HTTPStatus.OK, response)
                return

            if path == "/api/practice/independent-block":
                try:
                    piece = self._require_piece(payload)
                    phrase_id = payload.get("phrase_id") or None
                    profile_id = str(payload.get("profile_id") or "learner_1")
                    step_id = payload.get("step_id")
                    active_duration_s = float(payload.get("active_duration_s", 0.0))
                    action = str(payload.get("action", "record"))

                    with blocks_lock:
                        block = _get_block(profile_id, piece.id, phrase_id)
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
                            events, _, _ = slice_piece_events(piece, phrase_id)
                            target_notes = tuple(ev for ev in events if isinstance(ev, NoteContentEvent))
                            alignment = align_sequences_v1(target_notes, performed)
                            block_res = block.record_attempt(alignment, hints_used=hints_used, disconnected=disconnected)

                            response: dict[str, object] = {"evaluation": evaluation, "block": block_res}
                            if payload.get("profile_id"):
                                attempt_id = f"att-{uuid.uuid4().hex[:10]}"
                                align_d = evaluation.get("alignment") or {}
                                prof = store.record_attempt(
                                    profile_id,
                                    attempt_id=attempt_id,
                                    lesson_id="lesson_mary_v1",
                                    lesson_version=piece.revision,
                                    piece_id=piece.id,
                                    phrase_id=phrase_id,
                                    step_id=str(step_id) if step_id else None,
                                    mode="independent_test",
                                    effective_mode=str(evaluation.get("effective_mode", "independent_test")),
                                    active_duration_s=active_duration_s,
                                    accuracy_ratio=align_d.get("accuracy_ratio"),
                                    accuracy_percent=align_d.get("accuracy_percent"),
                                    meets_90=bool(align_d.get("meets_90_percent", False)),
                                    wrong_count=int(align_d.get("substitutions", 0)),
                                    missing_count=int(align_d.get("deletions", 0)),
                                    extra_count=int(align_d.get("insertions", 0)),
                                    hints_used=hints_used,
                                    rhythm_percent=None,
                                    disconnected=disconnected,
                                    independent_block_passed=(block_res.get("block_status") == "INDEPENDENT_PASSED"),
                                    notes_in_scope=_notes_in_scope_metadata(piece, phrase_id),
                                )
                                response["attempt_id"] = attempt_id
                                response["profile"] = prof
                            self._write_json(HTTPStatus.OK, response)
                            return
                        raise ValueError(f"unsupported independent-block action {action!r}")
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

            if path == "/api/teacher/session":
                try:
                    profile_id = str(payload.get("profile_id") or "learner_1")
                    start_step_id = payload.get("start_step_id")
                    piece_id = payload.get("piece_id")
                    teacher_name = payload.get("teacher_name")
                    resume_checkpoint = bool(payload.get("resume_checkpoint", True))
                    raw_units = payload.get("unit_ids")
                    unit_ids = tuple(str(u) for u in raw_units) if isinstance(raw_units, list) and raw_units else None
                    with teacher_lock:
                        state_doc = teacher.start_lesson(
                            profile_id,
                            unit_ids=unit_ids,
                            piece_id=str(piece_id) if piece_id else None,
                            start_step_id=str(start_step_id) if start_step_id else None,
                            teacher_name=str(teacher_name) if teacher_name else None,
                            resume_checkpoint=resume_checkpoint,
                        )
                    self._write_json(HTTPStatus.OK, {"teacher": state_doc})
                except (KeyError, TypeError, ValueError) as exc:
                    self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/teacher/event":
                try:
                    profile_id = str(payload.get("profile_id") or "learner_1")
                    with teacher_lock:
                        state_doc = teacher.handle_event(profile_id, payload)
                    self._write_json(HTTPStatus.OK, {"teacher": state_doc})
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

            stop_evt = threading.Event()
            with sse_lock:
                active_sse_stops.append(stop_evt)
                # Cap simultaneous SSE streams so multiple browser tabs never exhaust Chrome's 6-socket HTTP/1.1 limit!
                while len(active_sse_stops) > max_sse_clients:
                    oldest = active_sse_stops.pop(0)
                    oldest.set()

            sub = bridge.subscribe()
            keepalive_ticks = 0
            try:
                while not stop_evt.is_set():
                    try:
                        msg = sub.get(timeout=0.5)
                        if stop_evt.is_set():
                            break
                        frame = f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(frame)
                        self.wfile.flush()
                        keepalive_ticks = 0
                    except queue.Empty:
                        keepalive_ticks += 1
                        if keepalive_ticks >= 20:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                            keepalive_ticks = 0
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                with sse_lock:
                    if stop_evt in active_sse_stops:
                        active_sse_stops.remove(stop_evt)
                bridge.unsubscribe(sub)
                self.close_connection = True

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
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def _write_file(self, path: Path) -> None:
            body = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", _guess_content_type(path))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

    return MentorWebHandler


class _QuietMentorHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that suppresses harmless browser keep-alive disconnects (WinError 10053/10054)."""

    def handle_error(self, request: object, client_address: object) -> None:
        import sys

        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        if isinstance(exc, OSError) and getattr(exc, "winerror", None) in {10053, 10054}:
            return
        super().handle_error(request, client_address)


def create_mentor_web_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    pieces: Sequence[PieceV1] | None = None,
    midi_bridge: MidiBridgeService | None = None,
    profile_store: ProfileStoreV1 | None = None,
) -> ThreadingHTTPServer:
    """Create a loopback-bound ThreadingHTTPServer instance."""
    safe_host = validate_loopback_host(host)
    server = _QuietMentorHTTPServer(
        (safe_host, port),
        create_mentor_web_handler(pieces=pieces, midi_bridge=midi_bridge, profile_store=profile_store),
    )
    server.daemon_threads = True
    return server


def run_mentor_web_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> None:
    bridge = MidiBridgeService()
    store = ProfileStoreV1()
    server = create_mentor_web_server(host=host, port=port, midi_bridge=bridge, profile_store=store)
    bound_host, bound_port = server.server_address[:2]
    print(f"Music Mentor V1.3 (Phase D) listening on http://{bound_host}:{bound_port} (loopback only)")
    try:
        server.serve_forever()
    finally:
        bridge.disconnect()
        server.server_close()
