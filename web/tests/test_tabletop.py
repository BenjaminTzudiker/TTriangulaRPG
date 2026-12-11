"""Tests for the rules-free Tabletop Sandbox backend, prefilled sheets, and debounced log."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from stamina_engine.model.build import Attributes, Build, Loadout, load_build
from stamina_engine.model.derive import derive
from stamina_engine.rules.ruleset import BASELINE, preset

from web.server.http_app import ArenaHTTPServer
from web.server.match import RoomManager
from web.server.protocol import tabletop_sheet
from web.server.tabletop import TabletopError, TabletopRoom


def test_tabletop_sheet_prefills_blocks_melee_ranged_and_thrown_tables() -> None:
    """`tabletop_sheet` precomputes exact Escalation-0 block, melee, ranged, and thrown tables
    directly from `sim/` without requiring live battle state."""
    rules = preset(BASELINE)
    b = Build(
        name="skirmisher",
        level=15,
        attributes=Attributes(STR=2, AGI=2, FIN=2),
        loadouts=(
            ("jav", Loadout(armor="light", weapon="javelin", grip="one", off_hand="shield")),
            ("sword", Loadout(armor="light", weapon="longsword", grip="one", off_hand="shield")),
            ("bow", Loadout(armor="light", weapon="longbow", grip="two")),
        ),
        cores=("fighter",),
        abilities=("quick_throw",),
    )
    prof = derive(b, rules)
    sheet = tabletop_sheet(prof, rules)

    assert sheet["level"] == 15
    assert sheet["hp_max"] == prof.hp_max
    assert sheet["hp_death"] == -prof.hp_max
    assert sheet["stamina_max_full"] == prof.stamina_max
    assert sheet["recovery"] == prof.recovery
    assert sheet["loadout_names"] == ["jav", "sword", "bow"]

    # Perfect block table matches MD & RD multiples and triangular stamina costs.
    jav_lo = sheet["loadouts"]["jav"]
    md = jav_lo["melee_defense"]
    rd = jav_lo["ranged_defense"]
    p_rows = jav_lo["blocks"]["perfect"]
    assert p_rows[0]["total_cost"] == 1 and p_rows[0]["melee_blocked"] == md
    assert p_rows[2]["total_cost"] == 6 and p_rows[2]["melee_blocked"] == 3 * md
    assert p_rows[2]["ranged_blocked"] == 3 * rd
    assert jav_lo["blocks"]["grazing"]["cost"] == 1
    assert jav_lo["blocks"]["grazing"]["melee_blocked"] == md

    # Melee attack table (Escalation 0 only!) scales dice + precomputed flat mod linearly.
    jav_melee = jav_lo["melee_attacks"][0]
    assert jav_melee["name"] == "javelin"
    assert jav_melee["steps"][0]["total_cost"] == 2
    assert jav_melee["steps"][1]["total_cost"] == 5
    assert jav_melee["steps"][2]["total_cost"] == 9
    assert jav_melee["steps"][2]["roll_expr"].startswith("3d6 + ")
    assert "total_esc1" not in jav_melee["steps"][0]  # Escalation 0 only

    # Thrown weapon table includes Quick Throw +1 band width and Escalation-0 aim costs.
    jav_thrown = jav_lo["ranged_attacks"][0]
    assert jav_thrown["is_thrown"] is True
    assert jav_thrown["band_width"] == 4  # base 2 + 1 (odd FIN 2) + 1 (Quick Throw)
    assert jav_thrown["bands"][0]["range"] == "1–4 sq" and jav_thrown["bands"][0]["penalty"] == 0
    assert jav_thrown["bands"][1]["range"] == "5–8 sq" and jav_thrown["bands"][1]["penalty"] == -2
    assert jav_thrown["aims"][0]["total_cost"] == 4
    assert jav_thrown["aims"][1]["total_cost"] == 6

    # Longbow ranged loadout has ranged attack table and unarmed melee fallback if free hand.
    bow_lo = sheet["loadouts"]["bow"]
    assert bow_lo["ranged_attacks"][0]["name"] == "longbow"
    assert bow_lo["ranged_attacks"][0]["is_thrown"] is False

    # Monk gets Poised Guard held-stamina cost prefilled matching rules.resources.
    monk_prof = derive(load_build("l1_monk"), preset("v0.13.4"))
    monk_sheet = tabletop_sheet(monk_prof, preset("v0.13.4"))
    expected_pg = preset("v0.13.4").resources.poised_guard_block_cost(
        monk_prof.main.armor, monk_prof.main.shield is not None
    )
    assert (
        monk_sheet["loadouts"][monk_sheet["default_loadout"]]["blocks"]["poised_guard_cost"]
        == expected_pg
    )


def test_tabletop_room_trackers_debounced_log_undo_and_persistence(tmp_path: Path) -> None:
    """TabletopRoom supports all 3 trackers, starter Injured box, Escalation counter,
    live debounced log coalescing (with no-op cancellation), undo, seat locks, and reload."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "room_type": "tabletop",
            "title": "Friday Playtest",
            "player_id": "p1",
            "player_name": "Alice",
        }
    )
    assert isinstance(room, TabletopRoom)
    snap = room.snapshot("p1")
    assert snap["room"]["room_type"] == "tabletop"
    assert snap["room"]["title"] == "Friday Playtest"
    unit = snap["combatants"][0]
    cid = unit["id"]
    init_stam = unit["sheet"]["stamina_max_full"]
    init_hp = unit["hp"]

    # Starter Token Mat includes the 5 boxes (including Injured), no auto-counted badges by
    # default, and `stamina_max` Ready tokens arranged in slightly diagonal lines of 5.
    box_ids = [b["id"] for b in unit["tokens_state"]["boxes"]]
    assert box_ids == ["ready", "spent", "held", "returning", "injured"]
    assert unit["tokens_state"]["show_counts"] is False
    toks = unit["tokens_state"]["tokens"]
    assert len(toks) == init_stam
    assert toks[1]["y"] > toks[0]["y"] and toks[1]["x"] > toks[0]["x"]  # diagonal downward slant
    if len(toks) >= 6:
        assert toks[5]["y"] == toks[0]["y"] and toks[5]["x"] > toks[4]["x"]  # new column of 5

    # Paperclips include Stamina, HP, and Escalation strips without auto-delta by default.
    ps = unit["paperclips_state"]
    assert ps["show_delta"] is False
    assert ps["esc_clips"][0]["id"] == "esc" and ps["esc_clips"][0]["value"] == 0
    room.apply_action(
        "p1",
        {
            "action": "clip_move",
            "combatant_id": cid,
            "track": "escalation",
            "clip_id": "esc",
            "value": 3,
        },
    )
    esc_logs = [e for e in room.log if e["kind"] == "escalation"]
    assert len(esc_logs) == 1 and "0 -> 3 (+3)" in esc_logs[0]["summary"]
    room.apply_action(
        "p1",
        {
            "action": "clip_move",
            "combatant_id": cid,
            "track": "escalation",
            "clip_id": "esc",
            "value": 0,
        },
    )
    assert [e for e in room.log if e["kind"] == "escalation"] == []  # net no-op cancelled

    # 1. Debounced paperclip moves coalesce into a single log entry (`init -> init-2 -> init-4`).
    room.apply_action(
        "p1",
        {"action": "clip_move", "combatant_id": cid, "clip_id": "ready", "value": init_stam - 2},
    )
    room.apply_action(
        "p1",
        {"action": "clip_move", "combatant_id": cid, "clip_id": "ready", "value": init_stam - 4},
    )
    clip_logs = [e for e in room.log if e["kind"] == "stamina"]
    assert len(clip_logs) == 1
    assert f"{init_stam} -> {init_stam - 4} (-4)" in clip_logs[0]["summary"]

    # Nudging back to the starting value within the debounce window removes the no-op entry!
    room.apply_action(
        "p1",
        {"action": "clip_move", "combatant_id": cid, "clip_id": "ready", "value": init_stam},
    )
    assert [e for e in room.log if e["kind"] == "stamina"] == []

    # 2. Multi-token drag from Ready -> Injured box logs cleanly & coalesces sequential drags.
    toks = unit["tokens_state"]["tokens"]
    injured_box = next(b for b in unit["tokens_state"]["boxes"] if b["id"] == "injured")
    ix, iy = injured_box["x"] + 30, injured_box["y"] + 45
    room.apply_action(
        "p1",
        {
            "action": "tokens_move",
            "combatant_id": cid,
            "moves": [{"id": toks[0]["id"], "x": ix, "y": iy}],
        },
    )
    room.apply_action(
        "p1",
        {
            "action": "tokens_move",
            "combatant_id": cid,
            "moves": [
                {"id": toks[1]["id"], "x": ix + 24, "y": iy},
                {"id": toks[2]["id"], "x": ix + 48, "y": iy},
            ],
        },
    )
    tok_logs = [e for e in room.log if e["kind"] == "stamina"]
    assert len(tok_logs) == 1
    assert "moved 3 tokens" in tok_logs[0]["summary"]
    assert "Ready -> Injured" in tok_logs[0]["summary"]

    # 3. Dice roll logs raw individual faces immediately (and seals prior open debounce groups).
    snap_roll = room.apply_action(
        "p1", {"action": "roll_dice", "dice": [8, 8, 8], "actor": cid, "note": "longsword"}
    )
    last_roll = snap_roll["dice_history"][-1]
    assert last_roll["expr"] == "3d8"
    assert len(last_roll["dice"]) == 3
    assert all(1 <= d["value"] <= 8 for d in last_roll["dice"])
    assert "rolled 3d8 -> [" in snap_roll["log"][-1]["summary"]

    # 4. HP and Escalation track purely manually (changing HP never clamps stamina!).
    room.apply_action("p1", {"action": "set_hp", "combatant_id": cid, "hp": init_hp - 3})
    room.apply_action("p1", {"action": "set_escalation", "combatant_id": cid, "escalation": 2})
    snap_after = room.snapshot("p1")
    u_after = next(c for c in snap_after["combatants"] if c["id"] == cid)
    assert u_after["hp"] == init_hp - 3
    assert u_after["escalation"] == 2
    assert u_after["numbers_state"]["max_stam"] == init_stam  # zero auto-clamping!

    # 5. Undo reverts the escalation edit cleanly.
    snap_undo = room.undo("p1")
    u_undo = next(c for c in snap_undo["combatants"] if c["id"] == cid)
    assert u_undo["escalation"] == 0

    # 6. Seat ownership lock prevents another player from editing an exclusively claimed unit.
    room.join("p2", "Bob")
    room.update_seat(cid, player_id="p1", requester_id="p1")
    with pytest.raises(TabletopError) as exc_info:
        room.apply_action("p2", {"action": "set_hp", "combatant_id": cid, "hp": 1})
    assert exc_info.value.status == 403

    # 7. Reloading RoomManager from disk restores the TabletopRoom intact.
    mgr2 = RoomManager(tmp_path)
    reloaded = mgr2.get(room.room_id)
    assert isinstance(reloaded, TabletopRoom)
    r_snap = reloaded.snapshot("p1")
    assert r_snap["room"]["room_type"] == "tabletop"
    r_unit = next(c for c in r_snap["combatants"] if c["id"] == cid)
    assert r_unit["hp"] == init_hp - 3
    assert len(r_unit["sheet"]["loadouts"]) >= 1
    assert len(r_snap["dice_history"]) == 1


def test_tabletop_http_endpoint_roundtrip(tmp_path: Path) -> None:
    """HTTP creation and `POST /api/rooms/{id}/tabletop` work end-to-end."""
    mgr = RoomManager(tmp_path)
    server = ArenaHTTPServer(("127.0.0.1", 0), mgr, quiet=True)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    def http_json(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{base}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())  # type: ignore[no-any-return]

    try:
        created = http_json(
            "POST",
            "/api/rooms",
            {
                "scenario": "party_3v3",
                "room_type": "tabletop",
                "player_id": "p1",
                "player_name": "Alice",
            },
        )
        rid = created["room"]["room_id"]
        assert created["room"]["room_type"] == "tabletop"
        cid = created["combatants"][0]["id"]

        # Move unit freely on map via /tabletop endpoint.
        moved = http_json(
            "POST",
            f"/api/rooms/{rid}/tabletop",
            {"player_id": "p1", "action": "move_unit", "combatant_id": cid, "pos": [2, 2]},
        )
        u0 = next(c for c in moved["combatants"] if c["id"] == cid)
        assert u0["pos"] == [2, 2]

        # Wait past short debounce to confirm second log entry does not overwrite first.
        room_obj = mgr.get(rid)
        assert isinstance(room_obj, TabletopRoom)
        room_obj.debounce_seconds = 0.01
        time.sleep(0.02)
        moved2 = http_json(
            "POST",
            f"/api/rooms/{rid}/tabletop",
            {"player_id": "p1", "action": "move_unit", "combatant_id": cid, "pos": [4, 2]},
        )
        move_logs = [e for e in moved2["log"] if e["kind"] == "move"]
        assert len(move_logs) == 2

        # Room appears in /api/rooms with room_type == "tabletop".
        rooms = http_json("GET", "/api/rooms")["rooms"]
        assert any(r["room_id"] == rid and r["room_type"] == "tabletop" for r in rooms)
    finally:
        server.shutdown()
        server.server_close()
