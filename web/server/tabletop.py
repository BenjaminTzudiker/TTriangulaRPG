"""Rules-free multiplayer Tabletop Sandbox room state, persistence, and debounced game log.

Unlike `Room` (which replays deterministic `stamina_engine` battles), `TabletopRoom` enforces
zero rules: players freely drag miniatures on the grid, manage stamina via physical tokens,
draggable paperclips on a number line, or manual numbers, roll raw dice, track HP/escalation/
conditions manually, and read `sim/`-derived prefilled character sheet reference tables.
"""

from __future__ import annotations

import contextlib
import copy
import json
import math
import os
import queue
import random
import secrets
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stamina_engine.experiments.scenario import Scenario
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.los import cover, terrain_cover
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import CombatProfile, derive

from web.server.catalog import scenario_from_match_spec
from web.server.library import CustomLibrary, build_from_sanitized
from web.server.protocol import battlefield_wire, tabletop_sheet

# Logical coordinate space for the freeform Token Paper Mat (scaled cleanly to any viewport).
TOKEN_MAT_W = 640
TOKEN_MAT_H = 332
TOKEN_RADIUS = 11

BOX_COLORS = ("teal", "slate", "amber", "violet", "crimson", "blue", "emerald", "gold")
VALID_TRACKER_MODES = ("tokens", "paperclips", "numbers")
VALID_DICE_SIDES = (4, 6, 8, 10, 12, 20, 100)


class TabletopError(Exception):
    """Error raised for invalid Tabletop Sandbox actions (shares status/message shape)."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass
class TabletopSeat:
    combatant_id: str
    team: str
    player_id: str | None = None  # None = shared/hotseat (anyone can manipulate)

    def to_dict(self) -> dict[str, Any]:
        return {
            "combatant_id": self.combatant_id,
            "team": self.team,
            "controller": "human",
            "player_id": self.player_id,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> TabletopSeat:
        return cls(
            combatant_id=str(d["combatant_id"]),
            team=str(d.get("team", "A")),
            player_id=str(d["player_id"]) if d.get("player_id") else None,
        )


def _starter_token_boxes() -> list[dict[str, Any]]:
    """5 starter editable trays on the freeform token paper mat (incl. Injured box)."""
    return [
        {"id": "ready", "label": "Ready", "color": "teal", "x": 12, "y": 12, "w": 304, "h": 172},
        {"id": "spent", "label": "Spent", "color": "slate", "x": 326, "y": 12, "w": 302, "h": 172},
        {"id": "held", "label": "Held", "color": "amber", "x": 12, "y": 194, "w": 198, "h": 126},
        {
            "id": "returning",
            "label": "Returning",
            "color": "violet",
            "x": 220,
            "y": 194,
            "w": 198,
            "h": 126,
        },
        {
            "id": "injured",
            "label": "Injured",
            "color": "crimson",
            "x": 428,
            "y": 194,
            "w": 200,
            "h": 126,
        },
    ]


def _layout_tokens_in_box(
    count: int,
    box: Mapping[str, Any],
    *,
    color: str = "teal",
    prefix: str = "tok",
) -> list[dict[str, Any]]:
    """Arrange `count` tokens in slightly diagonal, nearly vertical lines of 5 inside `box`
    so players can count groups of 5 by eye and drag-select exact counts effortlessly."""
    bx = float(box["x"])
    by = float(box["y"])
    bw = float(box["w"])
    bh = float(box["h"])
    r = float(TOKEN_RADIUS)
    per_col = 5
    min_dist = 2.0 * r + 1.5  # 23.5 logical units (crisp non-overlapping gap)

    header_h = 26.0
    top_y = by + header_h + r + 3.0
    bot_y = by + bh - r - 4.0
    avail_h = max(12.0, bot_y - top_y)
    step_y = min(24.0, avail_h / float(per_col - 1))
    if step_y >= min_dist:
        dx_diag = 5.5  # ~13° off vertical: distinct X & Y per token in the group of 5
    else:
        dx_diag = max(5.5, math.sqrt(max(0.0, min_dist * min_dist - step_y * step_y)))

    pad_x = r + 7.0
    group_w = (per_col - 1) * dx_diag
    num_cols = max(1, (count + per_col - 1) // per_col)
    col_step = max(34.0, group_w + 25.0)
    if num_cols > 1:
        usable_span = max(16.0, bw - 2.0 * pad_x - group_w)
        col_step = min(col_step, max(18.0, usable_span / float(num_cols - 1)))

    min_x = bx + r + 3.0
    max_x = max(min_x, bx + bw - r - 3.0)
    min_y = by + header_h + r
    max_y = max(min_y, by + bh - r - 3.0)

    tokens: list[dict[str, Any]] = []
    for idx in range(count):
        col, row = divmod(idx, per_col)
        tx = _clamp(bx + pad_x + col * col_step + row * dx_diag, min_x, max_x)
        ty = _clamp(top_y + row * step_y, min_y, max_y)
        tokens.append(
            {
                "id": f"{prefix}_{idx + 1}",
                "x": round(tx, 1),
                "y": round(ty, 1),
                "color": color,
                "label": "",
            }
        )
    return tokens


def _starter_tokens_state(stamina_max: int) -> dict[str, Any]:
    boxes = _starter_token_boxes()
    tokens = _layout_tokens_in_box(max(0, stamina_max), boxes[0], color="teal", prefix="t")
    return {
        "width": TOKEN_MAT_W,
        "height": TOKEN_MAT_H,
        "show_counts": False,
        "boxes": boxes,
        "tokens": tokens,
    }


def _starter_paperclips_state(stamina_max: int, hp_max: int) -> dict[str, Any]:
    max_tick = max(24, stamina_max + 4)
    return {
        "max_tick": max_tick,
        "esc_max_tick": 10,
        "show_delta": False,
        "hp_track_enabled": True,
        "clips": [
            {
                "id": "ready",
                "label": "Ready",
                "color": "teal",
                "value": stamina_max,
                "edge": "top",
            },
            {
                "id": "max",
                "label": "Max",
                "color": "crimson",
                "value": stamina_max,
                "edge": "top",
            },
            {
                "id": "held",
                "label": "Held",
                "color": "amber",
                "value": 0,
                "edge": "bottom",
            },
            {
                "id": "returning",
                "label": "Ret",
                "color": "violet",
                "value": 0,
                "edge": "bottom",
            },
        ],
        "hp_clips": [
            {
                "id": "hp",
                "label": "HP",
                "color": "crimson",
                "value": hp_max,
                "edge": "top",
            }
        ],
        "esc_clips": [
            {
                "id": "esc",
                "label": "Esc",
                "color": "amber",
                "value": 0,
                "edge": "top",
            }
        ],
    }


def _starter_numbers_state(stamina_max: int) -> dict[str, Any]:
    return {
        "ready": stamina_max,
        "max_stam": stamina_max,
        "held": 0,
        "returning": 0,
        "hold_notes": "",
        "notes": "",
    }


def _box_for_point(
    boxes: list[dict[str, Any]], x: float, y: float
) -> dict[str, Any] | None:
    """Return the topmost box containing `(x, y)` (purely geometric; None = open paper)."""
    for idx in range(len(boxes) - 1, -1, -1):
        box = boxes[idx]
        bx = float(box["x"])
        by = float(box["y"])
        bw = float(box["w"])
        bh = float(box["h"])
        if bx <= x <= bx + bw and by <= y <= by + bh:
            return box
    return None


def _box_counts(tokens_state: Mapping[str, Any]) -> dict[str, int]:
    boxes = list(tokens_state.get("boxes", []))
    counts: dict[str, int] = {str(b["id"]): 0 for b in boxes}
    loose = 0
    for tok in tokens_state.get("tokens", []):
        hit = _box_for_point(boxes, float(tok["x"]), float(tok["y"]))
        if hit is not None:
            counts[str(hit["id"])] += 1
        else:
            loose += 1
    counts["_loose"] = loose
    return counts


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _signed_delta(delta: int) -> str:
    if delta > 0:
        return f"+{delta}"
    return str(delta)


def _auto_spawn(
    idx: int,
    field_w: int,
    field_h: int,
    used: set[tuple[int, int]],
    walkable_fn: Any,
) -> list[int]:
    """Pick a clean unoccupied walkable cell when a scenario doesn't assign spawns."""
    for y in range(1, max(2, field_h - 1)):
        for x in range(1, max(2, field_w - 1)):
            if (x, y) not in used and walkable_fn((x, y)):
                used.add((x, y))
                return [x, y]
    for y in range(field_h):
        for x in range(field_w):
            if (x, y) not in used and walkable_fn((x, y)):
                used.add((x, y))
                return [x, y]
    return [min(idx, max(0, field_w - 1)), 0]


def _build_combatant_entry(
    cid: str,
    team: str,
    profile: CombatProfile,
    sheet: dict[str, Any],
    *,
    pos: list[int] | None,
    loadout: str = "",
    build_ref: Any = None,
) -> dict[str, Any]:
    active_lo = loadout if loadout in sheet["loadouts"] else str(sheet["default_loadout"])
    hp_max = int(sheet["hp_max"])
    stam_max = int(sheet["stamina_max_full"])
    return {
        "id": cid,
        "team": team,
        "build": profile.build,
        "build_ref": build_ref if build_ref is not None else profile.build,
        "level": profile.level,
        "pos": pos,
        "active_loadout": active_lo,
        "hp": hp_max,
        "hp_max": hp_max,
        "hp_death": sheet["hp_death"],
        "escalation": 0,
        "conditions": [],
        "tracker_mode": "tokens",
        "tokens_state": _starter_tokens_state(stam_max),
        "paperclips_state": _starter_paperclips_state(stam_max, hp_max),
        "numbers_state": _starter_numbers_state(stam_max),
        "sheet": sheet,
    }


def _normalized_map_text(field: Any) -> str:
    return "\n".join(field.rows)


class TabletopRoom:
    """One multiplayer rules-free Tabletop Sandbox room with SSE broadcast & debounced log."""

    room_type: str = "tabletop"
    MAX_UNDO = 50
    MAX_LOG = 400
    MAX_DICE_HISTORY = 40

    def __init__(
        self,
        room_id: str,
        title: str,
        spec: dict[str, Any],
        scenario: Scenario,
        seed: int,
        *,
        data_dir: Path | None = None,
        library: CustomLibrary | None = None,
        creator_id: str | None = None,
        creator_name: str | None = None,
        debounce_seconds: float = 1.5,
        _restored: Mapping[str, Any] | None = None,
    ) -> None:
        self.room_id = room_id
        self.title = title
        self.spec = copy.deepcopy(spec)
        self.scenario = scenario
        self.seed = seed
        self.data_dir = data_dir
        self._library = library
        self.debounce_seconds = debounce_seconds
        self.created_at = (
            float(_restored["created_at"])
            if _restored and "created_at" in _restored
            else time.time()
        )
        self.lock = threading.RLock()
        self._subscribers: list[queue.Queue[int]] = []
        self._rng = random.Random()
        self.revision = 1
        self.phase = "active"  # Tabletop rooms are immediately playable!
        self.players: dict[str, str] = {}
        self.seats: dict[str, TabletopSeat] = {}
        self._open_log: dict[tuple[str, ...], dict[str, Any]] = {}
        self._undo_stack: list[dict[str, Any]] = []
        self._log_seq = 0
        self._pings: list[dict[str, Any]] = []

        self.round: int = 1
        self.turn_of: str | None = None
        self.initiative: list[dict[str, Any]] = []
        self.combatants: dict[str, dict[str, Any]] = {}
        self.combatant_order: list[str] = []
        self.dice_history: list[dict[str, Any]] = []
        self.log: list[dict[str, Any]] = []

        if _restored is not None:
            self._restore_locked(_restored)
        else:
            self._init_fresh_locked(creator_id, creator_name)
            self._save_locked()

    # --- initialization & persistence ------------------------------------------------

    def _init_fresh_locked(
        self, creator_id: str | None, creator_name: str | None
    ) -> None:
        if creator_id:
            self.players[creator_id] = (creator_name or "Player").strip()[:28] or "Player"
        field = self.scenario.battlefield
        used: set[tuple[int, int]] = set()
        raw_combs = self.spec.get("combatants")
        raw_by_id = {
            str(e["id"]): e
            for e in (raw_combs if isinstance(raw_combs, list) else [])
            if isinstance(e, Mapping) and e.get("id")
        }
        for idx, cs in enumerate(self.scenario.combatants):
            prof = derive(cs.build, self.scenario.rules)
            sheet = tabletop_sheet(prof, self.scenario.rules)
            pos: list[int] | None = None
            if field is not None:
                if cs.pos is not None and field.in_bounds(cs.pos):
                    pos = [cs.pos[0], cs.pos[1]]
                    used.add(cs.pos)
                else:
                    pos = _auto_spawn(idx, field.width, field.height, used, field.walkable)
            raw_e = raw_by_id.get(cs.id, {})
            bref = raw_e.get("build") if isinstance(raw_e, Mapping) else cs.build.name
            entry = _build_combatant_entry(
                cs.id,
                cs.team,
                prof,
                sheet,
                pos=pos,
                loadout=cs.loadout or "",
                build_ref=bref,
            )
            self.combatants[cs.id] = entry
            self.combatant_order.append(cs.id)
            self.seats[cs.id] = TabletopSeat(cs.id, cs.team, player_id=None)
            self.initiative.append({"id": cs.id, "roll": None})

        if self.combatant_order:
            self.turn_of = self.combatant_order[0]
        self._append_log_locked(
            by="System",
            actor=None,
            kind="system",
            summary=(
                f"Tabletop Sandbox opened ({self.scenario.name}, {self.scenario.rules.name}, "
                "no rules enforced)."
            ),
        )

    def _restore_locked(self, data: Mapping[str, Any]) -> None:
        self.players = {str(k): str(v) for k, v in dict(data.get("players", {})).items()}
        self.seats = {
            str(k): TabletopSeat.from_dict(v)
            for k, v in dict(data.get("seats", {})).items()
            if isinstance(v, Mapping)
        }
        self.round = int(data.get("round", 1))
        self.turn_of = str(data["turn_of"]) if data.get("turn_of") else None
        self.initiative = [
            {"id": str(x["id"]), "roll": x.get("roll")}
            for x in list(data.get("initiative", []))
            if isinstance(x, Mapping) and x.get("id")
        ]
        self.combatant_order = [str(x) for x in list(data.get("combatant_order", []))]
        self.dice_history = list(data.get("dice_history", []))[-self.MAX_DICE_HISTORY :]
        self.log = list(data.get("log", []))[-self.MAX_LOG :]
        self._log_seq = int(data.get("log_seq", len(self.log)))

        # Rebuild immutable prefilled sheets from `sim/` so upgrades stay fresh while
        # restoring all user-edited tokens, paperclips, numbers, positions, HP, and escalation.
        scen_by_id = {c.id: c for c in self.scenario.combatants}
        saved_combs = dict(data.get("combatants", {}))
        for cid in list(self.combatant_order):
            raw = saved_combs.get(cid)
            if not isinstance(raw, Mapping):
                continue
            prof = self._derive_for_restore(cid, raw, scen_by_id)
            sheet = tabletop_sheet(prof, self.scenario.rules)
            restored = copy.deepcopy(dict(raw))
            ps = restored.get("paperclips_state")
            if isinstance(ps, dict):
                ps.setdefault("esc_max_tick", 10)
                ps.setdefault(
                    "esc_clips",
                    [
                        {
                            "id": "esc",
                            "label": "Esc",
                            "color": "amber",
                            "value": int(restored.get("escalation", 0)),
                            "edge": "top",
                        }
                    ],
                )
            restored["sheet"] = sheet
            self.combatants[cid] = restored
            if cid not in self.seats:
                self.seats[cid] = TabletopSeat(cid, str(restored.get("team", "A")))

    def _derive_for_restore(
        self,
        cid: str,
        raw: Mapping[str, Any],
        scen_by_id: Mapping[str, Any],
    ) -> CombatProfile:
        if cid in scen_by_id:
            return derive(scen_by_id[cid].build, self.scenario.rules)
        bref = raw.get("build_ref") or raw.get("build")
        if isinstance(bref, str) and bref.startswith("custom:") and self._library is not None:
            rec = self._library.get_character(bref.removeprefix("custom:"))
            return derive(build_from_sanitized(rec["id"], rec["build"]), self.scenario.rules)
        if isinstance(bref, Mapping):
            return derive(
                build_from_sanitized(str(bref.get("name", cid)), bref), self.scenario.rules
            )
        return derive(load_build(str(bref or "l1_sample")), self.scenario.rules)

    def _state_for_undo_locked(self) -> dict[str, Any]:
        """Lightweight deep snapshot (excluding immutable sheets) for Undo."""
        combs = {
            cid: {k: v for k, v in c.items() if k != "sheet"}
            for cid, c in self.combatants.items()
        }
        return copy.deepcopy(
            {
                "round": self.round,
                "turn_of": self.turn_of,
                "initiative": self.initiative,
                "combatant_order": self.combatant_order,
                "combatants": combs,
                "seats": {k: v.to_dict() for k, v in self.seats.items()},
            }
        )

    def _push_undo_locked(self) -> None:
        self._undo_stack.append(self._state_for_undo_locked())
        if len(self._undo_stack) > self.MAX_UNDO:
            del self._undo_stack[: len(self._undo_stack) - self.MAX_UNDO]

    def _save_locked(self) -> None:
        if self.data_dir is None:
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        combs_persist = {
            cid: {k: v for k, v in c.items() if k != "sheet"}
            for cid, c in self.combatants.items()
        }
        payload = {
            "v": 1,
            "room_type": "tabletop",
            "room_id": self.room_id,
            "title": self.title,
            "seed": self.seed,
            "created_at": self.created_at,
            "spec": self.spec,
            "players": self.players,
            "seats": {k: v.to_dict() for k, v in self.seats.items()},
            "round": self.round,
            "turn_of": self.turn_of,
            "initiative": self.initiative,
            "combatant_order": self.combatant_order,
            "combatants": combs_persist,
            "dice_history": self.dice_history[-self.MAX_DICE_HISTORY :],
            "log": self.log[-self.MAX_LOG :],
            "log_seq": self._log_seq,
        }
        path = self.data_dir / f"{self.room_id}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def load_file(
        cls,
        path: Path,
        data_dir: Path | None,
        library: CustomLibrary | None = None,
    ) -> TabletopRoom:
        data = json.loads(path.read_text(encoding="utf-8"))
        spec = data["spec"]
        scenario, seed = scenario_from_match_spec(spec, library)
        return cls(
            room_id=str(data["room_id"]),
            title=str(data.get("title") or scenario.name),
            spec=spec,
            scenario=scenario,
            seed=int(data.get("seed", seed)),
            data_dir=data_dir,
            library=library,
            _restored=data,
        )

    # --- SSE pub/sub -----------------------------------------------------------------

    def subscribe(self) -> queue.Queue[int]:
        q: queue.Queue[int] = queue.Queue(maxsize=32)
        with self.lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[int]) -> None:
        with self.lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _notify_locked(self) -> None:
        self.revision += 1
        for q in list(self._subscribers):
            with contextlib.suppress(queue.Full):
                q.put_nowait(self.revision)

    # --- player & seat helpers -------------------------------------------------------

    def _player_label_locked(self, player_id: str | None) -> str:
        if player_id and player_id in self.players:
            return self.players[player_id]
        return "Player"

    def _can_control_locked(
        self, player_id: str | None, combatant_id: str, *, gm: bool = False
    ) -> bool:
        if gm:
            return True
        seat = self.seats.get(combatant_id)
        if seat is None:
            return False
        return seat.player_id is None or seat.player_id == player_id

    def _require_control_locked(
        self, player_id: str | None, combatant_id: str, *, gm: bool = False
    ) -> dict[str, Any]:
        if combatant_id not in self.combatants:
            raise TabletopError(f"unknown combatant {combatant_id!r}", 404)
        if not self._can_control_locked(player_id, combatant_id, gm=gm):
            owner_id = self.seats[combatant_id].player_id
            owner = self.players.get(owner_id, "another player") if owner_id else "another player"
            raise TabletopError(f"{combatant_id} is controlled by {owner}", 403)
        return self.combatants[combatant_id]

    def join(self, player_id: str, name: str) -> dict[str, Any]:
        with self.lock:
            clean = name.strip()[:28] or "Player"
            self.players[player_id] = clean
            self._save_locked()
            self._notify_locked()
            return self.snapshot(player_id)

    def update_seat(
        self,
        combatant_id: str,
        *,
        controller: str | None = None,
        player_id: str | None = None,
        clear_player: bool = False,
        ai_agent: Any = None,
        auto_pass_off_turn: bool | None = None,
        precast_spells: Sequence[str] | None = None,
        requester_id: str | None = None,
    ) -> dict[str, Any]:
        del controller, ai_agent, auto_pass_off_turn, precast_spells  # Tabletop seats are human/GM
        with self.lock:
            if combatant_id not in self.seats:
                raise TabletopError(f"unknown combatant {combatant_id!r}", 404)
            seat = self.seats[combatant_id]
            if clear_player:
                seat.player_id = None
            elif player_id is not None:
                seat.player_id = player_id
            self._save_locked()
            self._notify_locked()
            return self.snapshot(requester_id)

    # --- debounced game log ----------------------------------------------------------

    def _seal_player_groups_locked(self, player_key: str) -> None:
        for k in [k for k in self._open_log if k[0] == player_key]:
            self._open_log.pop(k, None)

    def _append_log_locked(
        self,
        *,
        by: str,
        actor: str | None,
        kind: str,
        summary: str,
        detail: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._log_seq += 1
        entry: dict[str, Any] = {
            "id": self._log_seq,
            "ts": round(time.time(), 3),
            "by": by,
            "actor": actor,
            "kind": kind,
            "summary": summary,
        }
        if detail:
            entry["detail"] = dict(detail)
        self.log.append(entry)
        if len(self.log) > self.MAX_LOG:
            del self.log[: len(self.log) - self.MAX_LOG]
        return entry

    def _log_debounced_locked(
        self,
        *,
        group_key: tuple[str, ...],
        by: str,
        actor: str | None,
        kind: str,
        orig_val: Any,
        new_val: Any,
        format_fn: Any,
        meta: dict[str, Any] | None = None,
    ) -> None:
        """Append or coalesce a trailing log line within `self.debounce_seconds`.

        If the user nudges a value back to its starting state within the coalesce window,
        the pending log entry is removed cleanly so no-op fiddles never clutter the log.
        """
        now = time.time()
        open_rec = self._open_log.get(group_key)
        if open_rec is not None and (now - float(open_rec["last_ts"])) <= self.debounce_seconds:
            entry_id = int(open_rec["entry_id"])
            idx = next((i for i, e in enumerate(self.log) if e["id"] == entry_id), None)
            if idx is not None:
                start_val = open_rec["orig_val"]
                merged_meta = dict(open_rec.get("meta") or {})
                if meta:
                    merged_meta.update(meta)
                if start_val == new_val:
                    del self.log[idx]
                    self._open_log.pop(group_key, None)
                    return
                summary, detail = format_fn(start_val, new_val, merged_meta)
                self.log[idx]["summary"] = summary
                self.log[idx]["ts"] = round(now, 3)
                if detail:
                    self.log[idx]["detail"] = detail
                open_rec["last_ts"] = now
                open_rec["meta"] = merged_meta
                return
        if orig_val == new_val:
            return
        summary, detail = format_fn(orig_val, new_val, meta or {})
        entry = self._append_log_locked(
            by=by, actor=actor, kind=kind, summary=summary, detail=detail
        )
        self._open_log[group_key] = {
            "entry_id": entry["id"],
            "orig_val": orig_val,
            "last_ts": now,
            "meta": dict(meta or {}),
        }

    # --- mutations (`POST /api/rooms/{id}/tabletop`) ---------------------------------

    def apply_action(
        self,
        player_id: str | None,
        payload: Mapping[str, Any],
        *,
        gm: bool = False,
    ) -> dict[str, Any]:
        action = str(payload.get("action") or "").strip()
        if not action:
            raise TabletopError("missing action", 400)
        with self.lock:
            who_label = self._player_label_locked(player_id)
            pkey = player_id or "_anon"

            if action == "undo":
                return self.undo(player_id)

            if action == "ping":
                raw_cell = payload.get("cell")
                if not isinstance(raw_cell, list) or len(raw_cell) != 2:
                    raise TabletopError("ping requires cell [x, y]", 400)
                now = time.time()
                self._pings = [p for p in self._pings if now - float(p["ts"]) < 3.0]
                self._pings.append(
                    {
                        "x": int(raw_cell[0]),
                        "y": int(raw_cell[1]),
                        "by": who_label,
                        "ts": round(now, 3),
                    }
                )
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "roll_dice":
                self._seal_player_groups_locked(pkey)
                raw_dice = payload.get("dice")
                if not isinstance(raw_dice, list) or not raw_dice or len(raw_dice) > 30:
                    raise TabletopError("dice must be a list of 1..30 die sizes", 400)
                sides_list: list[int] = []
                for s in raw_dice:
                    si = int(s)
                    if si not in VALID_DICE_SIDES:
                        raise TabletopError(f"unsupported die d{si}", 400)
                    sides_list.append(si)
                rolled = [{"sides": s, "value": self._rng.randint(1, s)} for s in sides_list]
                counts: dict[int, int] = {}
                for s in sides_list:
                    counts[s] = counts.get(s, 0) + 1
                expr = " + ".join(f"{cnt}d{sz}" for sz, cnt in counts.items())
                faces_txt = ", ".join(str(r["value"]) for r in rolled)
                actor = str(payload["actor"]) if payload.get("actor") else None
                note = str(payload.get("note") or "").strip()[:80]
                actor_txt = f" ({actor})" if actor else ""
                note_txt = f" — {note}" if note else ""
                rec = {
                    "id": self._log_seq + 1,
                    "ts": round(time.time(), 3),
                    "by": who_label,
                    "actor": actor,
                    "expr": expr,
                    "dice": rolled,
                    "note": note,
                }
                self.dice_history.append(rec)
                if len(self.dice_history) > self.MAX_DICE_HISTORY:
                    del self.dice_history[: len(self.dice_history) - self.MAX_DICE_HISTORY]
                self._append_log_locked(
                    by=who_label,
                    actor=actor,
                    kind="roll",
                    summary=f"{who_label}{actor_txt} rolled {expr} -> [{faces_txt}]{note_txt}",
                    detail={"expr": expr, "dice": rolled, "note": note},
                )
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "post_note":
                self._seal_player_groups_locked(pkey)
                text = str(payload.get("text") or "").strip()[:240]
                if not text:
                    raise TabletopError("note text cannot be empty", 400)
                actor = str(payload["actor"]) if payload.get("actor") else None
                prefix = f"{who_label} ({actor})" if actor else who_label
                self._append_log_locked(
                    by=who_label,
                    actor=actor,
                    kind="note",
                    summary=f"{prefix}: {text}",
                )
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_round":
                self._seal_player_groups_locked(pkey)
                new_round = max(1, int(payload.get("round", self.round)))
                if new_round != self.round:
                    self._push_undo_locked()
                    self.round = new_round
                    self._append_log_locked(
                        by=who_label,
                        actor=None,
                        kind="round",
                        summary=f"--- Round {self.round} ({who_label}) ---",
                    )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_turn":
                self._seal_player_groups_locked(pkey)
                cid_raw = payload.get("combatant_id")
                cid_opt = str(cid_raw) if cid_raw else None
                if cid_opt is not None and cid_opt not in self.combatants:
                    raise TabletopError(f"unknown combatant {cid_opt!r}", 404)
                if cid_opt != self.turn_of:
                    self._push_undo_locked()
                    self.turn_of = cid_opt
                    if cid_opt:
                        self._append_log_locked(
                            by=who_label,
                            actor=cid_opt,
                            kind="turn",
                            summary=f"Turn pointer -> {cid_opt} (Round {self.round}).",
                        )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_initiative":
                raw_init = payload.get("initiative")
                if not isinstance(raw_init, list):
                    raise TabletopError("initiative must be a list", 400)
                cleaned: list[dict[str, Any]] = []
                seen: set[str] = set()
                for item in raw_init:
                    if not isinstance(item, Mapping):
                        continue
                    cid = str(item.get("id") or "")
                    if cid in self.combatants and cid not in seen:
                        seen.add(cid)
                        rv = item.get("roll")
                        roll_val = int(rv) if rv is not None and str(rv).strip() != "" else None
                        cleaned.append({"id": cid, "roll": roll_val})
                for cid in self.combatant_order:
                    if cid not in seen:
                        cleaned.append({"id": cid, "roll": None})
                self._push_undo_locked()
                self.initiative = cleaned
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "add_unit":
                self._seal_player_groups_locked(pkey)
                self._add_unit_locked(payload, who_label)
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "remove_unit":
                self._seal_player_groups_locked(pkey)
                cid = str(payload.get("combatant_id") or "")
                if cid not in self.combatants:
                    raise TabletopError(f"unknown combatant {cid!r}", 404)
                self._push_undo_locked()
                self.combatants.pop(cid, None)
                self.seats.pop(cid, None)
                self.combatant_order = [x for x in self.combatant_order if x != cid]
                self.initiative = [x for x in self.initiative if x["id"] != cid]
                if self.turn_of == cid:
                    self.turn_of = self.combatant_order[0] if self.combatant_order else None
                self._append_log_locked(
                    by=who_label,
                    actor=cid,
                    kind="system",
                    summary=f"{who_label} removed {cid} from the table.",
                )
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            # All remaining actions target one specific combatant.
            cid = str(payload.get("combatant_id") or "")
            unit = self._require_control_locked(player_id, cid, gm=gm)

            if action == "move_unit":
                raw_pos = payload.get("pos")
                if not isinstance(raw_pos, list) or len(raw_pos) != 2:
                    raise TabletopError("move_unit requires pos [x, y]", 400)
                nx, ny = int(raw_pos[0]), int(raw_pos[1])
                field = self.scenario.battlefield
                if field is not None and not field.in_bounds((nx, ny)):
                    raise TabletopError(f"cell ({nx}, {ny}) is out of bounds", 400)
                old_pos = tuple(unit["pos"]) if unit.get("pos") else None
                new_pos = (nx, ny)
                if old_pos != new_pos:
                    self._push_undo_locked()
                    unit["pos"] = [nx, ny]
                    grid = self.scenario.rules.grid

                    def _fmt_move(
                        orig: tuple[int, int] | None,
                        cur: tuple[int, int],
                        _m: dict[str, Any],
                    ) -> tuple[str, dict[str, Any]]:
                        if orig is None:
                            return (
                                f"{who_label} placed {cid} at ({cur[0]}, {cur[1]}).",
                                {"to": list(cur)},
                            )
                        dist = distance(orig, cur, grid)
                        return (
                            f"{who_label} moved {cid}: ({orig[0]}, {orig[1]}) -> "
                            f"({cur[0]}, {cur[1]}) ({dist} sq).",
                            {"frm": list(orig), "to": list(cur), "distance": dist},
                        )

                    self._log_debounced_locked(
                        group_key=(pkey, cid, "move"),
                        by=who_label,
                        actor=cid,
                        kind="move",
                        orig_val=old_pos,
                        new_val=new_pos,
                        format_fn=_fmt_move,
                    )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_hp":
                new_hp = int(payload.get("hp", unit["hp"]))
                old_hp = int(unit["hp"])
                if new_hp != old_hp:
                    self._push_undo_locked()
                    unit["hp"] = new_hp

                    def _fmt_hp(
                        orig: int, cur: int, _m: dict[str, Any]
                    ) -> tuple[str, dict[str, Any]]:
                        d = cur - orig
                        return (
                            f"{who_label} updated {cid}'s HP: "
                            f"{orig} -> {cur} ({_signed_delta(d)}).",
                            {"from": orig, "to": cur, "delta": d},
                        )

                    self._log_debounced_locked(
                        group_key=(pkey, cid, "hp"),
                        by=who_label,
                        actor=cid,
                        kind="hp",
                        orig_val=old_hp,
                        new_val=new_hp,
                        format_fn=_fmt_hp,
                    )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_escalation":
                new_esc = max(0, int(payload.get("escalation", unit.get("escalation", 0))))
                old_esc = int(unit.get("escalation", 0))
                if new_esc != old_esc:
                    self._push_undo_locked()
                    unit["escalation"] = new_esc

                    def _fmt_esc(
                        orig: int, cur: int, _m: dict[str, Any]
                    ) -> tuple[str, dict[str, Any]]:
                        d = cur - orig
                        if cur == 0:
                            return (
                                f"{who_label} reset {cid}'s Escalation: {orig} -> 0.",
                                {"from": orig, "to": 0},
                            )
                        return (
                            f"{who_label} set {cid}'s Escalation: {orig} -> {cur} "
                            f"({_signed_delta(d)}).",
                            {"from": orig, "to": cur, "delta": d},
                        )

                    self._log_debounced_locked(
                        group_key=(pkey, cid, "escalation"),
                        by=who_label,
                        actor=cid,
                        kind="escalation",
                        orig_val=old_esc,
                        new_val=new_esc,
                        format_fn=_fmt_esc,
                    )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "toggle_condition":
                cond = str(payload.get("condition") or "").strip()[:32]
                if not cond:
                    raise TabletopError("missing condition", 400)
                self._push_undo_locked()
                cur_conds = list(unit.get("conditions", []))
                if cond in cur_conds:
                    cur_conds.remove(cond)
                    verb = "cleared"
                else:
                    cur_conds.append(cond)
                    verb = "marked"
                unit["conditions"] = cur_conds
                self._seal_player_groups_locked(pkey)
                self._append_log_locked(
                    by=who_label,
                    actor=cid,
                    kind="condition",
                    summary=f"{who_label} {verb} {cid}: {cond}.",
                )
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_loadout":
                lo_name = str(payload.get("loadout") or "")
                if lo_name not in unit["sheet"]["loadouts"]:
                    raise TabletopError(f"unknown loadout {lo_name!r}", 400)
                if unit["active_loadout"] != lo_name:
                    self._push_undo_locked()
                    unit["active_loadout"] = lo_name
                    self._seal_player_groups_locked(pkey)
                    self._append_log_locked(
                        by=who_label,
                        actor=cid,
                        kind="loadout",
                        summary=f"{who_label} switched {cid}'s active loadout -> {lo_name}.",
                    )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "set_tracker_mode":
                mode = str(payload.get("mode") or "")
                if mode not in VALID_TRACKER_MODES:
                    raise TabletopError(f"tracker mode must be one of {VALID_TRACKER_MODES}", 400)
                if unit["tracker_mode"] != mode:
                    unit["tracker_mode"] = mode
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            # --- Token Mat mutations -------------------------------------------------
            if action == "tokens_move":
                moves = payload.get("moves")
                if not isinstance(moves, list) or not moves:
                    raise TabletopError("tokens_move requires moves list", 400)
                ts = unit["tokens_state"]
                boxes = list(ts["boxes"])
                tok_by_id = {str(t["id"]): t for t in ts["tokens"]}
                old_counts = _box_counts(ts)
                self._push_undo_locked()
                moved_count = 0
                flows: dict[tuple[str, str], int] = {}
                for m in moves:
                    if not isinstance(m, Mapping):
                        continue
                    tid = str(m.get("id") or "")
                    tok = tok_by_id.get(tid)
                    if tok is None:
                        continue
                    old_box = _box_for_point(boxes, float(tok["x"]), float(tok["y"]))
                    tx = round(
                        _clamp(float(m["x"]), TOKEN_RADIUS, float(ts["width"]) - TOKEN_RADIUS), 1
                    )
                    ty = round(
                        _clamp(float(m["y"]), TOKEN_RADIUS, float(ts["height"]) - TOKEN_RADIUS), 1
                    )
                    new_box = _box_for_point(boxes, tx, ty)
                    tok["x"] = tx
                    tok["y"] = ty
                    moved_count += 1
                    src_lbl = str(old_box["label"]) if old_box is not None else "Paper"
                    dst_lbl = str(new_box["label"]) if new_box is not None else "Paper"
                    if src_lbl != dst_lbl:
                        flows[(src_lbl, dst_lbl)] = flows.get((src_lbl, dst_lbl), 0) + 1
                new_counts = _box_counts(ts)
                if moved_count > 0:
                    box_labels = {str(b["id"]): str(b["label"]) for b in boxes}

                    def _fmt_tok_move(
                        orig_c: dict[str, int],
                        cur_c: dict[str, int],
                        _m: dict[str, Any],
                    ) -> tuple[str, dict[str, Any]]:
                        gained: list[tuple[str, int]] = []
                        lost: list[tuple[str, int]] = []
                        for bid, cur_n in cur_c.items():
                            diff = cur_n - orig_c.get(bid, 0)
                            lbl = "Paper" if bid == "_loose" else box_labels.get(bid, bid)
                            if diff > 0:
                                gained.append((lbl, diff))
                            elif diff < 0:
                                lost.append((lbl, -diff))
                        snap_parts = [
                            f"{box_labels.get(str(b['id']), b['id'])} {cur_c.get(str(b['id']), 0)}"
                            for b in boxes
                            if cur_c.get(str(b["id"]), 0) > 0 or orig_c.get(str(b["id"]), 0) > 0
                        ]
                        snap_txt = f" ({', '.join(snap_parts)})" if snap_parts else ""
                        if len(lost) == 1 and len(gained) == 1 and lost[0][1] == gained[0][1]:
                            n_tok = gained[0][1]
                            s = "s" if n_tok != 1 else ""
                            return (
                                f"{who_label} moved {n_tok} token{s} on {cid}: "
                                f"{lost[0][0]} -> {gained[0][0]}{snap_txt}.",
                                {"counts": cur_c},
                            )
                        changes = [f"{lbl} {_signed_delta(n)}" for lbl, n in gained] + [
                            f"{lbl} -{n}" for lbl, n in lost
                        ]
                        if changes:
                            return (
                                f"{who_label} moved tokens on {cid}: {', '.join(changes)}"
                                f"{snap_txt}.",
                                {"counts": cur_c},
                            )
                        return (
                            f"{who_label} rearranged tokens on {cid}{snap_txt}.",
                            {"counts": cur_c},
                        )

                    # Only log when tokens changed boxes (rearranging inside one box stays quiet).
                    if new_counts != old_counts or (pkey, cid, "tokens") in self._open_log:
                        self._log_debounced_locked(
                            group_key=(pkey, cid, "tokens"),
                            by=who_label,
                            actor=cid,
                            kind="stamina",
                            orig_val=old_counts,
                            new_val=new_counts,
                            format_fn=_fmt_tok_move,
                        )
                    self._save_locked()
                    self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "tokens_add":
                count = max(1, min(20, int(payload.get("count", 1))))
                color = str(payload.get("color") or "teal")
                if color not in BOX_COLORS:
                    color = "teal"
                ts = unit["tokens_state"]
                box_id = str(payload.get("box_id") or "")
                target_box = next(
                    (b for b in ts["boxes"] if str(b["id"]) == box_id),
                    ts["boxes"][0] if ts["boxes"] else None,
                )
                self._push_undo_locked()
                existing_n = len(ts["tokens"])
                if target_box is not None:
                    bx, by = float(target_box["x"]), float(target_box["y"])
                    bw, bh = float(target_box["w"]), float(target_box["h"])
                    for k in range(count):
                        idx = existing_n + k
                        span_w = max(28, int(bw - 40))
                        span_h = max(24, int(bh - 54))
                        tx = _clamp(bx + 22.0 + ((idx * 29) % span_w), bx + 16, bx + bw - 16)
                        ty = _clamp(by + 42.0 + (((idx // 7) * 28) % span_h), by + 36, by + bh - 16)
                        ts["tokens"].append(
                            {
                                "id": f"t_{secrets.token_hex(3)}",
                                "x": round(tx, 1),
                                "y": round(ty, 1),
                                "color": color,
                                "label": str(payload.get("label") or "")[:8],
                            }
                        )
                    where = str(target_box["label"])
                else:
                    for k in range(count):
                        ts["tokens"].append(
                            {
                                "id": f"t_{secrets.token_hex(3)}",
                                "x": round(60.0 + k * 24.0, 1),
                                "y": 60.0,
                                "color": color,
                                "label": str(payload.get("label") or "")[:8],
                            }
                        )
                    where = "Paper"
                self._seal_player_groups_locked(pkey)
                s = "s" if count != 1 else ""
                self._append_log_locked(
                    by=who_label,
                    actor=cid,
                    kind="stamina",
                    summary=f"{who_label} added {count} token{s} to {cid} ({where}).",
                )
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "tokens_delete":
                ids = {str(x) for x in list(payload.get("ids", []))}
                ts = unit["tokens_state"]
                before_n = len(ts["tokens"])
                if ids:
                    self._push_undo_locked()
                    ts["tokens"] = [t for t in ts["tokens"] if str(t["id"]) not in ids]
                    removed = before_n - len(ts["tokens"])
                    if removed > 0:
                        self._seal_player_groups_locked(pkey)
                        s = "s" if removed != 1 else ""
                        self._append_log_locked(
                            by=who_label,
                            actor=cid,
                            kind="stamina",
                            summary=f"{who_label} removed {removed} token{s} from {cid}.",
                        )
                        self._save_locked()
                        self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "tokens_tidy":
                ts = unit["tokens_state"]
                box_id = str(payload.get("box_id") or "")
                boxes = list(ts["boxes"])
                targets = (
                    [b for b in boxes if str(b["id"]) == box_id] if box_id else boxes
                )
                self._push_undo_locked()
                for box in targets:
                    inside = [
                        t
                        for t in ts["tokens"]
                        if _box_for_point(boxes, float(t["x"]), float(t["y"])) is box
                    ]
                    if not inside:
                        continue
                    placed = _layout_tokens_in_box(len(inside), box)
                    for tok, p in zip(inside, placed, strict=True):
                        tok["x"] = p["x"]
                        tok["y"] = p["y"]
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "tokens_settings":
                ts = unit["tokens_state"]
                if "show_counts" in payload:
                    ts["show_counts"] = bool(payload["show_counts"])
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "boxes_upsert":
                ts = unit["tokens_state"]
                raw_b = payload.get("box")
                if not isinstance(raw_b, Mapping):
                    raise TabletopError("boxes_upsert requires box object", 400)
                bid = str(raw_b.get("id") or f"box_{secrets.token_hex(3)}")
                label = str(raw_b.get("label") or "Box").strip()[:28] or "Box"
                color = str(raw_b.get("color") or "slate")
                if color not in BOX_COLORS:
                    color = "slate"
                w = round(_clamp(float(raw_b.get("w", 180)), 76, float(ts["width"]) - 16), 1)
                h = round(_clamp(float(raw_b.get("h", 96)), 56, float(ts["height"]) - 16), 1)
                x = round(_clamp(float(raw_b.get("x", 24)), 4, float(ts["width"]) - w - 4), 1)
                y = round(_clamp(float(raw_b.get("y", 24)), 4, float(ts["height"]) - h - 4), 1)
                self._push_undo_locked()
                existing = next((b for b in ts["boxes"] if str(b["id"]) == bid), None)
                box_vals = {"label": label, "color": color, "x": x, "y": y, "w": w, "h": h}
                if existing is not None:
                    existing.update(box_vals)
                else:
                    ts["boxes"].append({"id": bid, **box_vals})
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            if action == "boxes_delete":
                bid = str(payload.get("box_id") or "")
                ts = unit["tokens_state"]
                self._push_undo_locked()
                ts["boxes"] = [b for b in ts["boxes"] if str(b["id"]) != bid]
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            # --- Paperclips Number Line mutations ------------------------------------
            if action in ("clip_move", "clip_add", "clip_update", "clip_delete"):
                ps = unit["paperclips_state"]
                ps.setdefault("esc_max_tick", 10)
                ps.setdefault(
                    "esc_clips",
                    [{"id": "esc", "label": "Esc", "color": "amber", "value": 0, "edge": "top"}],
                )
                raw_trk = str(payload.get("track") or "stamina")
                if raw_trk == "hp":
                    track = "hp_clips"
                    log_kind = "hp"
                elif raw_trk == "escalation":
                    track = "esc_clips"
                    log_kind = "escalation"
                else:
                    track = "clips"
                    log_kind = "stamina"

                if action == "clip_move":
                    clip_id = str(payload.get("clip_id") or "")
                    clip = next((c for c in ps[track] if str(c["id"]) == clip_id), None)
                    if clip is None:
                        raise TabletopError(f"unknown paperclip {clip_id!r}", 404)
                    old_val = int(clip["value"])
                    raw_val = int(payload.get("value", old_val))
                    if track == "hp_clips":
                        hp_lim = max(20, int(unit["hp_max"]) + 4)
                        new_val = max(-hp_lim, min(hp_lim, raw_val))
                    elif track == "esc_clips":
                        esc_lim = max(5, int(ps.get("esc_max_tick", 10)))
                        new_val = max(0, min(esc_lim, raw_val))
                    else:
                        new_val = max(0, min(int(ps["max_tick"]), raw_val))
                    if new_val != old_val:
                        self._push_undo_locked()
                        clip["value"] = new_val
                        clip_lbl = str(clip["label"])

                        def _fmt_clip(
                            orig: int, cur: int, _m: dict[str, Any]
                        ) -> tuple[str, dict[str, Any]]:
                            d = cur - orig
                            return (
                                f"{who_label} moved {cid}'s {clip_lbl} clip: "
                                f"{orig} -> {cur} ({_signed_delta(d)}).",
                                {
                                    "clip_id": clip_id,
                                    "label": clip_lbl,
                                    "from": orig,
                                    "to": cur,
                                    "delta": d,
                                },
                            )

                        self._log_debounced_locked(
                            group_key=(pkey, cid, "clip", track, clip_id),
                            by=who_label,
                            actor=cid,
                            kind=log_kind,
                            orig_val=old_val,
                            new_val=new_val,
                            format_fn=_fmt_clip,
                        )
                        self._save_locked()
                        self._notify_locked()
                    return self.snapshot(player_id, gm=gm)

                if action == "clip_add":
                    label = str(payload.get("label") or "Clip").strip()[:18] or "Clip"
                    color = str(payload.get("color") or "gold")
                    if color not in BOX_COLORS:
                        color = "gold"
                    edge = "bottom" if payload.get("edge") == "bottom" else "top"
                    val = int(payload.get("value", 0))
                    if track == "clips":
                        val = max(0, min(int(ps["max_tick"]), val))
                    elif track == "esc_clips":
                        val = max(0, min(int(ps.get("esc_max_tick", 10)), val))
                    self._push_undo_locked()
                    ps[track].append(
                        {
                            "id": f"clip_{secrets.token_hex(3)}",
                            "label": label,
                            "color": color,
                            "value": val,
                            "edge": edge,
                        }
                    )
                    self._seal_player_groups_locked(pkey)
                    self._append_log_locked(
                        by=who_label,
                        actor=cid,
                        kind=log_kind,
                        summary=f"{who_label} added paperclip '{label}' at {val} on {cid}.",
                    )
                    self._save_locked()
                    self._notify_locked()
                    return self.snapshot(player_id, gm=gm)

                if action == "clip_update":
                    clip_id = str(payload.get("clip_id") or "")
                    clip = next((c for c in ps[track] if str(c["id"]) == clip_id), None)
                    if clip is None:
                        raise TabletopError(f"unknown paperclip {clip_id!r}", 404)
                    self._push_undo_locked()
                    if "label" in payload:
                        clip["label"] = str(payload["label"]).strip()[:18] or clip["label"]
                    if "color" in payload and str(payload["color"]) in BOX_COLORS:
                        clip["color"] = str(payload["color"])
                    if "edge" in payload and payload["edge"] in ("top", "bottom"):
                        clip["edge"] = str(payload["edge"])
                    self._save_locked()
                    self._notify_locked()
                    return self.snapshot(player_id, gm=gm)

                if action == "clip_delete":
                    clip_id = str(payload.get("clip_id") or "")
                    clip = next((c for c in ps[track] if str(c["id"]) == clip_id), None)
                    if clip is not None:
                        self._push_undo_locked()
                        ps[track] = [c for c in ps[track] if str(c["id"]) != clip_id]
                        self._seal_player_groups_locked(pkey)
                        self._append_log_locked(
                            by=who_label,
                            actor=cid,
                            kind=log_kind,
                            summary=f"{who_label} removed paperclip '{clip['label']}' from {cid}.",
                        )
                        self._save_locked()
                        self._notify_locked()
                    return self.snapshot(player_id, gm=gm)

            if action == "paperclips_settings":
                ps = unit["paperclips_state"]
                if "max_tick" in payload:
                    ps["max_tick"] = max(10, min(60, int(payload["max_tick"])))
                if "esc_max_tick" in payload:
                    ps["esc_max_tick"] = max(5, min(20, int(payload["esc_max_tick"])))
                if "show_delta" in payload:
                    ps["show_delta"] = bool(payload["show_delta"])
                if "hp_track_enabled" in payload:
                    ps["hp_track_enabled"] = bool(payload["hp_track_enabled"])
                self._save_locked()
                self._notify_locked()
                return self.snapshot(player_id, gm=gm)

            # --- Manual Numbers Sheet mutations --------------------------------------
            if action == "numbers_update":
                ns = unit["numbers_state"]
                field_name = str(payload.get("field") or "")
                num_fields = {
                    "ready": "Ready Stamina",
                    "max_stam": "Max Stamina",
                    "held": "Held Stamina",
                    "returning": "Returning Stamina",
                }
                text_fields = {"hold_notes", "notes"}
                if field_name in num_fields:
                    old_n = int(ns.get(field_name, 0))
                    new_n = int(payload.get("value", old_n))
                    if new_n != old_n:
                        self._push_undo_locked()
                        ns[field_name] = new_n
                        lbl = num_fields[field_name]

                        def _fmt_num(
                            orig: int, cur: int, _m: dict[str, Any]
                        ) -> tuple[str, dict[str, Any]]:
                            d = cur - orig
                            return (
                                f"{who_label} updated {cid}'s {lbl}: "
                                f"{orig} -> {cur} ({_signed_delta(d)}).",
                                {"field": field_name, "from": orig, "to": cur, "delta": d},
                            )

                        self._log_debounced_locked(
                            group_key=(pkey, cid, "num", field_name),
                            by=who_label,
                            actor=cid,
                            kind="stamina",
                            orig_val=old_n,
                            new_val=new_n,
                            format_fn=_fmt_num,
                        )
                        self._save_locked()
                        self._notify_locked()
                elif field_name in text_fields:
                    new_txt = str(payload.get("value") or "")[:200]
                    if ns.get(field_name, "") != new_txt:
                        self._push_undo_locked()
                        ns[field_name] = new_txt
                        self._save_locked()
                        self._notify_locked()
                else:
                    raise TabletopError(f"unknown numbers field {field_name!r}", 400)
                return self.snapshot(player_id, gm=gm)

            raise TabletopError(f"unknown tabletop action {action!r}", 400)

    def _add_unit_locked(self, payload: Mapping[str, Any], who_label: str) -> None:
        raw_id = str(payload.get("id") or "").strip()[:28]
        bref = payload.get("build")
        if not bref:
            raise TabletopError("add_unit requires build", 400)
        if isinstance(bref, str) and bref.startswith("custom:"):
            if self._library is None:
                raise TabletopError("custom library unavailable", 400)
            rec = self._library.get_character(bref.removeprefix("custom:"))
            build = build_from_sanitized(rec["id"], rec["build"])
            base_name = str(rec.get("name") or rec["id"])
        elif isinstance(bref, Mapping):
            build = build_from_sanitized(str(bref.get("name", "unit")), bref)
            base_name = build.name
        else:
            build = load_build(str(bref))
            base_name = build.name
        cid = raw_id or base_name
        if cid in self.combatants:
            suffix = 2
            while f"{cid}_{suffix}" in self.combatants:
                suffix += 1
            cid = f"{cid}_{suffix}"
        team = str(payload.get("team") or "foes").strip()[:20] or "foes"
        prof = derive(build, self.scenario.rules)
        sheet = tabletop_sheet(prof, self.scenario.rules)
        field = self.scenario.battlefield
        pos: list[int] | None = None
        if field is not None:
            raw_pos = payload.get("pos")
            if isinstance(raw_pos, list) and len(raw_pos) == 2:
                px, py = int(raw_pos[0]), int(raw_pos[1])
                if field.in_bounds((px, py)):
                    pos = [px, py]
            if pos is None:
                used = {
                    (int(c["pos"][0]), int(c["pos"][1]))
                    for c in self.combatants.values()
                    if c.get("pos")
                }
                pos = _auto_spawn(
                    len(self.combatants), field.width, field.height, used, field.walkable
                )
        self._push_undo_locked()
        self.combatants[cid] = _build_combatant_entry(
            cid, team, prof, sheet, pos=pos, build_ref=bref
        )
        self.combatant_order.append(cid)
        self.seats[cid] = TabletopSeat(cid, team, player_id=None)
        self.initiative.append({"id": cid, "roll": None})
        self._append_log_locked(
            by=who_label,
            actor=cid,
            kind="system",
            summary=f"{who_label} added {cid} ({build.name}, team {team}) to the table.",
        )

    def undo(self, player_id: str | None, *, mode: str = "human") -> dict[str, Any]:
        del mode
        with self.lock:
            if not self._undo_stack:
                return self.snapshot(player_id)
            snap = self._undo_stack.pop()
            self._open_log.clear()
            self.round = int(snap["round"])
            self.turn_of = snap["turn_of"]
            self.initiative = snap["initiative"]
            self.combatant_order = list(snap["combatant_order"])
            self.seats = {
                k: TabletopSeat.from_dict(v) for k, v in dict(snap["seats"]).items()
            }
            old_sheets = {cid: c["sheet"] for cid, c in self.combatants.items()}
            scen_by_id = {c.id: c for c in self.scenario.combatants}
            restored_combs: dict[str, dict[str, Any]] = {}
            for cid, cdata in dict(snap["combatants"]).items():
                sheet = old_sheets.get(cid)
                if sheet is None:
                    prof = self._derive_for_restore(cid, cdata, scen_by_id)
                    sheet = tabletop_sheet(prof, self.scenario.rules)
                restored_combs[cid] = {**cdata, "sheet": sheet}
            self.combatants = restored_combs
            who_label = self._player_label_locked(player_id)
            self._append_log_locked(
                by=who_label,
                actor=None,
                kind="undo",
                summary=f"{who_label} undid last tabletop change.",
            )
            self._save_locked()
            self._notify_locked()
            return self.snapshot(player_id)

    # --- read views, cover inspection & exports --------------------------------------

    def summary(self) -> dict[str, Any]:
        with self.lock:
            return {
                "room_id": self.room_id,
                "room_type": "tabletop",
                "title": self.title,
                "scenario": self.scenario.name,
                "ruleset": self.scenario.rules.name,
                "ruleset_digest": self.scenario.rules.short_digest(),
                "phase": "active",
                "round": self.round,
                "players": len(self.players),
                "combatants": len(self.combatants),
                "created_at": self.created_at,
            }

    def snapshot(self, player_id: str | None = None, *, gm: bool = False) -> dict[str, Any]:
        with self.lock:
            now = time.time()
            self._pings = [p for p in self._pings if now - float(p["ts"]) < 3.0]
            combs_out: list[dict[str, Any]] = []
            for cid in self.combatant_order:
                c = self.combatants.get(cid)
                if c is None:
                    continue
                can_edit = self._can_control_locked(player_id, cid, gm=gm)
                combs_out.append({**c, "can_edit": can_edit})
            return {
                "room": {
                    "room_id": self.room_id,
                    "room_type": "tabletop",
                    "title": self.title,
                    "phase": "active",
                    "revision": self.revision,
                    "scenario": self.scenario.name,
                    "seed": self.seed,
                    "ruleset": self.scenario.rules.name,
                    "ruleset_digest": self.scenario.rules.short_digest(),
                    "players": dict(self.players),
                    "seats": {cid: s.to_dict() for cid, s in self.seats.items()},
                    "can_undo": bool(self._undo_stack),
                    "undo_depth": len(self._undo_stack),
                },
                "map": battlefield_wire(self.scenario.battlefield),
                "round": self.round,
                "turn_of": self.turn_of,
                "initiative": list(self.initiative),
                "combatants": combs_out,
                "dice_history": list(self.dice_history),
                "log": list(self.log),
                "pings": list(self._pings),
            }

    def cover_from_cell(self, x: int, y: int) -> dict[str, Any]:
        """Stateless cover sightline check from `(x, y)` (pure geometry helper)."""
        with self.lock:
            field = self.scenario.battlefield
            rules = self.scenario.rules
            if field is None:
                raise TabletopError("this tabletop has no grid map", 400)
            origin = (x, y)
            if not field.in_bounds(origin):
                raise TabletopError(f"cell {origin} is out of bounds", 400)
            if not field.walkable(origin):
                raise TabletopError(f"cell {origin} is not walkable", 400)
            creatures = [
                (int(c["pos"][0]), int(c["pos"][1]))
                for c in self.combatants.values()
                if c.get("pos") is not None
            ]
            cells: dict[str, dict[str, int]] = {}
            for ty in range(field.height):
                for tx in range(field.width):
                    target = (tx, ty)
                    if target == origin or not field.walkable(target):
                        continue
                    lvl = int(cover(field, rules.grid, origin, target, creatures))
                    if lvl > 0:
                        terr = int(min(terrain_cover(field, origin, target)))
                        cells[f"{tx},{ty}"] = {"cover": lvl, "terrain": terr}
            return {"origin": [x, y], "cells": cells}

    def export_editor_spec(self) -> dict[str, Any]:
        with self.lock:
            sc = self.scenario
            combs = []
            for cid in self.combatant_order:
                c = self.combatants[cid]
                combs.append(
                    {
                        "id": cid,
                        "team": c["team"],
                        "build": c.get("build_ref", c["build"]),
                        "loadout": c["active_loadout"],
                        "spawn": c["pos"],
                        "default_controller": "human",
                    }
                )
            spec_out: dict[str, Any] = {
                "name": f"{sc.name} (Tabletop Remix)",
                "ruleset": sc.rules.name,
                "round_cap": sc.round_cap,
                "seed": self.seed,
                "arena": sc.arena,
                "combatants": combs,
                "zones": [],
                "objectives": [],
            }
            if sc.battlefield is not None:
                spec_out["map_name"] = sc.battlefield.name
                spec_out["map_text"] = _normalized_map_text(sc.battlefield)
            return {
                "name": spec_out["name"],
                "notes": f"Remixed from tabletop room {self.room_id}",
                "spec": spec_out,
            }

    def export_result(self) -> dict[str, Any]:
        with self.lock:
            return {
                "room_id": self.room_id,
                "room_type": "tabletop",
                "title": self.title,
                "scenario": self.scenario.name,
                "ruleset": self.scenario.rules.name,
                "round": self.round,
                "combatants": [
                    {k: v for k, v in self.combatants[cid].items() if k != "sheet"}
                    for cid in self.combatant_order
                    if cid in self.combatants
                ],
                "dice_history": list(self.dice_history),
                "log": list(self.log),
            }

    def export_session_jsonl(self) -> str:
        with self.lock:
            header = {
                "type": "tabletop_session",
                "room_id": self.room_id,
                "scenario": self.scenario.name,
                "ruleset": self.scenario.rules.name,
                "round": self.round,
            }
            lines = [json.dumps(header)]
            lines += [json.dumps({"type": "log", **entry}) for entry in self.log]
            return "\n".join(lines) + "\n"
