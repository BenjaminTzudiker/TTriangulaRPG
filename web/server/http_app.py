"""Pure-stdlib HTTP REST + Server-Sent Events (SSE) server for the web playable arena."""

from __future__ import annotations

import json
import mimetypes
import queue
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from web.server.catalog import catalog
from web.server.match import RoomError, RoomManager

CLIENT_DIR = Path(__file__).resolve().parents[1] / "client"

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


class ArenaHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        manager: RoomManager,
        client_dir: Path = CLIENT_DIR,
        quiet: bool = False,
    ) -> None:
        self.manager = manager
        self.client_dir = client_dir.resolve()
        self.quiet = quiet
        super().__init__(server_address, ArenaHandler)


class ArenaHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: ArenaHTTPServer

    def log_message(self, format: str, *args: object) -> None:
        if not self.server.quiet:
            super().log_message(format, *args)

    # --- helpers ---------------------------------------------------------------------

    def _send_bytes(
        self,
        body: bytes,
        *,
        status: int = 200,
        content_type: str = "application/json; charset=utf-8",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Any, *, status: int = 200) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._send_bytes(body, status=status)

    def _read_json(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if not raw_len:
            return {}
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise RoomError("invalid Content-Length", 400) from exc
        if length < 0:
            raise RoomError("invalid Content-Length", 400)
        if length > 1_000_000:
            raise RoomError("request body too large", 413)
        raw = self.rfile.read(length)
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RoomError(f"invalid JSON body: {exc}", 400) from exc
        if not isinstance(data, dict):
            raise RoomError("JSON body must be an object", 400)
        return data

    def _query(self, raw_query: str) -> dict[str, str]:
        parsed = parse_qs(raw_query, keep_blank_values=False)
        return {k: v[0] for k, v in parsed.items() if v}

    # --- static files ----------------------------------------------------------------

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/")
        if not clean or clean.startswith("room/"):
            clean = "index.html"
        target = (self.server.client_dir / clean).resolve()
        try:
            target.relative_to(self.server.client_dir)
        except ValueError:
            self._send_json({"error": "forbidden"}, status=403)
            return
        if not target.is_file():
            self._send_json({"error": f"not found: {rel_path}"}, status=404)
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if ctype is None:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype = f"{ctype}; charset=utf-8"
        self._send_bytes(target.read_bytes(), status=200, content_type=ctype)

    # --- SSE stream ------------------------------------------------------------------

    def _serve_sse(self, room_id: str, player_id: str | None, gm: bool) -> None:
        room = self.server.manager.get(room_id)
        sub = room.subscribe()
        self.close_connection = True
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            def push_snapshot() -> None:
                snap = room.snapshot(player_id, gm=gm)
                rev = snap["room"]["revision"]
                blob = json.dumps(snap, separators=(",", ":"))
                chunk = f"id: {rev}\nevent: snapshot\ndata: {blob}\n\n".encode()
                self.wfile.write(chunk)
                self.wfile.flush()

            push_snapshot()
            while True:
                try:
                    sub.get(timeout=10.0)
                    # Drain coalesced notifications so we send one fresh snapshot.
                    while True:
                        try:
                            sub.get_nowait()
                        except queue.Empty:
                            break
                    push_snapshot()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return
        finally:
            room.unsubscribe(sub)

    # --- HTTP verbs ------------------------------------------------------------------

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = self._query(parsed.query)
        try:
            if path == "/api/health":
                self._send_json({"ok": True})
                return
            if path == "/api/catalog":
                self._send_json(catalog())
                return
            if path == "/api/rooms":
                self._send_json({"rooms": self.server.manager.list_rooms()})
                return
            if path.startswith("/api/rooms/"):
                parts = path.removeprefix("/api/rooms/").strip("/").split("/")
                room_id = parts[0]
                player_id = qs.get("player_id")
                gm = qs.get("gm", "").lower() in ("1", "true", "yes")
                if len(parts) == 1:
                    room = self.server.manager.get(room_id)
                    self._send_json(room.snapshot(player_id, gm=gm))
                    return
                if len(parts) == 2 and parts[1] == "stream":
                    self._serve_sse(room_id, player_id, gm)
                    return
                if len(parts) == 2 and parts[1] == "cover":
                    room = self.server.manager.get(room_id)
                    try:
                        cx = int(qs["x"])
                        cy = int(qs["y"])
                    except (KeyError, ValueError) as exc:
                        raise RoomError("x and y integer query params are required", 400) from exc
                    self._send_json(room.cover_from_cell(cx, cy))
                    return
                if len(parts) == 2 and parts[1] == "result":
                    room = self.server.manager.get(room_id)
                    if qs.get("format") == "session":
                        text = room.export_session_jsonl().encode("utf-8")
                        self._send_bytes(
                            text,
                            status=200,
                            content_type="application/x-ndjson; charset=utf-8",
                            extra_headers={
                                "Content-Disposition": (
                                    f'attachment; filename="session_{room_id}.jsonl"'
                                )
                            },
                        )
                    else:
                        self._send_json(room.export_result())
                    return
                self._send_json({"error": "unknown API route"}, status=404)
                return
            self._serve_static(path)
        except RoomError as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            if path == "/api/rooms":
                room = self.server.manager.create(body)
                pid = str(body["player_id"]) if body.get("player_id") else None
                self._send_json(room.snapshot(pid), status=201)
                return

            if path.startswith("/api/rooms/"):
                parts = path.removeprefix("/api/rooms/").strip("/").split("/")
                if len(parts) != 2:
                    self._send_json({"error": "unknown API route"}, status=404)
                    return
                room_id, action = parts
                room = self.server.manager.get(room_id)
                pid = str(body["player_id"]) if body.get("player_id") else None

                if action == "join":
                    if not pid:
                        raise RoomError("missing player_id")
                    name = str(body.get("name") or "Player")
                    self._send_json(room.join(pid, name))
                    return

                if action == "seat":
                    cid = str(body.get("combatant_id") or "")
                    if not cid:
                        raise RoomError("missing combatant_id")
                    snap = room.update_seat(
                        cid,
                        controller=str(body["controller"]) if body.get("controller") else None,
                        player_id=(
                            str(body["assign_player_id"])
                            if body.get("assign_player_id")
                            else (
                                pid
                                if body.get("claim")
                                else None
                            )
                        ),
                        clear_player=bool(body.get("release", False)),
                        ai_agent=body.get("ai_agent"),
                        auto_pass_off_turn=(
                            bool(body["auto_pass_off_turn"])
                            if "auto_pass_off_turn" in body
                            else None
                        ),
                        requester_id=pid,
                    )
                    self._send_json(snap)
                    return

                if action == "start":
                    self._send_json(room.start(pid))
                    return

                if action == "answer":
                    raw_batch = body.get("batch")
                    items = raw_batch if isinstance(raw_batch, list) else [body]
                    sec = float(body["seconds"]) if body.get("seconds") is not None else None
                    self._send_json(room.submit_answer(pid, items, seconds=sec))
                    return

                if action == "dash":
                    dash_act = str(body.get("action") or "")
                    who = str(body["who"]) if body.get("who") else None
                    raw_ans = body.get("answer")
                    ans_map = raw_ans if isinstance(raw_ans, dict) else None
                    sec = float(body["seconds"]) if body.get("seconds") is not None else None
                    self._send_json(
                        room.dash_intent(pid, dash_act, who=who, answer=ans_map, seconds=sec)
                    )
                    return

                if action == "undo":
                    mode = str(body.get("mode") or "human")
                    self._send_json(room.undo(pid, mode=mode))
                    return

                if action == "step_ai":
                    self._send_json(room.step_ai_once(pid))
                    return

                if action == "settings":
                    delay = (
                        int(body["ai_delay_ms"])
                        if body.get("ai_delay_ms") is not None
                        else None
                    )
                    room.update_settings(ai_delay_ms=delay)
                    self._send_json(room.snapshot(pid))
                    return

            self._send_json({"error": "unknown API route"}, status=404)
        except RoomError as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)
