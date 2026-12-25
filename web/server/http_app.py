"""Pure-stdlib HTTP REST + Server-Sent Events (SSE) server for the web playable arena."""

from __future__ import annotations

import json
import mimetypes
import queue
from collections.abc import Mapping
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.experiments.scenario import scenario_to_toml

from web.server.builder import (
    builder_schema,
    preview_character,
    preview_cover,
    preview_scenario,
)
from web.server.catalog import (
    catalog,
    get_builtin_build,
    get_builtin_scenario_spec,
    scenario_from_match_spec,
)
from web.server.library import (
    export_character_json,
    export_character_toml,
    export_scenario_json,
    export_scenario_zip,
    parse_imported_character,
    parse_imported_scenario,
)
from web.server.match import Room, RoomError, RoomManager
from web.server.tabletop import TabletopError, TabletopRoom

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
        if (
            not clean
            or clean.startswith("room/")
            or clean == "characters"
            or clean.startswith("characters/")
            or clean == "scenarios"
            or clean.startswith("scenarios/")
        ):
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
                self._send_json(catalog(self.server.manager.library))
                return
            if path == "/api/builder/schema":
                self._send_json(builder_schema(qs.get("ruleset")))
                return
            if path.startswith("/api/builds/"):
                bname = unquote(path.removeprefix("/api/builds/").strip("/"))
                self._send_json(get_builtin_build(bname))
                return
            if path == "/api/characters":
                self._send_json({"characters": self.server.manager.library.list_characters()})
                return
            if path.startswith("/api/characters/"):
                tail = path.removeprefix("/api/characters/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                cid = parts[0]
                lib = self.server.manager.library
                try:
                    rec = lib.get_character(cid)
                except KeyError as exc:
                    raise RoomError(f"character {cid!r} not found", 404) from exc
                if len(parts) == 1:
                    self._send_json(rec)
                    return
                if len(parts) == 2 and parts[1] == "export":
                    fmt = qs.get("format", "json").lower()
                    if fmt == "toml":
                        text = export_character_toml(rec).encode("utf-8")
                        self._send_bytes(
                            text,
                            status=200,
                            content_type="application/toml; charset=utf-8",
                            extra_headers={
                                "Content-Disposition": f'attachment; filename="{cid}.toml"'
                            },
                        )
                    else:
                        blob = (
                            json.dumps(export_character_json(rec), indent=2) + "\n"
                        ).encode("utf-8")
                        self._send_bytes(
                            blob,
                            status=200,
                            content_type="application/json; charset=utf-8",
                            extra_headers={
                                "Content-Disposition": f'attachment; filename="{cid}.json"'
                            },
                        )
                    return
                self._send_json({"error": "unknown API route"}, status=404)
                return
            if path == "/api/scenarios":
                self._send_json({"scenarios": self.server.manager.library.list_scenarios()})
                return
            if path.startswith("/api/scenarios/builtin/"):
                bid = unquote(path.removeprefix("/api/scenarios/builtin/").strip("/"))
                self._send_json(get_builtin_scenario_spec(bid))
                return
            if path.startswith("/api/scenarios/"):
                tail = path.removeprefix("/api/scenarios/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                sid = parts[0]
                lib = self.server.manager.library
                try:
                    rec = lib.get_scenario(sid)
                except KeyError as exc:
                    raise RoomError(f"scenario {sid!r} not found", 404) from exc
                if len(parts) == 1:
                    self._send_json(rec)
                    return
                if len(parts) == 2 and parts[1] == "export":
                    fmt = qs.get("format", "json").lower()
                    if fmt == "toml":
                        sc, _ = scenario_from_match_spec(rec["spec"], lib)
                        text = scenario_to_toml(sc).encode("utf-8")
                        self._send_bytes(
                            text,
                            status=200,
                            content_type="application/toml; charset=utf-8",
                            extra_headers={
                                "Content-Disposition": f'attachment; filename="{sid}.toml"'
                            },
                        )
                    elif fmt == "zip":
                        sc, _ = scenario_from_match_spec(rec["spec"], lib)
                        custom_ids: set[str] = set()
                        for entry in rec["spec"].get("combatants", []):
                            bref = entry.get("build")
                            if isinstance(bref, str) and bref.startswith("custom:"):
                                custom_ids.add(bref.removeprefix("custom:"))
                            elif isinstance(bref, dict):
                                custom_ids.add(
                                    str(bref.get("name") or f"{entry.get('id', 'unit')}_build")
                                )
                        data = export_scenario_zip(sc, custom_ids)
                        self._send_bytes(
                            data,
                            status=200,
                            content_type="application/zip",
                            extra_headers={
                                "Content-Disposition": f'attachment; filename="{sid}_bundle.zip"'
                            },
                        )
                    else:
                        blob = (
                            json.dumps(export_scenario_json(rec, lib), indent=2) + "\n"
                        ).encode("utf-8")
                        self._send_bytes(
                            blob,
                            status=200,
                            content_type="application/json; charset=utf-8",
                            extra_headers={
                                "Content-Disposition": f'attachment; filename="{sid}.json"'
                            },
                        )
                    return
                self._send_json({"error": "unknown API route"}, status=404)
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
                if len(parts) == 2 and parts[1] == "spec":
                    room = self.server.manager.get(room_id)
                    self._send_json(room.export_editor_spec())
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
        except (RoomError, TabletopError) as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except (ConfigError, BudgetError) as exc:
            self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            lib = self.server.manager.library

            if path == "/api/characters/preview":
                self._send_json(preview_character(body))
                return
            if path == "/api/characters/import":
                raw_text = body.get("text")
                raw_in: Mapping[str, Any] | str = raw_text if isinstance(raw_text, str) else body
                fname = str(body["filename"]) if body.get("filename") else None
                parsed_c = parse_imported_character(raw_in, filename=fname)
                if body.get("save") is False:
                    self._send_json(parsed_c)
                    return
                # Allocate a fresh id if an imported id already exists (unless overwrite=True)
                target_cid: str | None = None
                if parsed_c.get("id") and (
                    bool(body.get("overwrite")) or not lib.has_character(str(parsed_c["id"]))
                ):
                    target_cid = str(parsed_c["id"])
                else:
                    parsed_c.pop("id", None)
                saved = lib.save_character(parsed_c, cid=target_cid)
                self._send_json(saved, status=201)
                return
            if path == "/api/characters":
                prev = preview_character(body)
                if not prev["valid"]:
                    raise RoomError("; ".join(prev["errors"]), 400)
                saved = lib.save_character(body)
                self._send_json(saved, status=201)
                return

            if path == "/api/scenarios/preview":
                self._send_json(preview_scenario(body, lib))
                return
            if path == "/api/scenarios/cover":
                self._send_json(preview_cover(body))
                return
            if path == "/api/scenarios/import":
                raw_text_s = body.get("text")
                raw_in_s: Mapping[str, Any] | str = (
                    raw_text_s if isinstance(raw_text_s, str) else body
                )
                fname = str(body["filename"]) if body.get("filename") else None
                parsed_s, bundled_chars = parse_imported_scenario(raw_in_s, filename=fname)
                imported_chars: list[str] = []
                if bool(body.get("import_bundled", True)):
                    for bcid, bdata in bundled_chars.items():
                        if not lib.has_character(bcid) or bool(body.get("overwrite_bundled")):
                            lib.save_character(bdata, cid=bcid)
                            imported_chars.append(bcid)
                if body.get("save") is False:
                    self._send_json(
                        {"scenario": parsed_s, "imported_characters": imported_chars}
                    )
                    return
                target_sid: str | None = None
                if parsed_s.get("id") and (
                    bool(body.get("overwrite")) or not lib.has_scenario(str(parsed_s["id"]))
                ):
                    target_sid = str(parsed_s["id"])
                else:
                    parsed_s.pop("id", None)
                saved_s = lib.save_scenario(parsed_s, sid=target_sid)
                self._send_json(
                    {**saved_s, "imported_characters": imported_chars},
                    status=201,
                )
                return
            if path == "/api/scenarios":
                prev_s = preview_scenario(body, lib)
                if not prev_s["valid"]:
                    raise RoomError("; ".join(prev_s["errors"]), 400)
                saved_s = lib.save_scenario(body)
                self._send_json(saved_s, status=201)
                return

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
                    precast_arg: list[str] | None = None
                    if "precast_spells" in body:
                        raw_pc = body.get("precast_spells")
                        if not isinstance(raw_pc, list):
                            raise RoomError("precast_spells must be a list")
                        precast_arg = [str(s) for s in raw_pc]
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
                        precast_spells=precast_arg,
                        requester_id=pid,
                    )
                    self._send_json(snap)
                    return

                if action == "tabletop":
                    if not isinstance(room, TabletopRoom):
                        raise RoomError("tabletop actions require a tabletop room", 400)
                    gm = bool(body.get("gm", False))
                    self._send_json(room.apply_action(pid, body, gm=gm))
                    return

                if action == "undo":
                    mode = str(body.get("mode") or "human")
                    self._send_json(room.undo(pid, mode=mode))
                    return

                if not isinstance(room, Room):
                    raise RoomError(f"action {action!r} is not used in tabletop rooms", 400)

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
        except (RoomError, TabletopError) as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except (ConfigError, BudgetError) as exc:
            self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            lib = self.server.manager.library
            if path.startswith("/api/characters/"):
                tail = path.removeprefix("/api/characters/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                if len(parts) == 1:
                    cid = parts[0]
                    prev = preview_character(body)
                    if not prev["valid"]:
                        raise RoomError("; ".join(prev["errors"]), 400)
                    saved = lib.save_character(body, cid=cid)
                    self._send_json(saved)
                    return
            if path.startswith("/api/scenarios/"):
                tail = path.removeprefix("/api/scenarios/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                if len(parts) == 1:
                    sid = parts[0]
                    prev_s = preview_scenario(body, lib)
                    if not prev_s["valid"]:
                        raise RoomError("; ".join(prev_s["errors"]), 400)
                    saved_s = lib.save_scenario(body, sid=sid)
                    self._send_json(saved_s)
                    return
            self._send_json({"error": "unknown API route"}, status=404)
        except (RoomError, TabletopError) as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except (ConfigError, BudgetError) as exc:
            self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            lib = self.server.manager.library
            if path.startswith("/api/characters/"):
                tail = path.removeprefix("/api/characters/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                if len(parts) == 1:
                    cid = parts[0]
                    try:
                        lib.delete_character(cid)
                    except KeyError as exc:
                        raise RoomError(f"character {cid!r} not found", 404) from exc
                    self._send_json({"deleted": cid})
                    return
            if path.startswith("/api/scenarios/"):
                tail = path.removeprefix("/api/scenarios/").strip("/")
                parts = [unquote(p) for p in tail.split("/")]
                if len(parts) == 1:
                    sid = parts[0]
                    try:
                        lib.delete_scenario(sid)
                    except KeyError as exc:
                        raise RoomError(f"scenario {sid!r} not found", 404) from exc
                    self._send_json({"deleted": sid})
                    return
            self._send_json({"error": "unknown API route"}, status=404)
        except (RoomError, TabletopError) as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except (ConfigError, BudgetError) as exc:
            self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:
            self._send_json({"error": f"internal error: {exc}"}, status=500)
