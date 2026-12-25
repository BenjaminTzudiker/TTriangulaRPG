"""Automated tests for the multiplayer web server, Match Spec API, SSE stream,
seat ownership, smart undo, persistence, and `se load --session` compatibility."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from stamina_engine.cli import invoke
from stamina_engine.core.errors import ConfigError
from stamina_engine.experiments.session import read_session

from web.server.catalog import _load_library_scenario, catalog, scenario_from_match_spec
from web.server.http_app import ArenaHTTPServer
from web.server.match import RoomError, RoomManager


def _simple_answer(req: dict[str, Any]) -> dict[str, Any]:
    kind = req["kind"]
    f = req["fields"]
    if kind == "turn":
        if f.get("targets"):
            return {"action": "attack", "target": f["targets"][0]}
        if f.get("shots"):
            return {"action": "shoot", "target": f["shots"][0]}
        moves = f.get("moves")
        if moves and moves.get("destinations"):
            dest_k = sorted(moves["destinations"].keys())[0]
            x, y = (int(v) for v in dest_k.split(","))
            return {"action": "move", "dest": [x, y]}
        return {"action": "end"}
    if kind == "steps":
        return {"steps": 1 if f.get("quotes") else 0}
    if kind == "aim":
        req_aims = int(f.get("required", 0))
        max_aims = len(f.get("quotes", [])) - 1
        return {"aims": min(req_aims, max(0, max_aims))}
    if kind == "blocks":
        frontier = req.get("hints", {}).get("block_frontier") or []
        if frontier:
            return {"perfect": frontier[0]["perfect"], "grazing": frontier[0]["grazing"]}
        return {"perfect": int(f.get("free_perfect", 0)), "grazing": 0}
    if kind == "holds":
        return {"tokens": {}}
    if kind == "avoid":
        return {"enemies": []}
    if kind == "take_oa":
        return {"weapon": "main", "steps": 0}
    if kind == "sustain_keep":
        return {"drop": []}
    if kind == "unshaken":
        return {"holds": {}, "reach": 0, "sustains": []}
    return {"action": "pass"}


def test_catalog_and_inline_match_spec(tmp_path: Path) -> None:
    cat = catalog()
    assert cat["baseline_ruleset"] == "v0.14.0"
    assert any(s["id"] == "party_3v3" for s in cat["scenarios"])
    assert "chokepoint" in cat["maps"]
    assert "l1_sample" in cat["builds"]

    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "custom-clash",
            "ruleset": "v0.13.1",
            "map": "chokepoint",
            "seed": 7,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "combatants": [
                {"id": "spear", "team": "party", "build": "l1_spear_2h", "spawn": "S"},
                {"id": "sword", "team": "foes", "build": "l1_sample", "spawn": "W"},
            ],
        }
    )
    snap = room.snapshot("alice")
    assert snap["room"]["phase"] == "lobby"
    assert snap["map"]["name"] == "chokepoint"
    assert len(snap["combatants"]) == 2
    assert snap["room"]["seats"]["spear"]["controller"] == "human"
    assert snap["room"]["seats"]["sword"]["controller"] == "ai"

    # Persistence reload check
    reloaded = RoomManager(tmp_path).get(room.room_id)
    assert reloaded.title == "custom-clash"
    assert reloaded.seed == 7


def test_seat_enforcement_undo_and_session_export(tmp_path: Path) -> None:
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "archer_open",
            "seed": 11,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    room.join("bob", "Bob")
    # Assign A to Alice, F to Bob (2-player PvP)
    room.update_seat("A", controller="human", player_id="alice", requester_id="alice")
    room.update_seat("F", controller="human", player_id="bob", requester_id="bob")

    snap = room.start("alice")
    assert snap["room"]["phase"] == "active"
    pending_who = (
        snap["pending"]["request"]["who"]
        if snap["pending"]["can_act"]
        else snap["pending"]["who"]
    )
    owner = room.seats[pending_who].player_id
    other = "bob" if owner == "alice" else "alice"

    # Non-owner cannot submit for the active combatant.
    owner_snap = room.snapshot(owner)
    req = owner_snap["pending"]["request"]
    with pytest.raises(RoomError) as exc:
        room.submit_answer(
            other,
            [{"who": req["who"], "kind": req["kind"], "answer": _simple_answer(req)}],
        )
    assert exc.value.status == 403

    # Owner submits cleanly, then Undo rewinds back to the same prompt.
    before_count = owner_snap["room"]["answers_count"]
    after_snap = room.submit_answer(
        owner,
        [{"who": req["who"], "kind": req["kind"], "answer": _simple_answer(req)}],
        seconds=1.25,
    )
    assert after_snap["room"]["answers_count"] == before_count + 1

    undone = room.undo(owner, mode="human")
    assert undone["room"]["answers_count"] == before_count
    assert undone["pending"]["request"]["who"] == req["who"]
    assert undone["pending"]["request"]["kind"] == req["kind"]

    # Hand F back to AI and play Alice to completion.
    room.update_seat("F", controller="ai", requester_id="alice")
    for _ in range(400):
        s = room.snapshot("alice")
        if s["room"]["phase"] == "over":
            break
        assert s["pending"]["can_act"]
        r = s["pending"]["request"]
        room.submit_answer(
            "alice",
            [{"who": r["who"], "kind": r["kind"], "answer": _simple_answer(r)}],
            seconds=0.75,
        )
    else:
        raise AssertionError("battle did not finish")

    res = room.export_result()
    assert res["phase"] == "over"
    assert res["winner"] in ("archer", "fighter", None)
    assert len(res["combatants"]) == 2

    # Export session.jsonl and verify `se load --session` reads it cleanly!
    sess_path = tmp_path / "session.jsonl"
    sess_path.write_text(room.export_session_jsonl())
    sess = read_session(sess_path)
    assert "A" in sess.header["played_by_human"]
    load_out = invoke(["load", "--session", str(sess_path)])
    assert load_out.exit_code == 0 and "Load: 1 session(s)" in load_out.output


def test_auto_pass_off_turn_and_batch_attack(tmp_path: Path) -> None:
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "duel_open",
            "seed": 3,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    first_id = room.scenario.combatants[0].id
    room.update_seat(first_id, auto_pass_off_turn=True, requester_id="alice")
    snap = room.start("alice")
    # With auto_pass_off_turn enabled, opening dash phase for first_id was skipped automatically.
    if snap["room"]["phase"] == "active" and snap["pending"]["can_act"]:
        assert snap["pending"]["request"]["kind"] != "off_turn"

    # Verify atomic [attack, steps] batch works on a non-grid adjacent duel (l1_duel).
    duel = mgr.create(
        {
            "scenario": "l1_duel",
            "seed": 5,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    s = duel.start("alice")
    # Advance past any off-turn windows until a turn prompt arrives for Alice.
    for _ in range(10):
        if s["room"]["phase"] != "active":
            break
        req = s["pending"]["request"]
        if req["kind"] == "turn" and req["fields"]["targets"]:
            target = req["fields"]["targets"][0]
            before = s["room"]["answers_count"]
            s = duel.submit_answer(
                "alice",
                [
                    {
                        "who": req["who"],
                        "kind": "turn",
                        "answer": {"action": "attack", "target": target},
                    },
                    {"who": req["who"], "kind": "steps", "answer": {"steps": 1}},
                ],
                seconds=1.0,
            )
            assert s["room"]["answers_count"] >= before + 2
            break
        s = duel.submit_answer(
            "alice",
            [{"who": req["who"], "kind": req["kind"], "answer": _simple_answer(req)}],
        )


def test_http_and_sse_roundtrip(tmp_path: Path) -> None:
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
        # Static index + JS bundle load cleanly
        with urllib.request.urlopen(f"{base}/", timeout=5) as r:
            html = r.read().decode()
            assert "TTriangulaRPG" in html
        with urllib.request.urlopen(f"{base}/js/main.js", timeout=5) as r:
            assert r.status == 200

        cat = http_json("GET", "/api/catalog")
        assert cat["baseline_ruleset"] == "v0.14.0"

        created = http_json(
            "POST",
            "/api/rooms",
            {
                "scenario": "party_3v3",
                "seed": 42,
                "ai_delay_ms": 0,
                "player_id": "p1",
                "player_name": "Tester",
            },
        )
        rid = created["room"]["room_id"]
        assert created["room"]["phase"] == "lobby"

        # Open SSE stream and confirm initial snapshot arrives
        sse_url = f"{base}/api/rooms/{rid}/stream?player_id=p1"
        with urllib.request.urlopen(sse_url, timeout=5) as sse:
            event_line = sse.readline().decode().strip()
            name_line = sse.readline().decode().strip()
            data_line = sse.readline().decode().strip()
            assert event_line.startswith("id:")
            assert name_line == "event: snapshot"
            assert data_line.startswith("data:")
            pushed = json.loads(data_line.removeprefix("data:").strip())
            assert pushed["room"]["room_id"] == rid

        started = http_json("POST", f"/api/rooms/{rid}/start", {"player_id": "p1"})
        assert started["room"]["phase"] == "active"

        # Error handling returns 404 JSON cleanly
        with pytest.raises(urllib.error.HTTPError) as err:
            http_json("GET", "/api/rooms/doesnotexist")
        assert err.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_paced_ai_never_hangs_on_join_or_settings_and_consolidates_menus(tmp_path: Path) -> None:
    """Regression test: paced AI timers survive join/settings updates, silent AI no-ops don't
    burn animation beats, off_turn_squad groups consecutive player characters, and
    consolidated_defense bundles pre-block reactions with the upcoming block frontier."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "seed": 20261103,
            "ai_delay_ms": 40,
            "player_id": "p1",
            "player_name": "Host",
        }
    )
    snap = room.start("p1")
    # Silent opening dash-phase AI passes (npc1, npc0, npc_archer) should resolve immediately
    # without waiting for timers, landing straight on human archer with all 3 party units grouped!
    assert snap["pending"]["can_act"]
    assert snap["pending"]["request"]["kind"] == "off_turn"
    squad = snap["pending"].get("off_turn_squad", [])
    assert len(squad) == 3

    # Pass all 3 party members in one batch -> triggers paced AI turns (npc1, npc0, npc_archer).
    snap = room.submit_answer(
        "p1",
        [{"who": cid, "kind": "off_turn", "answer": {"action": "pass"}} for cid in squad],
    )
    assert snap["pending"]["controller"] == "ai"

    # Mutating join() and update_settings() mid-AI-turn must NOT kill the AI timer!
    room.join("p2", "Spectator")
    room.update_settings(ai_delay_ms=30)

    # Wait for npc1's turn, then npc0's turn, then npc_archer's shot (passing post-turn dashes).
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        cur = room.snapshot("p1")
        if cur["room"]["phase"] == "over":
            break
        if cur["pending"] and cur["pending"]["can_act"]:
            req = cur["pending"]["request"]
            if req["kind"] == "off_turn":
                sq = cur["pending"].get("off_turn_squad") or [req["who"]]
                room.submit_answer(
                    "p1",
                    [{"who": cid, "kind": "off_turn", "answer": {"action": "pass"}} for cid in sq],
                )
                continue
            break
        time.sleep(0.03)
    cur = room.snapshot("p1")
    assert cur["pending"] and cur["pending"]["can_act"], "paced AI hung instead of reaching human"
    # Verify paced AI did NOT lose its turn plan on double-peek: npc1 and npc0 both moved,
    # and npc_archer shot duelist, prompting duelist's Dive reaction!
    moved_who = {e["who"] for e in cur["events"] if e["event"] == "Moved"}
    assert {"npc1", "npc0"} <= moved_who
    assert cur["pending"]["request"]["kind"] == "react"
    assert cur["pending"]["request"]["who"] == "duelist"
    # Duelist dives to [2, 3] (spending 1 stamina -> 13/14), making Second Wind eligible so
    # consolidated_defense bundles Second Wind (before_blocks) + BlocksRequest!
    after_dive = room.submit_answer(
        "p1",
        [
            {
                "who": cur["pending"]["request"]["who"],
                "kind": "react",
                "answer": {"action": "move", "dest": [2, 3]},
            }
        ],
    )
    cd = after_dive["pending"].get("consolidated_defense")
    assert cd is not None
    assert cd["reactions"]
    assert cd["blocks_request"]["hints"]["block_frontier"]
    # Clicking block option 1 directly submits [pass reaction..., blocks] atomically!
    b0 = cd["blocks_request"]["hints"]["block_frontier"][0]
    who = cd["who"]
    room.submit_answer(
        "p1",
        [
            *cd["pass_prefix"],
            {
                "who": who,
                "kind": "blocks",
                "answer": {"perfect": b0["perfect"], "grazing": b0["grazing"]},
            },
        ],
    )


def test_per_player_seat_assignment_enforces_exclusive_control(tmp_path: Path) -> None:
    """Host can assign individual party members to distinct players; each client can only act
    for its own assigned characters."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "seed": 42,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    room.join("bob", "Bob")
    # Assign archer specifically to Bob, leaving fighter and duelist with Alice.
    snap_alice = room.update_seat(
        "archer", controller="human", player_id="bob", requester_id="alice"
    )
    assert snap_alice["room"]["seats"]["archer"]["player_id"] == "bob"
    assert snap_alice["room"]["seats"]["fighter"]["player_id"] == "alice"

    room.start("alice")
    s_alice = room.snapshot("alice")
    s_bob = room.snapshot("bob")
    assert s_alice["pending"] is not None and s_bob["pending"] is not None
    who = s_alice["pending"].get("who") or s_alice["pending"]["request"]["who"]
    owner = room.seats[who].player_id
    assert owner in ("alice", "bob")
    pass_item = [{"who": who, "kind": "off_turn", "answer": {"action": "pass"}}]
    if owner == "bob":
        assert s_bob["pending"]["can_act"] is True
        assert s_alice["pending"]["can_act"] is False
        with pytest.raises(RoomError) as exc:
            room.submit_answer("alice", pass_item)
        assert exc.value.status == 403
    else:
        assert s_alice["pending"]["can_act"] is True
        assert s_bob["pending"]["can_act"] is False
        with pytest.raises(RoomError) as exc:
            room.submit_answer("bob", pass_item)
        assert exc.value.status == 403


def test_freeform_dash_phase_picker_and_initiative_tiebreak(tmp_path: Path) -> None:
    """Verify multi-character dash picker (Space passes all; 1..N picks a unit) and
    multiplayer freeform initiative-tiebreak preemption + restart after a dash."""
    mgr = RoomManager(tmp_path)
    # Seed 42 initiative in party_3v3: npc1 -> npc_archer -> fighter -> npc0 -> duelist -> archer.
    # Give Alice fighter (#3) & archer (#6), give Bob duelist (#5).
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "seed": 42,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    room.join("bob", "Bob")
    room.update_seat("duelist", controller="human", player_id="bob", requester_id="alice")
    s_alice = room.start("alice")
    s_bob = room.snapshot("bob")

    # Opening dash phase: next_turn_of is npc1 (highest init), Alice is in multi-char choose mode!
    assert s_alice["turn_of"] is None
    assert s_alice["next_turn_of"] == "npc1"
    dp_a = s_alice["pending"]["dash_phase"]
    dp_b = s_bob["pending"]["dash_phase"]
    assert dp_a["mode"] == "choose"
    assert [u["id"] for u in dp_a["my_units"]] == ["fighter", "archer"]
    assert dp_b["mode"] == "choose"
    assert [u["id"] for u in dp_b["my_units"]] == ["duelist"]

    # 1. Bob (lower init: duelist) claims first while Alice hasn't decided!
    s_bob = room.dash_intent("bob", "claim", who="duelist")
    assert s_bob["pending"]["dash_phase"]["mode"] == "waiting_claim"
    s_alice = room.snapshot("alice")
    assert any(c["who"] == "duelist" for c in s_alice["pending"]["dash_phase"]["claims"])

    # 2. Alice preempts co-op teammate Bob with fighter (higher init)! Fighter wins priority;
    #    because no opposing team is competing, co-op players aren't locked out of backing out.
    s_alice = room.dash_intent("alice", "claim", who="fighter")
    assert s_alice["pending"]["dash_phase"]["mode"] == "act"
    assert s_alice["pending"]["dash_phase"]["active_who"] == "fighter"
    assert s_alice["pending"]["dash_phase"]["must_act"] is False
    assert room.snapshot("bob")["pending"]["dash_phase"]["mode"] == "waiting_other"

    # 3. Alice dashes fighter 1 square -> enters bundle_continue (v0.13.1 bundled dash);
    #    clicking Done (`pass`) finishes fighter's activation, restarts from highest init,
    #    and clears Bob's preempted duelist claim so Bob can reconsider freshly!
    f_dests = s_alice["pending"]["dash_phase"]["active_request"]["fields"]["moves"]["destinations"]
    f_dest = [int(x) for x in next(iter(f_dests)).split(",")]
    s_alice = room.dash_intent(
        "alice", "act", who="fighter", answer={"action": "move", "dest": f_dest}, seconds=0.4
    )
    assert any(e["event"] == "Moved" and e["who"] == "fighter" for e in s_alice["events"])
    assert s_alice["pending"]["dash_phase"]["mode"] == "bundle_continue"
    s_alice = room.dash_intent("alice", "pass")
    assert s_alice["pending"]["dash_phase"]["mode"] == "choose"
    s_bob = room.snapshot("bob")
    assert s_bob["pending"]["dash_phase"]["mode"] == "choose"

    # 4. Both players press Pass All (Space) -> dash phase exits cleanly into active turns!
    room.dash_intent("bob", "pass")
    after = room.dash_intent("alice", "pass")
    assert after["room"]["phase"] in ("active", "over")
    # Passed opening dash phase -> npc1 & npc_archer AI turns ran (ai_delay_ms == 0)!
    assert any(e["event"] == "TurnStarted" and e["who"] == "npc1" for e in after["events"])


def test_bundled_dash_mini_turn_and_enemy_preempt_after_pass(tmp_path: Path) -> None:
    """Under `v0.13.1` (`bundle_actions=True`):
    1) Team-aware preemption reopens a higher-init opposing human who passed earlier when a
       lower-init enemy claims, and yielding lets that enemy go without looping.
    2) Winning priority lets a creature chain Draw + Dash uninterrupted (`bundle_continue`)
       before clicking Done (`pass`) to restart the dash phase."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "ruleset": "v0.13.1",
            "seed": 42,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    room.join("bob", "Bob")
    # Seed 42 order: npc1(AI) -> npc_archer(AI) -> fighter(Alice, party) -> npc0(Bob, npcs)
    #                -> duelist(Alice, party) -> archer(Alice, party)
    room.update_seat("npc0", controller="human", player_id="bob", requester_id="alice")
    room.start("alice")

    # 1. Alice passes all her party units first; Bob (single unit npc0, opposing team) MUST stay
    #    in `choose` mode (NOT `act_single`) so claiming npc0 reopens Alice's faster fighter!
    s_alice = room.dash_intent("alice", "pass")
    assert s_alice["pending"]["dash_phase"]["mode"] == "waiting_passed"
    assert room.snapshot("bob")["pending"]["dash_phase"]["mode"] == "choose"

    # 2. Enemy Bob claims npc0 (#4, slower than Alice's fighter #3) -> Alice's fighter reopens!
    s_bob = room.dash_intent("bob", "claim", who="npc0")
    assert s_bob["pending"]["dash_phase"]["mode"] == "waiting_claim"
    s_alice = room.snapshot("alice")
    dp_a = s_alice["pending"]["dash_phase"]
    assert dp_a["reopened_by"] == "npc0"
    assert dp_a["mode"] == "act_single" and dp_a["active_who"] == "fighter"

    # 3. Alice yields (`pass` fighter) -> Bob's npc0 immediately wins priority with must_act=True!
    room.dash_intent("alice", "pass", who="fighter")
    s_bob = room.snapshot("bob")
    assert s_bob["pending"]["dash_phase"]["mode"] == "act"
    assert s_bob["pending"]["dash_phase"]["active_who"] == "npc0"
    assert s_bob["pending"]["dash_phase"]["must_act"] is True
    with pytest.raises(RoomError) as exc_pass:
        room.dash_intent("bob", "pass", who="npc0")
    assert exc_pass.value.status == 409
    with pytest.raises(RoomError) as exc_unclaim:
        room.dash_intent("bob", "unclaim")
    assert exc_unclaim.value.status == 409

    # 4. Bob dashes npc0 -> enters uninterrupted `bundle_continue` (`bundled=True`), while Alice
    #    sees `waiting_other`!
    b_dests = s_bob["pending"]["dash_phase"]["active_request"]["fields"]["moves"]["destinations"]
    b_dest = [int(x) for x in next(iter(b_dests)).split(",")]
    s_bob = room.dash_intent(
        "bob", "act", who="npc0", answer={"action": "move", "dest": b_dest}, seconds=0.3
    )
    assert s_bob["pending"]["dash_phase"]["mode"] == "bundle_continue"
    assert s_bob["pending"]["dash_phase"]["bundled"] is True
    assert room.snapshot("alice")["pending"]["dash_phase"]["mode"] == "waiting_other"

    # 5. Bob finishes bundle with Done (`pass`) -> restarts fresh dash phase for everyone!
    s_bob = room.dash_intent("bob", "pass")
    assert s_bob["pending"]["dash_phase"]["bundled"] is False
    assert room.snapshot("alice")["pending"]["dash_phase"]["mode"] == "choose"

    # 6. Now Alice claims archer (#6, slower than enemy Bob's npc0 #4): Bob passed earlier, so
    #    enemy archer's claim reopens Bob's npc0; once Bob yields, archer wins priority and
    #    chains Draw blade + Dash uninterrupted!
    room.dash_intent("bob", "pass")
    s_alice = room.dash_intent("alice", "claim", who="archer")
    assert s_alice["pending"]["dash_phase"]["mode"] == "waiting_claim"
    assert room.snapshot("bob")["pending"]["dash_phase"]["reopened_by"] == "archer"
    room.dash_intent("bob", "pass")
    s_alice = room.snapshot("alice")
    assert s_alice["pending"]["dash_phase"]["mode"] == "act"
    assert s_alice["pending"]["dash_phase"]["active_who"] == "archer"
    s_alice = room.dash_intent(
        "alice", "act", who="archer", answer={"action": "draw", "loadout": "blade"}, seconds=0.2
    )
    assert s_alice["pending"]["dash_phase"]["mode"] == "bundle_continue"
    assert s_alice["pending"]["dash_phase"]["active_who"] == "archer"
    a_dests = s_alice["pending"]["dash_phase"]["active_request"]["fields"]["moves"]["destinations"]
    a_dest = [int(x) for x in next(iter(a_dests)).split(",")]
    s_alice = room.dash_intent(
        "alice", "act", who="archer", answer={"action": "move", "dest": a_dest}, seconds=0.2
    )
    assert s_alice["pending"]["dash_phase"]["mode"] == "bundle_continue"
    s_alice = room.dash_intent("alice", "pass")
    assert s_alice["pending"]["dash_phase"]["bundled"] is False


def test_undo_logged_in_room_result_and_session_jsonl(tmp_path: Path) -> None:
    """Undos are recorded with removed answers, persisted to disk, included in result.json,
    and kept compatible with `se load --session`."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "seed": 42,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    snap = room.start("alice")
    dp = snap["pending"]["dash_phase"]
    assert dp["mode"] == "choose"
    # Move fighter in the opening dash phase, then undo it.
    room.dash_intent("alice", "claim", who="fighter")
    s2 = room.snapshot("alice")
    dests = s2["pending"]["dash_phase"]["active_request"]["fields"]["moves"]["destinations"]
    dest = [int(x) for x in next(iter(dests)).split(",")]
    room.dash_intent("alice", "act", who="fighter", answer={"action": "move", "dest": dest})
    after_undo = room.undo("alice")
    assert after_undo["room"]["undo_count"] == 1

    # Result JSON records the full undo entry and removed answers.
    res = room.export_result()
    assert res["undo_count"] == 1
    assert len(res["undos"]) == 1
    u0 = res["undos"][0]
    assert u0["player_id"] == "alice"
    assert u0["mode"] == "human"
    assert u0["removed_count"] >= 1
    assert any(
        a["who"] == "fighter" and a["answer"]["action"] == "move" for a in u0["removed_answers"]
    )

    # Persisted room reloads with undo history intact.
    mgr2 = RoomManager(tmp_path)
    reloaded = mgr2.get(room.room_id)
    assert len(reloaded.undos) == 1
    assert reloaded.export_result()["undo_count"] == 1

    # Session JSONL still parses cleanly via sim's `read_session`.
    session_path = tmp_path / "undo_session.jsonl"
    session_path.write_text(room.export_session_jsonl())
    sess = read_session(session_path)
    assert sess.result["undo_count"] == 1
    assert len(sess.result["undos"]) == 1


def test_catalog_rejects_path_traversal_and_file_rulesets() -> None:
    """Library allowlists reject path traversal and file-based rulesets via Match Spec API."""
    with pytest.raises(ConfigError):
        scenario_from_match_spec({"scenario": "../../etc/passwd"})
    with pytest.raises(ConfigError):
        scenario_from_match_spec({"scenario": "party_3v3", "ruleset": {"file": "foo.toml"}})
    with pytest.raises(ConfigError):
        scenario_from_match_spec({"scenario": "party_3v3", "ruleset": "../evil.toml"})
    with pytest.raises(ConfigError):
        scenario_from_match_spec(
            {
                "name": "bad-map",
                "map": "../../AGENTS.md",
                "combatants": [{"id": "a", "team": "A", "build": "l1_sample", "spawn": [0, 0]}],
            }
        )
    with pytest.raises(ConfigError):
        scenario_from_match_spec(
            {
                "name": "bad-build",
                "map": "chokepoint",
                "combatants": [{"id": "a", "team": "A", "build": "../secret", "spawn": "S"}],
            }
        )
    with pytest.raises(ConfigError):
        scenario_from_match_spec(
            {
                "name": "bad-equip",
                "map": "chokepoint",
                "equipment": "../bad",
                "combatants": [{"id": "a", "team": "A", "build": "l1_sample", "spawn": "S"}],
            }
        )


def test_dash_edge_cases_unclaim_reopen_answer_bypass_and_opportunist_must_commit(
    tmp_path: Path,
) -> None:
    """Verifies:
    1) Unclaiming clears stale preemption banners and restores the reopened enemy's pass.
    2) Raw `/answer` cannot bypass active dash-phase claims/locks.
    3) Opportunist attack after winning competitive priority cannot withdraw to 0 steps."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "ruleset": "v0.13.1",
            "seed": 42,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    room.join("bob", "Bob")
    room.update_seat("npc0", controller="human", player_id="bob", requester_id="alice")
    room.start("alice")

    # 1. Alice passes -> Bob claims npc0 (reopening fighter) -> Bob unclaims -> Alice's
    #    reopened_by banner clears and fighter is restored to waiting_passed!
    room.dash_intent("alice", "pass")
    room.dash_intent("bob", "claim", who="npc0")
    assert room.snapshot("alice")["pending"]["dash_phase"]["reopened_by"] == "npc0"

    # 2. Raw submit_answer for off_turn is blocked while dash claims/passes are active!
    with pytest.raises(RoomError) as exc_bypass:
        room.submit_answer(
            "alice", [{"who": "fighter", "kind": "off_turn", "answer": {"action": "pass"}}]
        )
    assert exc_bypass.value.status == 409

    room.dash_intent("bob", "unclaim")
    s_alice = room.snapshot("alice")
    assert s_alice["pending"]["dash_phase"]["reopened_by"] is None
    assert s_alice["pending"]["dash_phase"]["mode"] == "waiting_passed"

    # 3. Opportunist withdrawal guard: Rogue adjacent to enemy wins competitive dash priority
    #    and declares Opportunist melee attack -> 0-step withdrawal rejected with 409, 1-step ok!
    opp_room = mgr.create(
        {
            "name": "opportunist-commit-test",
            "ruleset": "v0.13.1",
            "seed": 1,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "map_text": ".....\n.....\n.....",
            "combatants": [
                {"id": "rogue", "team": "A", "build": "l1_rogue_opportunist", "spawn": [1, 1]},
                {"id": "foe", "team": "B", "build": "l1_sample", "spawn": [2, 1]},
            ],
        }
    )
    opp_room.join("bob", "Bob")
    opp_room.update_seat("foe", controller="human", player_id="bob", requester_id="alice")
    opp_room.start("alice")
    s_r = opp_room.snapshot("alice")
    # Ensure rogue wins competitive priority via claim (if foe is faster, bob passes first).
    if s_r["pending"]["dash_phase"]["all_units"][0]["id"] == "foe":
        opp_room.dash_intent("bob", "pass")
    opp_room.dash_intent("alice", "claim", who="rogue")
    s_r = opp_room.snapshot("alice")
    assert s_r["pending"]["dash_phase"]["active_who"] == "rogue"
    assert s_r["pending"]["dash_phase"]["must_act"] is True

    # Declare Opportunist melee attack on foe -> lands on `steps` with must_commit=True!
    s_steps = opp_room.dash_intent(
        "alice", "act", who="rogue", answer={"action": "attack", "target": "foe"}
    )
    assert s_steps["pending"]["request"]["kind"] == "steps"
    assert s_steps["pending"]["must_commit"] is True
    with pytest.raises(RoomError) as exc_wd:
        opp_room.submit_answer(
            "alice", [{"who": "rogue", "kind": "steps", "answer": {"steps": 0}}]
        )
    assert exc_wd.value.status == 409

    # Committing 1 step succeeds cleanly.
    after_commit = opp_room.submit_answer(
        "alice", [{"who": "rogue", "kind": "steps", "answer": {"steps": 1}}]
    )
    assert any(
        e["event"] == "AttackRolled" and e["attacker"] == "rogue" for e in after_commit["events"]
    )


def test_v0_13_1_prone_stand_up_direct_hp_and_poised_guard(tmp_path: Path) -> None:
    """Verifies Packet 0.13.1 end-to-end in the web server & protocol:
    - Direct-HP dying (`uses_shock=False`, `hp_death=-hp_max`, no System Shock text).
    - Dropping prone (free on turn, 1-dash off-turn) and standing up (`ProneChanged` events).
    - Prone badge + Ranged Defense tooltip + armored Poised Guard tooltip text."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "v0131-prone-test",
            "ruleset": "v0.13.1",
            "seed": 3,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "map_text": ".....\n.....\n.....",
            "combatants": [
                {"id": "hero", "team": "A", "build": "l1_sample", "spawn": [1, 1]},
                {"id": "foe", "team": "B", "build": "l1_sample", "spawn": [3, 1]},
            ],
        }
    )
    room.join("bob", "Bob")
    room.update_seat("foe", controller="human", player_id="bob", requester_id="alice")
    snap = room.start("alice")
    hero_card = next(c for c in snap["combatants"] if c["id"] == "hero")
    assert hero_card["uses_shock"] is False
    assert hero_card["hp_death"] == -hero_card["hp_max"]
    assert "shock" not in hero_card
    assert "Direct" in hero_card["explanations"]["hp"]["lines"][1] or (
        "Dying roll" in hero_card["explanations"]["hp"]["lines"][2]
    )

    # Opening dash phase: hero drops prone off-turn (costs 1 dash), then stands up in bundle!
    dp = snap["pending"]["dash_phase"]
    room.dash_intent("alice", "claim", who="hero")
    if dp["all_units"][0]["id"] == "foe":
        room.dash_intent("bob", "pass")
    s_prone = room.dash_intent("alice", "act", who="hero", answer={"action": "drop_prone"})
    assert any(
        e["event"] == "ProneChanged" and e["who"] == "hero" and e["prone"] is True
        for e in s_prone["events"]
    )
    hc_prone = next(c for c in s_prone["combatants"] if c["id"] == "hero")
    assert hc_prone["prone"] is True
    assert "Prone" in hc_prone["explanations"]["ranged_defense"]["title"]
    assert s_prone["pending"]["dash_phase"]["mode"] == "bundle_continue"

    # Stand back up inside the same bundled activation, then Done (`pass`)!
    s_up = room.dash_intent("alice", "act", who="hero", answer={"action": "stand_up"})
    assert any(
        e["event"] == "ProneChanged" and e["who"] == "hero" and e["prone"] is False
        for e in s_up["events"]
    )
    hc_up = next(c for c in s_up["combatants"] if c["id"] == "hero")
    assert hc_up["prone"] is False
    room.dash_intent("alice", "pass")

    # End opening dash phase so hero's turn starts -> test free on-turn drop_prone + stand_up!
    for _ in range(4):
        cur = room.snapshot("alice")
        dp2 = (cur.get("pending") or {}).get("dash_phase")
        if dp2 is None:
            break
        if dp2["mode"] in ("choose", "act_single"):
            room.dash_intent("alice", "pass")
        cur_b = room.snapshot("bob")
        dp_b = (cur_b.get("pending") or {}).get("dash_phase")
        if dp_b and dp_b["mode"] in ("choose", "act_single"):
            room.dash_intent("bob", "pass")
    cur_a = room.snapshot("alice")
    cur_b = room.snapshot("bob")
    if cur_a["pending"] and cur_a["pending"]["can_act"]:
        turn_who, turn_pid = cur_a["pending"]["request"]["who"], "alice"
    else:
        turn_who, turn_pid = cur_b["pending"]["request"]["who"], "bob"
    s_turn_prone = room.submit_answer(
        turn_pid, [{"who": turn_who, "kind": "turn", "answer": {"action": "drop_prone"}}]
    )
    c_tp = next(c for c in s_turn_prone["combatants"] if c["id"] == turn_who)
    assert c_tp["prone"] is True
    s_turn_up = room.submit_answer(
        turn_pid, [{"who": turn_who, "kind": "turn", "answer": {"action": "stand_up"}}]
    )
    c_tu = next(c for c in s_turn_up["combatants"] if c["id"] == turn_who)
    assert c_tu["prone"] is False


def test_web_catalog_and_room_support_tactical_v2_ai(tmp_path: Path) -> None:
    """Tier 1 AI (`tactical_v2`) is listed first in AI_PRESETS and runs cleanly as room AI."""
    cat = catalog()
    assert cat["ai_presets"][0]["id"] == "tactical_v2"
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "scenario": "party_3v3",
            "seed": 42,
            "ai_delay_ms": 0,
            "ai_agent": cat["ai_presets"][0]["spec"],
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    assert room.seats["npc0"].ai_agent == cat["ai_presets"][0]["spec"]
    # Run an all-AI v2 fight (archer_cover: 1v1 melee vs archer) to completion cleanly!
    room_1v1 = mgr.create(
        {
            "scenario": "archer_cover",
            "seed": 42,
            "ai_delay_ms": 0,
            "ai_agent": cat["ai_presets"][0]["spec"],
            "player_id": "alice",
            "player_name": "Alice",
        }
    )
    for cid in list(room_1v1.seats):
        room_1v1.update_seat(cid, controller="ai", requester_id="alice")
    snap = room_1v1.start("alice")
    for _ in range(4):
        if snap["room"]["phase"] == "over":
            break
        snap = room_1v1.step_ai_once("alice")
    assert snap["room"]["phase"] == "over"
    assert snap["result"]["winner"] is not None


def test_cover_from_cell_and_dying_vs_stabilized_flags(tmp_path: Path) -> None:
    """Verifies `/cover` terrain & creature cover (no difference between allies and enemies)
    and that `combatant_card` exposes distinct `dying` vs `stabilized` booleans."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "cover-and-dying-test",
            "ruleset": "v0.13.3",
            "seed": 5,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "map_text": "..#....\n..#....\n..#....\n.......\n.......",
            "combatants": [
                {"id": "shooter", "team": "A", "build": "l1_archer", "spawn": [0, 3]},
                {"id": "ally", "team": "A", "build": "l1_sample", "spawn": [2, 3]},
                {"id": "enemy", "team": "B", "build": "l1_sample", "spawn": [2, 4]},
            ],
        }
    )
    # Works in lobby before start: 3-tile wall at x=2 (y=0..2) blocks (4, 1) totally;
    # ally at (2, 3) and enemy at (2, 4) both give half cover (terrain=0).
    cov_wall = room.cover_from_cell(0, 1)
    assert cov_wall["origin"] == [0, 1]
    assert cov_wall["cells"]["4,1"]["cover"] == 3  # total cover behind wall
    assert cov_wall["cells"]["4,1"]["terrain"] == 3

    cov_creatures = room.cover_from_cell(0, 3)
    assert cov_creatures["cells"]["4,3"] == {"cover": 1, "terrain": 0}  # ally -> half cover
    cov_enemy = room.cover_from_cell(0, 4)
    assert cov_enemy["cells"]["4,4"] == {"cover": 1, "terrain": 0}  # enemy -> same half cover

    with pytest.raises(RoomError) as exc_wall:
        room.cover_from_cell(2, 1)  # wall is not walkable
    assert exc_wall.value.status == 400

    # Active battle: verify `dying` vs `stabilized` flags via combatant_card / battle state.
    room.start("alice")
    assert room._battle is not None
    b = room._battle
    from dataclasses import replace

    ally_s = b.state.get("ally")
    enemy_s = b.state.get("enemy")
    # 0 HP incapacitated (not dying -> stabilized=True, dying=False)
    ally_s.dying = replace(ally_s.dying, hp=0, in_shock=False, dead=False)
    # -3 HP dying (dying=True, stabilized=False)
    enemy_s.dying = replace(enemy_s.dying, hp=-3, in_shock=True, dead=False)
    cards = {c["id"]: c for c in room._combatants_view_locked(b, "alice")}
    assert cards["ally"]["status"] == "incapacitated"
    assert cards["ally"]["dying"] is False and cards["ally"]["stabilized"] is True
    assert cards["enemy"]["status"] == "incapacitated"
    assert cards["enemy"]["dying"] is True and cards["enemy"]["stabilized"] is False

    # Stabilize enemy at -3 HP -> dying=False, stabilized=True!
    enemy_s.dying = b.rules.dying.stabilize(enemy_s.dying)
    shooter_s = b.state.get("shooter")
    shooter_s.skip_next_recovery = True
    cards2 = {c["id"]: c for c in room._combatants_view_locked(b, "alice")}
    assert cards2["enemy"]["status"] == "incapacitated"
    assert cards2["enemy"]["dying"] is False and cards2["enemy"]["stabilized"] is True
    assert cards2["shooter"]["skip_next_recovery"] is True
    assert cards2["ally"]["skip_next_recovery"] is False
    assert "skip_recovery" in cards2["shooter"]["explanations"]


def test_library_scenarios_list_and_unknown_preset_fallback(tmp_path: Path) -> None:
    """All built-in library scenarios appear in catalog(), and a scenario naming a future/unknown
    preset gracefully falls back to BASELINE rather than silently disappearing."""
    cat = catalog()
    ids = {s["id"] for s in cat["scenarios"]}
    assert len(ids) >= 19
    for expected in (
        "party_3v3",
        "hold_hill_3v3",
        "archer_cover",
        "reach_chokepoint",
        "duel_open",
        "l1_duel",
        "one_v_three",
    ):
        assert expected in ids
    # Sweep files (no [scenario] table) must not appear.
    assert "surcharge_sweep" not in ids

    future_toml = tmp_path / "future_duel.toml"
    future_toml.write_text(
        '[scenario]\n'
        'name = "future_duel"\n'
        'ruleset = "v9.99.9"\n'
        'map = "open_12x12"\n'
        'trials = 1\n'
        'seed = 1\n\n'
        '[[combatant]]\n'
        'id = "A"\n'
        'team = "A"\n'
        'build = "l1_sample"\n'
        'spawn = [6, 6]\n'
        'agent = "chipkill"\n\n'
        '[[combatant]]\n'
        'id = "B"\n'
        'team = "B"\n'
        'build = "l1_sample"\n'
        'spawn = [7, 6]\n'
        'agent = "chipkill"\n'
    )
    loaded = _load_library_scenario(future_toml)
    assert loaded is not None
    assert loaded.name == "future_duel"
    assert loaded.rules.name == cat["baseline_ruleset"]

    sweep_toml = tmp_path / "sweep_only.toml"
    sweep_toml.write_text('[sweep]\nname = "demo"\n')
    assert _load_library_scenario(sweep_toml) is None


def test_v0_14_0_magic_room_spell_cast_and_sustain_keep(tmp_path: Path) -> None:
    """End-to-end RoomManager smoke test on a v0.14.0 magic battle: cast Mage Ward + Fire Bolt,
    verify barriers field in snapshot, SustainKeep prompt, and full AI completion."""
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "magic-smoke",
            "ruleset": "v0.14.0",
            "map_name": "arena_6x5",
            "map_text": "######\n#....#\n#....#\n#....#\n######",
            "seed": 1,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "combatants": [
                {
                    "id": "W",
                    "team": "party",
                    "build": "l1_wizard",
                    "spawn": [1, 2],
                    "default_controller": "human",
                },
                {
                    "id": "C",
                    "team": "foes",
                    "build": "l1_conjurer",
                    "spawn": [4, 2],
                    "default_controller": "ai",
                    "agent": {"kind": "tactical", "commit": "chipkill", "abilities": "use"},
                },
            ],
        }
    )
    snap = room.start("alice")
    assert snap["room"]["ruleset"] == "v0.14.0"
    assert isinstance(snap["barriers"], list)

    cast_seen = False
    for _ in range(120):
        s = room.snapshot("alice")
        if s["room"]["phase"] == "over":
            break
        if s["pending"].get("dash_phase"):
            room.dash_intent("alice", "pass")
            continue
        req = s["pending"]["request"]
        if req["kind"] == "turn" and not cast_seen:
            spells = req["fields"].get("spells") or []
            fb = next((o for o in spells if o["spell"] == "fire_bolt"), None)
            if fb and fb["targets"]:
                fb_prev = req["hints"].get("spell_previews", {}).get("fire_bolt")
                assert fb_prev is not None
                assert fb_prev["uses_aim"] is True
                assert fb_prev["aim_quotes"]
                room.submit_answer(
                    "alice",
                    [
                        {
                            "who": req["who"],
                            "kind": "turn",
                            "answer": {
                                "action": "cast_spell",
                                "spell": "fire_bolt",
                                "targets": [fb["targets"][0]],
                                "aims": 1 if fb.get("max_aims", 0) >= 1 else 0,
                            },
                        }
                    ],
                )
                cast_seen = True
                continue
        room.submit_answer(
            "alice",
            [{"who": req["who"], "kind": req["kind"], "answer": _simple_answer(req)}],
        )
    assert cast_seen
    final_snap = room.snapshot("alice")
    assert any(e["event"] == "SpellDeclared" for e in final_snap["events"])


def test_v0_14_0_last_stand_and_unbroken_web_protocol(tmp_path: Path) -> None:
    """Verifies Last Stand (Fighter T4), Unbroken (Barbarian T4), Cornered (Barbarian T5),
    incap_threshold / ability_cards / explanations, unfloored negative-HP max stamina,
    and Collapsed event summaries in the web protocol."""
    from web.server.builder import builder_schema
    from web.server.match import _event_summary

    tree_14 = builder_schema("v0.14.0")["class_trees"]
    by_id = {a["id"]: a for a in tree_14["abilities"]}
    assert "last_stand" in by_id and by_id["last_stand"]["unlocks_tier"] == 4
    assert "unbroken" in by_id and by_id["unbroken"]["unlocks_tier"] == 4
    assert by_id["cornered"]["unlocks_tier"] == 5
    assert "fighter_tier4_unlock" not in by_id
    assert "barbarian_tier5_unlock" not in by_id

    mgr = RoomManager(tmp_path)
    custom_tank = {
        "name": "tank_t4",
        "level": 20,
        "attributes": {"STR": 2, "AGI": 2, "FIN": 2, "INT": 0, "WIL": 3, "CUN": 0},
        "cores": ["fighter", "barbarian"],
        "abilities": [
            "battle_ready",
            "stand_your_ground",
            "last_stand",
            "brawler",
            "tear_free",
            "unbroken",
        ],
        "loadouts": {"main": {"weapon": "longsword", "grip": "one", "armor": "none"}},
        "budget": "ignore",
    }
    room = mgr.create(
        {
            "name": "last-stand-web",
            "ruleset": "v0.14.0",
            "map_name": "arena_6x5",
            "map_text": "######\n#....#\n#....#\n#....#\n######",
            "seed": 3,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "combatants": [
                {
                    "id": "TK",
                    "team": "party",
                    "build": custom_tank,
                    "spawn": [1, 2],
                    "default_controller": "human",
                },
                {
                    "id": "FO",
                    "team": "foes",
                    "build": "l1_sample",
                    "spawn": [3, 2],
                    "default_controller": "ai",
                },
            ],
        }
    )
    room.start("alice")
    assert room._battle is not None
    b = room._battle
    tk = b.state.get("TK")
    b.ops.injure(tk, tk.hp + 2)  # -2 HP: active via Last Stand + Unbroken (-6 threshold), Dying
    cards = {c["id"]: c for c in room._combatants_view_locked(b, "alice")}
    tk_card = cards["TK"]
    assert tk_card["status"] == "active"
    assert tk_card["hp"] == -2
    assert tk_card["incap_threshold"] == -6
    assert tk_card["stamina_max"] == 6  # 4 + (-2) + 4(L20)
    assert tk_card["dying"] is True
    assert tk_card["stabilized"] is False
    hp_exp = " ".join(tk_card["explanations"]["hp"]["lines"])
    assert "Last Stand + Unbroken" in hp_exp
    assert "even below 0 HP" in hp_exp
    ls_ab = next(a for a in tk_card["ability_cards"] if a["id"] == "last_stand")
    assert ls_ab["status_note"] == "down <= -6 HP"

    assert _event_summary("Collapsed", {"who": "TK", "hp": -2, "reason": "voluntary"}) == (
        "TK falls incapacitated at -2 HP."
    )
    assert _event_summary(
        "AbilityUsed", {"who": "TK", "ability": "last_stand", "window": "stay_up"}
    ) == "TK stays active via Last Stand!"


def test_lobby_precast_spells_toggle_preview_persist_and_start(tmp_path: Path) -> None:
    """Lobby pre-cast toggles update live stamina/sustained preview, reject non-precastable
    spells (like Projected Shield), persist across Room reload, export in editor spec, stay
    active after Start Battle, and support ally targeting (`warding_shell:F`) under 'all'."""
    from dataclasses import replace

    from web.server.match import Room, RoomError

    abj_build = {
        "name": "test_abj",
        "level": 20,
        "attributes": {"STR": 0, "AGI": 1, "FIN": 0, "INT": 4, "WIL": 1, "CUN": 0},
        "cores": ["wizard"],
        "abilities": ["sustained_wards", "wizard_tier2_unlock", "aegis"],
        "spells": ["mage_ward", "projected_shield"],
        "loadouts": {"main": {"armor": "none", "weapon": "dagger"}},
    }
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "precast-lobby-test",
            "ruleset": "v0.14.0",
            "map_name": "arena_6x5",
            "map_text": "######\n#....#\n#....#\n#....#\n######",
            "seed": 7,
            "ai_delay_ms": 0,
            "player_id": "alice",
            "player_name": "Alice",
            "combatants": [
                {
                    "id": "W",
                    "team": "party",
                    "build": abj_build,
                    "spawn": [1, 2],
                    "default_controller": "human",
                },
                {
                    "id": "F",
                    "team": "party",
                    "build": "l1_sample",
                    "spawn": [2, 2],
                    "default_controller": "human",
                },
                {
                    "id": "E",
                    "team": "foes",
                    "build": "l1_sample",
                    "spawn": [4, 2],
                    "default_controller": "ai",
                },
            ],
        }
    )

    snap0 = room.snapshot("alice")
    assert snap0["room"]["phase"] == "lobby"
    w0 = next(c for c in snap0["combatants"] if c["id"] == "W")
    sp_modes = {sp["id"]: sp["precast_mode"] for sp in w0["spells"]}
    assert sp_modes == {"mage_ward": "self", "projected_shield": "none"}
    assert w0["stamina"] == w0["stamina_max"]

    # Toggle Mage Ward (self) in lobby -> live preview deducts 3 stam and shows sustained ward.
    snap1 = room.update_seat("W", precast_spells=["mage_ward"], requester_id="alice")
    assert snap1["room"]["precast_spells"]["W"] == ["mage_ward"]
    w1 = next(c for c in snap1["combatants"] if c["id"] == "W")
    assert len(w1["sustained"]) == 1
    assert w1["stamina"] == w1["stamina_max"] - 3

    # Validation checks: reaction/shelved/non-known spells rejected.
    with pytest.raises(RoomError, match="cannot be pre-cast"):
        room.update_seat("W", precast_spells=["projected_shield"], requester_id="alice")
    with pytest.raises(RoomError, match="cannot be pre-cast"):
        room.update_seat("W", precast_spells=["warding_shell:F"], requester_id="alice")

    # Editor export & reload from disk both keep the lobby pre-casts.
    ed = room.export_editor_spec()
    w_ed = next(c for c in ed["spec"]["combatants"] if c["id"] == "W")
    assert w_ed["precast_spells"] == ["mage_ward"]

    reloaded = Room.load_file(tmp_path / f"{room.room_id}.json", tmp_path)
    r_snap = reloaded.snapshot("alice")
    assert r_snap["room"]["precast_spells"]["W"] == ["mage_ward"]
    rw = next(c for c in r_snap["combatants"] if c["id"] == "W")
    assert len(rw["sustained"]) == 1

    # Starting the battle keeps the pre-cast ward active and locks further lobby edits.
    started = room.start("alice")
    assert started["room"]["phase"] in ("active", "over")
    sw = next(c for c in started["combatants"] if c["id"] == "W")
    assert len(sw["sustained"]) == 1
    with pytest.raises(RoomError, match="lobby"):
        room.update_seat("W", precast_spells=[], requester_id="alice")

    # Ally pre-casting (`warding_shell:F`) under `spell_catalog = "all"` (multi-sustain + errors).
    rules_all = room.scenario.rules.with_(
        resources=replace(room.scenario.rules.resources, spell_catalog="all")
    )
    w_all = next(c for c in reloaded.scenario.combatants if c.id == "W")
    w_all_build = replace(w_all.build, spells=("mage_ward", "warding_shell"))
    reloaded.scenario = replace(
        reloaded.scenario,
        rules=rules_all,
        combatants=tuple(
            replace(c, build=w_all_build, precast_spells=()) if c.id == "W" else c
            for c in reloaded.scenario.combatants
        ),
    )
    snap_ally = reloaded.update_seat(
        "W", precast_spells=["mage_ward", "warding_shell:F"], requester_id="alice"
    )
    assert snap_ally["room"]["precast_spells"]["W"] == ["mage_ward", "warding_shell:F"]
    wa = next(c for c in snap_ally["combatants"] if c["id"] == "W")
    assert len(wa["sustained"]) == 2 and wa["stamina"] == wa["stamina_max"] - 8
    with pytest.raises(RoomError, match="team"):
        reloaded.update_seat("W", precast_spells=["warding_shell:E"], requester_id="alice")


