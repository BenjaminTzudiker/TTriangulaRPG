"""Structured wire protocol (`web/server/protocol.py`): bijective answer encoding/decoding,
battlefield serialization, and 0ms hover hints."""

import json
from pathlib import Path
from typing import Any

import pytest
from stamina_engine.abilities.tree import TREE_ABILITIES
from stamina_engine.agents.broker import Broker
from stamina_engine.agents.decisions import (
    Agent,
    AimChoice,
    AimRequest,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CommitChoice,
    Commitment,
    ForcedMoveRequest,
    ForceMove,
    HoldRequest,
    Holds,
    OffTurnMove,
    Pass,
    TurnCommand,
)
from stamina_engine.core.errors import RulesError
from stamina_engine.experiments.runner import battle_for, trial_seed
from stamina_engine.experiments.scenario import load_scenario
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.pricing import FRESH, Pricing
from stamina_engine.rules.ruleset import BASELINE, preset

from web.server.protocol import (
    battlefield_wire,
    block_frontier,
    combatant_card,
    decision_hints,
    decode_answer,
    encode_answer,
    full_request,
    preview_combatant_card,
    request_kind,
)

SCENARIOS = (
    Path(__file__).resolve().parents[2] / "sim" / "src" / "stamina_engine" / "data" / "scenarios"
)


class _RoundTripAgent:
    """Wraps a real agent, encoding every answer to JSON, decoding it back, and verifying
    the round-trip matches and passes Broker validation."""

    def __init__(self, inner: Agent, rules: Any, seen_kinds: set[str]) -> None:
        self.inner = inner
        self.rules = rules
        self.seen_kinds = seen_kinds
        self.hints_checked = 0

    def _wrap(self, method: str, req: object) -> Any:
        kind = request_kind(req)
        self.seen_kinds.add(kind)
        wire = full_request(req, self.rules)
        # Must be pure JSON-serializable.
        json.dumps(wire)
        self.hints_checked += 1

        raw_answer = getattr(self.inner, method)(req)
        encoded = encode_answer(kind, raw_answer)
        json.dumps(encoded)
        decoded = decode_answer(req, encoded, self.rules)
        assert decoded == raw_answer, f"{kind}: {decoded!r} != {raw_answer!r}"
        return decoded

    def __getattr__(self, name: str) -> Any:
        if hasattr(self.inner, name):
            return lambda req: self._wrap(name, req)
        raise AttributeError(name)


def test_roundtrip_all_decisions_in_party_3v3() -> None:
    scenario = load_scenario(SCENARIOS / "party_3v3.toml")
    seed = trial_seed(scenario.seed, scenario.name, 0)
    plain = battle_for(scenario, seed, check=True)
    expected = plain.run()

    seen: set[str] = set()
    base = battle_for(scenario, seed, check=True)
    wrapped: dict[str, Agent] = {
        e.id: _RoundTripAgent(e.agent, scenario.rules, seen)  # type: ignore[misc]
        for e in base.entrants
    }
    replay = battle_for(scenario, seed, check=True, agents=wrapped)
    actual = replay.run()

    assert actual.log_sha256() == expected.log_sha256()
    assert {"turn", "steps", "blocks", "off_turn", "aim"} <= seen


def test_battlefield_and_combatant_card_serialization() -> None:
    scenario = load_scenario(SCENARIOS / "hold_hill_3v3.toml")
    field = scenario.battlefield
    assert field is not None
    w = battlefield_wire(field)
    assert w is not None
    assert w["width"] == field.width and w["height"] == field.height
    assert len(w["terrain"]) == field.height and len(w["terrain"][0]) == field.width
    json.dumps(w)

    seed = trial_seed(scenario.seed, scenario.name, 0)
    battle = battle_for(scenario, seed, check=True)
    obs = battle.observe(scenario.combatants[0].id)
    card = combatant_card(obs.me, shock=0, rules=scenario.rules)
    assert card["id"] == scenario.combatants[0].id
    assert card["recovery"] == obs.me.profile.recovery
    assert card["stamina_max_full"] == obs.me.profile.stamina_max
    assert card["attributes"]["STR"] == obs.me.gear.attributes.STR
    ex = card["explanations"]
    assert "melee_defense" in ex and "Base Melee Defense" in "\n".join(ex["melee_defense"]["lines"])
    assert "potential" in ex["ranged_defense"]
    assert "reacting / diving" in "\n".join(ex["ranged_defense"]["potential"]).lower()
    assert "reacting / diving" not in "\n".join(ex["ranged_defense"]["lines"]).lower()
    # Check archer's drawable backup shortsword shows up under MD potential bonuses.
    archer_obs = battle.observe("archer")
    archer_ex = combatant_card(archer_obs.me, shock=0, rules=scenario.rules)["explanations"]
    assert any(
        "shortsword" in line.lower() and "+2" in line
        for line in archer_ex["melee_defense"]["potential"]
    )
    assert "weapon" in ex and "Damage:" in "\n".join(ex["weapon"]["lines"])
    assert "armor" in ex and "movement" in ex and "hp" in ex and "stamina" in ex
    assert "end of your turn" in "\n".join(ex["escalation"]["lines"]).lower()
    assert card["ability_cards"]
    first_ab = card["ability_cards"][0]
    assert first_ab["name"] == "Second Wind"
    assert f"ability:{first_ab['id']}" in ex
    json.dumps(card)


def test_hints_and_dest_shorthand() -> None:
    scenario = load_scenario(SCENARIOS / "archer_cover.toml")
    seed = trial_seed(scenario.seed, scenario.name, 0)

    captured_turn: list[TurnCommand] = []
    captured_blocks: list[BlocksRequest] = []
    captured_avoid: list[AvoidOA] = []

    base = battle_for(scenario, seed, check=True)

    class _Spy:
        def __init__(self, inner: Agent) -> None:
            self.inner = inner

        def turn_command(self, req: TurnCommand) -> Any:
            if not captured_turn and req.moves is not None and req.moves.destinations:
                captured_turn.append(req)
            return self.inner.turn_command(req)

        def blocks(self, req: BlocksRequest) -> Any:
            if not captured_blocks:
                captured_blocks.append(req)
            return self.inner.blocks(req)

        def avoid(self, req: AvoidOA) -> Any:
            if not captured_avoid:
                captured_avoid.append(req)
            return self.inner.avoid(req)

        def __getattr__(self, name: str) -> Any:
            return getattr(self.inner, name)

    agents: dict[str, Agent] = {e.id: _Spy(e.agent) for e in base.entrants}
    battle_for(scenario, seed, check=True, agents=agents).run()

    assert captured_turn
    treq = captured_turn[0]
    hints = decision_hints(treq, scenario.rules)
    assert "cheapest_paths" in hints and hints["cheapest_paths"]
    assert "all_threats" in hints
    # Move shorthand via dest should decode to a valid Move accepted by Broker.
    dest = next(iter(treq.moves.destinations))  # type: ignore[union-attr]
    mv = decode_answer(treq, {"action": "move", "dest": [dest[0], dest[1]]}, scenario.rules)
    Broker({}, Pricing(scenario.rules)).check_path(
        treq.who, treq.observation.field, treq.moves, mv.path
    )

    if captured_blocks:
        breq = captured_blocks[0]
        frontier = block_frontier(breq, scenario.rules)
        assert frontier
        assert all("perfect" in row and "grazing" in row and "cost" in row for row in frontier)

    with pytest.raises(RulesError):
        decode_answer(treq, {"action": "bogus"}, scenario.rules)


def test_oa_hold_choice_protocol_and_event_summaries() -> None:
    from stamina_engine.agents.decisions import OAOption, OATake, Observation, TakeOA
    from stamina_engine.engine.events import OpportunityDeclined, OpportunityUnavailable
    from stamina_engine.model.build import load_build
    from stamina_engine.model.derive import derive
    from stamina_engine.rules.pricing import Quote, Track
    from stamina_engine.rules.ruleset import preset

    from web.server.match import format_event

    v133 = preset("v0.13.3")
    v132 = preset("v0.13.2")
    prof = derive(load_build("l1_sample"), v133)
    combatant_view = _dummy_view("a", prof)
    obs = Observation(
        round=1,
        order=("a", "b"),
        me=combatant_view,
        others=(_dummy_view("b", prof),),
        field=None,
    )
    req = TakeOA(
        who="a",
        observation=obs,
        context=(),
        target="b",
        leaving=(1, 1),
        cap=2,
        options=(OAOption("main", "longsword", (Quote((2,), Track.NONE),), ready_cap=2),),
        tokens=3,
        allow_hold_choice=True,
        ready_stamina=6,
    )
    assert encode_answer("take_oa", OATake("main", 1, use_held=0)) == {
        "weapon": "main",
        "steps": 1,
        "use_held": 0,
    }
    assert decode_answer(req, {"weapon": "main", "steps": 1, "use_held": 0}, v133) == OATake(
        "main", 1, use_held=0
    )
    assert decode_answer(req, {"weapon": "main", "steps": 1}, v133) == OATake("main", 1, None)

    card_133 = combatant_card(combatant_view, rules=v133)
    card_132 = combatant_card(combatant_view, rules=v132)
    assert "choose" in " ".join(card_133["explanations"]["holds"]["lines"])
    assert "spent before Ready" in " ".join(card_132["explanations"]["holds"]["lines"])

    # Hold the Line (reach_hold) counts toward Held stamina in tooltips and holds explanation
    reach_view = _dummy_view("a", prof, reach_hold=3)
    reach_card = combatant_card(reach_view, rules=v133)
    assert reach_card["reach_hold"] == 3
    assert any("Held: 3" in ln for ln in reach_card["explanations"]["stamina"]["lines"])
    assert any("Hold the Line" in ln for ln in reach_card["explanations"]["holds"]["lines"])

    dec = format_event(OpportunityDeclined("a", "b", (1, 1)))
    assert "declines OA" in dec["summary"]
    unav = format_event(OpportunityUnavailable("a", "b", (1, 1), "cap_too_low"))
    assert "cannot make OA" in unav["summary"] and "OA cap" in unav["summary"]


def _dummy_view(cid: str, prof: Any, *, reach_hold: int = 0) -> Any:
    from stamina_engine.agents.decisions import CombatantView
    from stamina_engine.rules.pricing import FRESH

    return CombatantView(
        id=cid,
        team="red" if cid == "a" else "blue",
        profile=prof,
        gear=prof.loadouts[0],
        hp=prof.hp_max,
        max_stamina=prof.stamina_max,
        stamina=prof.start_stamina - reach_hold,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 1),
        holds={},
        reach_hold=reach_hold,
        parked=0,
        free_move_left=prof.loadouts[0].movement,
        banked=0,
    )


def test_candidate_abilities_wire_and_preview_cards() -> None:
    # All 27 Packet candidate abilities render cleanly in preview_combatant_card().
    from stamina_engine.abilities.tree import is_ability_in_version
    from stamina_engine.spells.catalog import SHELVED_CATEGORIES_V0_14_0

    rules = preset(BASELINE)
    table = load_table(equipment_for(rules))
    ver = rules.resources.ability_catalog_version()
    all_ids = tuple(
        aid
        for aid, spec in TREE_ABILITIES.items()
        if is_ability_in_version(spec, ver) and aid not in SHELVED_CATEGORIES_V0_14_0
    )
    build = Build(
        name="all_candidates",
        level=20,
        attributes=Attributes(STR=4, AGI=4, FIN=4, INT=2, WIL=2, CUN=2),
        loadouts=(
            (
                "main",
                Loadout(
                    weapon="greatsword",
                    grip="two",
                    armor="medium",
                ),
            ),
        ),
        abilities=all_ids,
        budget="ignore",
    )
    profile = derive(build, rules, table)
    card = preview_combatant_card(profile, rules, table)
    json.dumps(card)
    card_ab_ids = {ab["id"] for ab in card["ability_cards"]}
    for aid in all_ids:
        assert aid in card_ab_ids, f"missing ability card for {aid}"
        assert f"ability:{aid}" in card["explanations"]

    # Round-trip encoding/decoding of every new candidate-ability answer payload.
    scenario = load_scenario(SCENARIOS / "party_3v3.toml")
    seed = trial_seed(scenario.seed, scenario.name, 0)
    battle = battle_for(scenario, seed, check=True)
    obs = battle.observe(scenario.combatants[0].id)

    c_req = Commitment(who="a", observation=obs, context=(), target="b", quotes=(), stamina=10)
    sweep_ans = CommitChoice(steps=2, sweep_cells=((1, 2), (2, 2)))
    enc_sweep = encode_answer("steps", sweep_ans)
    assert enc_sweep == {"steps": 2, "sweep_cells": [[1, 2], [2, 2]]}
    assert decode_answer(c_req, enc_sweep, rules) == sweep_ans

    aim_req = AimRequest(
        who="a",
        observation=obs,
        context=(),
        target="b",
        band="short",
        cover=0,
        required=0,
        quotes=(),
    )
    steady_ans = AimChoice(aims=2, use_hold=True)
    enc_steady = encode_answer("aim", steady_ans)
    assert enc_steady == {"aims": 2, "use_hold": True}
    assert decode_answer(aim_req, enc_steady, rules) == steady_ans

    h_req = HoldRequest(
        who="a", observation=obs, context=(), targets=("b",), stamina=5, allow_reach_hold=True
    )
    reach_ans = Holds(tokens={}, reach=3)
    enc_reach = encode_answer("holds", reach_ans)
    assert enc_reach == {"tokens": {}, "reach": 3}
    assert decode_answer(h_req, enc_reach, rules) == reach_ans

    av_req = AvoidOA(
        who="a",
        observation=obs,
        context=(),
        leaving=(0, 0),
        enemies=("b",),
        caps=(None,),
        on_turn=True,
        trackers=FRESH,
        stamina=5,
        affordable=2,
        extras=(1,),
        tear_free_str=3,
        max_hp_pay=8,
    )
    tf_ans = Avoid(enemies=("b",), hp_pay=1)
    enc_tf = encode_answer("avoid", tf_ans)
    assert enc_tf == {"enemies": ["b"], "hp_pay": 1}
    assert decode_answer(av_req, enc_tf, rules) == tf_ans

    ot_req = OffTurnMove(
        who="a", observation=obs, context=(), moves=None, hold_targets=("b",), hold_limit=3
    )
    dh_ans = Holds(tokens={"b": 2})
    enc_dh = encode_answer("off_turn", dh_ans)
    assert enc_dh == {"action": "hold", "tokens": {"b": 2}}
    assert decode_answer(ot_req, enc_dh, rules) == dh_ans

    fm_req = ForcedMoveRequest(
        who="a",
        observation=obs,
        context=(),
        target="b",
        origin=(3, 2),
        destinations=((3, 3), (3, 4)),
        ability="shove",
    )
    assert request_kind(fm_req) == "force_move"
    push_ans = ForceMove(dest=(3, 4))
    enc_push = encode_answer("force_move", push_ans)
    assert enc_push == {"action": "force_move", "dest": [3, 4]}
    assert decode_answer(fm_req, enc_push, rules) == push_ans
    assert decode_answer(fm_req, encode_answer("force_move", Pass()), rules) == Pass()


def test_thrown_weapon_card_hints_and_quick_throw_flow(tmp_path: Path) -> None:
    """Thrown weapons (javelin/dagger) expose thrown stats, tooltips, shot previews, AimRequest
    hints, and Quick Throw free-draw prompts (never mistaken for pre-block defense)."""
    from stamina_engine.model.build import Attributes, Build, Loadout
    from stamina_engine.model.derive import derive
    from stamina_engine.rules.ruleset import preset

    from web.server.match import RoomManager

    rules = preset("v0.13.3")
    b = Build(
        "thrower",
        2,
        Attributes(STR=2, AGI=0, FIN=1),
        (
            ("jav", Loadout(armor="none", weapon="javelin", grip="one", off_hand="shield")),
            ("sword", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
        ),
        ("fighter",),
        abilities=("quick_throw",),
        budget="ignore",
    )
    prof = derive(b, rules)
    card = preview_combatant_card(prof, rules)
    assert card["weapon"] == "javelin"
    assert card["weapon_ranged"] is False
    assert card["thrown_weapon"] == "javelin"
    assert card["thrown_base"] == 4
    assert card["thrown_band_width"] == 4  # 2 base + 1 Quick Throw + 1 odd(FIN)
    assert any("Thrown" in line for line in card["explanations"]["weapon"]["lines"])
    assert any("Quick Throw" in line for line in card["explanations"]["weapon"]["lines"])

    # Live room throw -> AimRequest hints -> WeaponThrown log -> Quick Throw free draw prompt!
    mgr = RoomManager(tmp_path)
    room = mgr.create(
        {
            "name": "quick-throw-test",
            "ruleset": "v0.13.3",
            "seed": 3,
            "ai_delay_ms": 0,
            "player_id": "p1",
            "player_name": "Hero",
            "map_text": "........\n........\n........",
            "combatants": [
                {"id": "Q", "team": "A", "build": b.to_dict(), "spawn": [1, 1]},
                {"id": "T", "team": "B", "build": "l1_sample", "spawn": [4, 1]},
            ],
            "seats": {
                "Q": {"controller": "human", "player_id": "p1"},
                "T": {"controller": "human", "player_id": "p1"},
            },
        }
    )
    def _sub(who: str, kind: str, ans: dict[str, Any]) -> dict[str, Any]:
        return room.submit_answer("p1", [{"who": who, "kind": kind, "answer": ans}])

    snap = room.start("p1")
    for _ in range(12):
        p = snap["pending"]
        assert p is not None
        if p.get("dash_phase") is not None:
            snap = room.dash_intent("p1", "pass")
            continue
        req0 = p["request"]
        if req0["kind"] == "turn" and req0["who"] == "Q":
            break
        if req0["kind"] == "off_turn":
            snap = _sub(req0["who"], "off_turn", {"action": "pass"})
        elif req0["kind"] == "turn":
            snap = _sub(req0["who"], "turn", {"action": "end"})
        elif req0["kind"] == "holds":
            snap = _sub(req0["who"], "holds", {"tokens": {}})
        else:
            break
    req = snap["pending"]["request"]
    assert req["kind"] == "turn" and req["who"] == "Q"
    assert "T" in req["fields"]["shots"]
    sp = req["hints"]["shot_previews"]["T"]
    assert sp["is_thrown"] is True and sp["weapon_name"] == "javelin"
    snap = _sub("Q", "turn", {"action": "shoot", "target": "T"})
    aim_req = snap["pending"]["request"]
    assert aim_req["kind"] == "aim" and aim_req["fields"]["thrown"] is True
    assert aim_req["hints"]["is_thrown"] is True and len(aim_req["hints"]["aim_damage"]) >= 1
    snap = _sub("Q", "aim", {"aims": 0})
    while snap["pending"] and snap["pending"]["request"]["who"] == "T":
        treq = snap["pending"]["request"]
        tk = treq["kind"]
        if tk == "react":
            snap = _sub("T", "react", {"action": "pass"})
        elif tk == "blocks":
            snap = _sub("T", "blocks", {"perfect": 0, "grazing": 0})
        else:
            snap = _sub("T", tk, {"action": "pass"})
    # Q gets the Quick Throw free draw prompt (NOT consolidated into pre-block defense!)
    qt_req = snap["pending"]["request"]
    assert qt_req["kind"] == "react_draw" and qt_req["who"] == "Q"
    assert snap["pending"].get("consolidated_defense") is None
    assert qt_req["fields"]["reason"] == "quick_throw"
    assert any(ev["event"] == "WeaponThrown" for ev in snap["events"])
    snap = _sub("Q", "react_draw", {"action": "draw", "loadout": "sword"})
    q_card = next(c for c in snap["combatants"] if c["id"] == "Q")
    assert q_card["weapon"] == "longsword" and q_card["main_thrown"] is False


def test_format_event_log_includes_costs_and_before_after_numbers() -> None:
    """Combat log summaries report exact stamina/HP deltas and before -> after values even in
    compact mode where standalone `Spent` lines are hidden."""
    from stamina_engine.engine.events import (
        AttackDeclared,
        AttackResolved,
        BlocksDeclared,
        HoldEnded,
        HoldSet,
        HoldSpent,
        HoldsReturned,
        Injured,
        Moved,
        OpportunityAvoided,
        OpportunityDeclared,
        Recovered,
        ShotDeclared,
        Spent,
        WeaponThrown,
    )

    from web.server.match import format_event_log

    events = [
        Spent("Barbarian", 2, "off_turn_move", "on_turn", (2,), 14),
        Moved("Barbarian", (8, 5), (9, 4), "off_turn"),
        AttackDeclared("Reinholt", "Fighter", 3),
        Spent("Reinholt", 12, "attack", "on_turn", (3, 4, 5), 11),
        BlocksDeclared("Fighter", 2, 1, 0),
        Spent("Fighter", 4, "block", "none", (1, 2, 1), 11),
        AttackResolved("Reinholt", "Fighter", 59, 1, 0, 13, 1, 13),
        Injured("Fighter", 13, -1, 0, 0, "incapacitated"),
        HoldSet("Reinholt", "*", 3, 8),
        Recovered("Reinholt", 7, 0, 15),
        OpportunityAvoided("Duelist", (4, 5), ("Reinholt",)),
        Spent("Duelist", 4, "avoid", "none", (4,), 9),
        OpportunityDeclared("Reinholt", "Duelist", "main", 1),
        HoldSpent("Reinholt", "*", 2),
        HoldEnded("Reinholt", "*", "spent", 0),
        Spent("Reinholt", 2, "opportunity", "none", (2,), 13),
        HoldsReturned("Lune", 2, 3),
        ShotDeclared("Hero", "Foe", 0, "band 1", 0),
        Spent("Hero", 5, "shot", "on_turn", (5,), 8),
        WeaponThrown("Hero", "javelin", "main"),
    ]
    formatted = format_event_log(events, uses_shock=False)
    by_event = {e["event"]: e["summary"] for e in formatted}

    assert by_event["Moved"] == "Barbarian dashes [8, 5] -> [9, 4] (-2 stam, 16 -> 14)."
    assert by_event["AttackDeclared"] == (
        "Reinholt attacks Fighter (3 steps, -12 stam [3+4+5], 23 -> 11)."
    )
    assert by_event["BlocksDeclared"] == (
        "Fighter blocks: 2 perfect, 1 grazing (-4 stam [1+2+1], 15 -> 11)."
    )
    assert by_event["AttackResolved"] == (
        "Fighter takes 13 injury (59 dmg: 13 grazing, 1 armor, 1 crit)."
    )
    assert by_event["Injured"] == "Fighter loses 13 HP (HP 12 -> -1, stam 0) [incapacitated]."
    assert by_event["HoldSet"] == "Reinholt holds 3 stam on entire reach (ready 11 -> 8)."
    assert by_event["Recovered"] == "Reinholt recovers +7 stam (8 -> 15)."
    assert by_event["OpportunityAvoided"] == "Duelist pays off Reinholt (-4 stam, 13 -> 9)."
    assert by_event["OpportunityDeclared"] == (
        "Reinholt makes an OA on Duelist (1 step, main, -4 stam (2 held + 2 ready), 15 -> 13)."
    )
    assert by_event["HoldsReturned"] == "Lune regains 2 returning stam (1 -> 3)."
    assert by_event["ShotDeclared"] == (
        "Hero throws javelin at Foe (0 aim, band 1, no cover, -5 stam, 13 -> 8)."
    )
    # Full (non-compact) Spent lines also show starting -> ending stamina.
    avoid_spent = formatted[11]["summary"]
    assert avoid_spent == "Duelist spends 4 stam (avoid, 13 -> 9)."


def test_v0_13_4_protocol_slip_footwork_slip_away_and_off_balance() -> None:
    """Roundtrip encoding/decoding & hints for v0.13.4 Opportunist slip, Duelist Footwork,
    Slip Away melee dive, Off-Balance cards/events, and Trained Guard ability details."""
    from dataclasses import replace

    from stamina_engine.agents.decisions import (
        Attack,
        CombatantView,
        DiveRequest,
        ForcedMoveRequest,
        ForceMove,
        MoveOptions,
        Observation,
        OffTurnMove,
    )
    from stamina_engine.engine.events import OpportunityUnavailable
    from stamina_engine.grid.battlefield import parse_map
    from stamina_engine.model.build import Attributes, Build, Loadout
    from stamina_engine.model.derive import derive
    from stamina_engine.rules.pricing import FRESH
    from stamina_engine.rules.ruleset import preset

    from web.server.match import format_event_log
    from web.server.protocol import combatant_card, decision_hints

    rules = preset("v0.13.4")
    field = parse_map("........\n........\n........")
    rogue_b = Build(
        "rogue",
        10,
        Attributes(STR=1, AGI=1, FIN=1, CUN=1),
        (("main", Loadout(armor="light", weapon="rapier", grip="one")),),
        cores=("rogue",),
        abilities=("duelist", "quick_hands", "slip_away"),
        budget="ignore",
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    r_prof = derive(rogue_b, rules)
    f_prof = derive(foe_b, rules)
    r_view = CombatantView(
        id="R",
        team="A",
        profile=r_prof,
        gear=r_prof.main,
        hp=r_prof.hp_max,
        max_stamina=r_prof.stamina_max,
        stamina=r_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 1),
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=r_prof.main.movement,
        banked=0,
        prone=False,
    )
    f_view = CombatantView(
        id="F",
        team="B",
        profile=f_prof,
        gear=f_prof.main,
        hp=f_prof.hp_max,
        max_stamina=f_prof.stamina_max,
        stamina=f_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(4, 1),
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=f_prof.main.movement,
        banked=0,
        prone=False,
        off_balance=True,
    )
    obs = Observation(me=r_view, others=(f_view,), round=1, field=field)

    # Combatant cards expose off_balance, duelist_active, and 2 + CUN Opportunist budget.
    r_card = combatant_card(r_view, rules=rules)
    f_card = combatant_card(f_view, rules=rules)
    assert r_card["duelist_active"] is True
    assert r_card["movement"] == 7
    opp_lines = r_card["explanations"]["ability:rogue_core"]["lines"]
    assert any("3 stamina (2 + CUN 1)" in ln for ln in opp_lines)
    assert f_card["off_balance"] is True
    assert "off_balance" in f_card["explanations"]

    # OffTurnMove with Opportunist slip encodes/decodes slip_path & slip_dest and emits hints.
    slip_moves = MoveOptions(
        (1, 1), False, 2, (0, 0, 0), {(2, 1): 1, (3, 1): 2}, frozenset(), frozenset()
    )
    ot_req = OffTurnMove(
        who="R",
        observation=obs,
        context=("off-turn",),
        moves=None,
        draws=(),
        abilities=(),
        targets=(),
        shots=(),
        opportunist_budget=3,
        opportunist_slip=slip_moves,
        opportunist_slip_targets={(3, 1): ("F",)},
    )
    hints = decision_hints(ot_req, rules)
    assert hints["opportunist_slip_by_target"] == {"F": [[3, 1]]}
    assert "3,1" in hints["opportunist_slip_paths"]
    assert "F" in hints["attack_quotes"]

    ans_slip = Attack("F", slip_path=((2, 1), (3, 1)))
    enc = encode_answer("off_turn", ans_slip)
    assert enc == {"action": "attack", "target": "F", "slip_path": [[2, 1], [3, 1]]}
    assert decode_answer(ot_req, enc, rules) == ans_slip
    dest_payload = {"action": "attack", "target": "F", "slip_dest": [3, 1]}
    assert decode_answer(ot_req, dest_payload, rules) == ans_slip

    # Duelist Footwork (ForcedMoveRequest) & Slip Away (DiveRequest) wire roundtrip.
    fw_req = ForcedMoveRequest(
        "R", obs, ("turn R",), "R", (1, 1), ((0, 1), (2, 1)), ability="duelist_footwork"
    )
    fm_enc = encode_answer("force_move", ForceMove((0, 1)))
    assert decode_answer(fw_req, fm_enc, rules) == ForceMove((0, 1))
    dv_req = DiveRequest(
        "R", obs, ("attack F->R",), "F", 7, 0, 0, slip_moves, {}, melee_dive_bonus=1
    )
    assert full_request(dv_req, rules)["fields"]["melee_dive_bonus"] == 1

    # Event log formats OpportunityUnavailable("off_balance") cleanly.
    ev_fmt = format_event_log(
        [OpportunityUnavailable("F", "R", (2, 1), "off_balance")], uses_shock=False
    )
    assert "off-balance" in ev_fmt[0]["summary"]
    _ = replace(r_view, off_balance=False)


def test_v0_13_5_protocol_decisions_hints_and_events() -> None:
    """Roundtrip encoding/decoding, hints, tooltips, and event logs for Packet 0.13.5."""
    from stamina_engine.agents.decisions import (
        CombatantView,
        DiveRequest,
        HoldRequest,
        MoveOptions,
        Observation,
        OffTurnMove,
        SandInTheEyes,
        ShiftHold,
        Shoot,
        TurnCommand,
    )
    from stamina_engine.engine.events import EscalationAdded, HoldShifted, LockedDown
    from stamina_engine.grid.battlefield import parse_map
    from stamina_engine.model.build import Attributes, Build, Loadout
    from stamina_engine.model.derive import derive
    from stamina_engine.rules.pricing import FRESH
    from stamina_engine.rules.ruleset import preset

    from web.server.match import format_event_log
    from web.server.protocol import combatant_card, decision_hints

    rules = preset("v0.13.5")
    field = parse_map("........\n........\n........")
    rogue_b = Build(
        "rogue",
        20,
        Attributes(STR=1, AGI=1, FIN=2, CUN=3),
        (("main", Loadout(armor="light", weapon="shortbow", grip="two")),),
        cores=("rogue",),
        abilities=(
            "quick_hands",
            "duck_and_roll",
            "sand_in_the_eyes",
            "hit_and_run",
            "pinpoint_aim",
        ),
        budget="ignore",
    )
    ally_b = Build(
        "ally",
        10,
        Attributes(STR=3, AGI=0, FIN=1),
        (("main", Loadout(armor="medium", weapon="longsword", grip="one", off_hand="shield")),),
        cores=("fighter",),
        abilities=("interpose", "shield_wall"),
        budget="ignore",
    )
    foe_b = Build(
        "foe",
        10,
        Attributes(STR=2, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    r_prof = derive(rogue_b, rules)
    a_prof = derive(ally_b, rules)
    f_prof = derive(foe_b, rules)
    r_view = CombatantView(
        id="R",
        team="A",
        profile=r_prof,
        gear=r_prof.main,
        hp=r_prof.hp_max,
        max_stamina=r_prof.stamina_max,
        stamina=r_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 1),
        holds={"F": 3},
        reach_hold=0,
        parked=0,
        free_move_left=r_prof.main.movement,
        banked=0,
        prone=False,
    )
    a_view = CombatantView(
        id="A",
        team="A",
        profile=a_prof,
        gear=a_prof.main,
        hp=a_prof.hp_max,
        max_stamina=a_prof.stamina_max,
        stamina=a_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(2, 1),
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=a_prof.main.movement,
        banked=0,
        prone=False,
    )
    f_view = CombatantView(
        id="F",
        team="B",
        profile=f_prof,
        gear=f_prof.main,
        hp=f_prof.hp_max,
        max_stamina=f_prof.stamina_max,
        stamina=f_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(4, 1),
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=f_prof.main.movement,
        banked=0,
        prone=False,
        sand_in_the_eyes_hit=True,
    )
    obs = Observation(me=r_view, others=(a_view, f_view), round=1, field=field)

    # Pinpoint Aim & Sand in the Eyes card details
    r_card = combatant_card(r_view, rules=rules)
    f_card = combatant_card(f_view, rules=rules)
    assert f_card["sand_in_the_eyes_hit"] is True
    assert "sand_in_the_eyes" in f_card["explanations"]
    assert any("Pinpoint Aim" in ln for ln in r_card["explanations"]["weapon"]["lines"])
    sand_ab = next(a for a in r_card["ability_cards"] if a["id"] == "sand_in_the_eyes")
    assert sand_ab["status_note"] == "needs free hand"  # holding 2H shortbow

    # TurnCommand: SandInTheEyes roundtrip
    tc = TurnCommand(
        who="R",
        observation=obs,
        context=("turn R",),
        moves=None,
        targets=(),
        shots=("F",),
        draws=(),
        abilities=(),
        sand_targets=("F",),
        sand_cost=1,
    )
    enc_sand_turn = encode_answer("turn", SandInTheEyes("F"))
    assert enc_sand_turn == {"action": "sand", "target": "F"}
    assert decode_answer(tc, enc_sand_turn, rules) == SandInTheEyes("F")

    # OffTurnMove: Hit and Run shot slip, Sand slip, and Fluid Reserve ShiftHold
    slip_moves = MoveOptions(
        (1, 1), False, 2, (0, 0, 0), {(2, 0): 1, (3, 1): 2}, frozenset(), frozenset()
    )
    ot = OffTurnMove(
        who="R",
        observation=obs,
        context=("off-turn",),
        moves=None,
        draws=(),
        abilities=(),
        targets=(),
        shots=("F",),
        opportunist_budget=5,
        opportunist_slip=slip_moves,
        opportunist_sand_slip_targets={(3, 1): ("F",)},
        opportunist_shot_slip_targets={(2, 0): ("F",)},
        fluid_sources={"F": 3},
        fluid_targets=("F",),
    )
    ot_hints = decision_hints(ot, rules)
    assert ot_hints["opportunist_sand_slip_by_target"] == {"F": [[3, 1]]}
    assert ot_hints["opportunist_shot_slip_by_target"] == {"F": [[2, 0]]}

    shot_slip = Shoot("F", slip_path=((2, 0),))
    enc_shot = encode_answer("off_turn", shot_slip)
    assert enc_shot == {"action": "shoot", "target": "F", "slip_path": [[2, 0]]}
    assert decode_answer(ot, enc_shot, rules) == shot_slip
    assert decode_answer(ot, {"action": "shoot", "target": "F", "slip_dest": [2, 0]}, rules) == (
        shot_slip
    )

    sand_slip = SandInTheEyes("F", slip_path=((2, 0), (3, 1)))
    enc_ss = encode_answer("off_turn", sand_slip)
    assert enc_ss == {"action": "sand", "target": "F", "slip_path": [[2, 0], [3, 1]]}
    assert decode_answer(ot, enc_ss, rules) == sand_slip

    shift = ShiftHold("F", {"A": 2})
    enc_sh = encode_answer("off_turn", shift)
    assert enc_sh == {"action": "shift_hold", "source": "F", "transfers": {"A": 2}}
    assert decode_answer(ot, enc_sh, rules) == shift

    # HoldRequest separates Shield Wall ally targets from enemy targets
    h_req = HoldRequest("R", obs, ("end R",), ("F", "A"), 6)
    h_hints = decision_hints(h_req, rules)
    assert h_hints["ally_targets"] == ["A"]
    assert h_hints["enemy_targets"] == ["F"]

    # DiveRequest surfaces hit_and_run flag
    hr_req = DiveRequest(
        "R", obs, ("hit and run",), "R", 0, 0, 0, slip_moves, {}, hit_and_run=True
    )
    assert full_request(hr_req, rules)["fields"]["hit_and_run"] is True

    # Event formatting for HoldShifted, EscalationAdded, and LockedDown
    evs = format_event_log(
        [
            HoldShifted("R", "F", (("A", 2),)),
            EscalationAdded("F", 1, "sand_in_the_eyes", "R", 1),
            LockedDown("A", "F", (4, 1), "dash"),
        ],
        uses_shock=False,
    )
    assert "Fluid Reserve" in evs[0]["summary"]
    assert "sand in the eyes" in evs[1]["summary"]
    assert "locks down" in evs[2]["summary"]


def test_v0_14_0_magic_protocol_roundtrips_hints_mental_blocks_and_events() -> None:
    """Protocol round-trip, AoE spell hints, Mental Defense block frontier, Tabletop Spell sheet,
    and event log formatting for Packet v0.14.0."""
    from dataclasses import replace

    from stamina_engine.agents.decisions import (
        AttackBarrier,
        BarrierView,
        BlocksRequest,
        CastSpell,
        CombatantView,
        DropSustain,
        Observation,
        SpellOption,
        SustainedView,
        SustainKeep,
        SustainKeepRequest,
        TurnCommand,
        UnshakenKeep,
        UnshakenRequest,
    )
    from stamina_engine.engine.events import (
        BarrierCreated,
        BarrierDamaged,
        BarrierDestroyed,
        MentalResolved,
        MentalRolled,
        SpellDeclared,
        SpellSustained,
        SpellSustainEnded,
        UnshakenPreserved,
    )
    from stamina_engine.grid.battlefield import parse_map
    from stamina_engine.model.build import Attributes, Build, Loadout
    from stamina_engine.model.derive import derive
    from stamina_engine.rules.pricing import FRESH, Quote
    from stamina_engine.rules.ruleset import preset

    from web.server.match import format_event_log
    from web.server.protocol import (
        block_frontier,
        combatant_card,
        decision_hints,
        tabletop_sheet,
    )

    rules_14 = preset("v0.14.0")
    rules = rules_14.with_(resources=replace(rules_14.resources, spell_catalog="all"))
    field = parse_map("..........\n..........\n..........\n..........\n..........")
    wiz_b = Build(
        "wiz",
        30,
        Attributes(STR=0, AGI=1, FIN=1, INT=4, WIL=2, CUN=1),
        (("main", Loadout(armor="none")),),
        cores=("wizard",),
        abilities=(
            "basic_blasts",
            "close_aoe",
            "wizard_tier2_unlock",
            "focused_rays",
            "wizard_tier3_unlock",
            "area_blasts",
            "barriers",
            "evocation_specialist",
            "clear_mind",
        ),
        spells=(
            "fire_bolt",
            "burning_hands",
            "thunderwave",
            "scorching_ray",
            "lightning_line",
            "fireball",
            "force_wall",
        ),
        budget="ignore",
    )
    foe_b = Build(
        "foe",
        10,
        Attributes(STR=2, AGI=1, FIN=1, WIL=2),
        (("main", Loadout(armor="light", weapon="longsword", grip="one")),),
    )
    w_prof = derive(wiz_b, rules)
    f_prof = derive(foe_b, rules)

    sus_mw = SustainedView("sus-1", "mage_ward", "W", 3, ("W",), 4)
    bar_1 = BarrierView("bar-1", "W", ((3, 2), (3, 3), (3, 4)), 24, 24, 3)
    w_view = CombatantView(
        id="W",
        team="A",
        profile=w_prof,
        gear=w_prof.main,
        hp=w_prof.hp_max,
        max_stamina=w_prof.stamina_max,
        stamina=w_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 2),
        sustained=(sus_mw,),
    )
    f_view = CombatantView(
        id="F",
        team="B",
        profile=f_prof,
        gear=f_prof.main,
        hp=f_prof.hp_max,
        max_stamina=f_prof.stamina_max,
        stamina=f_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(5, 2),
    )
    obs = Observation(me=w_view, others=(f_view,), round=1, field=field, barriers=(bar_1,))

    # Card + explanations + tabletop sheet
    w_card = combatant_card(w_view, rules=rules)
    assert w_card["mental_defense"] == 4  # 3 + even WIL(2)
    assert w_card["mental_armor"] == 1  # Clear Mind
    assert w_card["sustain_total"] == 3
    assert "mental_defense" in w_card["explanations"]
    assert "spell:fire_bolt" in w_card["explanations"]
    assert "sustain:sus-1" in w_card["explanations"]
    sheet = tabletop_sheet(w_prof, rules)
    assert sheet["mental_defense"] == 4
    assert len(sheet["spells"]) == 7
    assert sheet["loadouts"]["main"]["blocks"]["perfect"][0]["mental_blocked"] == 4

    # TurnCommand spell & barrier hints + CastSpell / DropSustain / AttackBarrier round-trips
    q2 = Quote(2, (2,))
    q12 = Quote(12, (3, 4, 5))
    tc = TurnCommand(
        who="W",
        observation=obs,
        context=("turn W",),
        targets=(),
        spells=(
            SpellOption(
                "fire_bolt",
                "Fire Bolt",
                "evocation",
                Quote(3, (1, 2)),
                max_aims=2,
                targets=("F",),
            ),
            SpellOption("acid_bolt", "Acid Bolt", "evocation", q2, max_steps=3, targets=("F",)),
            SpellOption(
                "fireball", "Fireball", "evocation", q12, centers=((5, 2),)
            ),
            SpellOption(
                "burning_hands", "Burning Hands", "evocation", Quote(5, (2, 3)),
                directions=((1, 0),),
            ),
            SpellOption("thunderwave", "Thunderwave", "evocation", Quote(5, (2, 3))),
            SpellOption(
                "lightning_line", "Lightning Line", "evocation", Quote(7, (3, 4)),
                line_targets=((5, 2),),
            ),
            SpellOption(
                "force_wall", "Force Wall", "abjuration", Quote(3, (1, 2)),
                sustain=4, wall_valid=True,
            ),
        ),
        sustained_ids=("sus-1",),
        barrier_targets=("bar-1",),
        ranged_barrier_targets=(),
    )
    th = decision_hints(tc, rules)
    sp_prev = th["spell_previews"]
    assert len(sp_prev["acid_bolt"]["step_quotes"]) == 3
    assert sp_prev["fire_bolt"]["uses_aim"] is True
    assert len(sp_prev["fire_bolt"]["aim_quotes"]) == 3
    assert sp_prev["fire_bolt"]["aim_quotes"][0]["total"] == 3
    assert sp_prev["fire_bolt"]["aim_quotes"][1]["total"] == 6
    assert sp_prev["fire_bolt"]["aim_quotes"][2]["total"] == 10
    cast_fbolt = CastSpell("fire_bolt", targets=("F",), aims=2)
    assert decode_answer(tc, encode_answer("turn", cast_fbolt), rules) == cast_fbolt
    assert "5,2" in sp_prev["fireball"]["center_cells"]
    assert "1,0" in sp_prev["burning_hands"]["cone_cells"]
    assert sp_prev["thunderwave"]["burst_cells"]
    assert "5,2" in sp_prev["lightning_line"]["line_cells"]
    assert sp_prev["force_wall"]["wall_eligible_cells"]
    assert sp_prev["fireball"]["evoker_specialist"] is True
    assert "sus-1" in th["sustained_info"]
    assert "bar-1" in th["barrier_quotes"]

    cast_fb = CastSpell("fireball", center=(5, 2), evoker_protect=("W",))
    assert decode_answer(tc, encode_answer("turn", cast_fb), rules) == cast_fb
    cast_fw = CastSpell("force_wall", wall_cells=((2, 1), (2, 2), (2, 3)))
    assert decode_answer(tc, encode_answer("turn", cast_fw), rules) == cast_fw
    cast_sr = CastSpell("scorching_ray", split_targets=("F", "F", "F"), stat_ray=1)
    assert decode_answer(tc, encode_answer("turn", cast_sr), rules) == cast_sr
    cast_echo = CastSpell("bind_person", targets=("F",), echo_target="W")
    assert decode_answer(tc, encode_answer("turn", cast_echo), rules) == cast_echo
    drop_s = DropSustain("sus-1")
    assert decode_answer(tc, encode_answer("turn", drop_s), rules) == drop_s
    atk_b = AttackBarrier("bar-1", steps=2, ranged=False)
    assert decode_answer(tc, encode_answer("turn", atk_b), rules) == atk_b

    # New v0.14.0 Wizard T1-T2 hints: pillar/teleport cells, echo flags, bind badge, OffTurn spell
    from stamina_engine.agents.decisions import OffTurnMove

    tc_new = TurnCommand(
        who="W",
        observation=obs,
        context=("turn W",),
        targets=(),
        spells=(
            SpellOption("stone_pillar", "Stone Pillar", "conjuration", Quote((3,)),
                        sustain=3, centers=((3, 2),)),
            SpellOption("flicker", "Flicker", "conjuration", Quote((2,)), centers=((2, 2),)),
            SpellOption("bind_person", "Bind Person", "enchantment", Quote((3, 3)),
                        sustain=3, targets=("F",), can_echo=True, echo_range=4,
                        echo_sustain_extra=3),
        ),
    )
    new_sp = decision_hints(tc_new, rules_14)["spell_previews"]
    assert new_sp["stone_pillar"]["pillar_cells"] == [[3, 2]]
    assert new_sp["flicker"]["teleport_cells"] == [[2, 2]]
    assert new_sp["bind_person"]["can_echo"] is True
    assert new_sp["bind_person"]["echo_cost"] == 2
    ot_req = OffTurnMove(
        "W", obs, ("dash",), None,
        spells=(SpellOption("flicker", "Flicker", "conjuration", Quote((2,)),
                            centers=((2, 2),)),),
    )
    assert "flicker" in decision_hints(ot_req, rules_14)["spell_previews"]
    assert decode_answer(
        ot_req, {"action": "cast_spell", "spell": "flicker", "center": [2, 2]}, rules_14
    ) == CastSpell("flicker", center=(2, 2))
    abj_b = Build(
        "abj",
        20,
        Attributes(INT=4, WIL=1),
        (("main", Loadout(armor="none", weapon="dagger", grip="one")),),
        cores=("wizard",),
        abilities=(
            "abjuration_specialist",
            "reactive_wards",
            "sustained_wards",
            "wizard_tier2_unlock",
            "aegis",
        ),
        spells=("arcane_shield", "mage_ward", "projected_shield"),
    )
    abj_prof = derive(abj_b, rules_14)
    abj_view = CombatantView(
        id="A",
        team="A",
        profile=abj_prof,
        gear=abj_prof.main,
        hp=abj_prof.hp_max,
        max_stamina=abj_prof.stamina_max,
        stamina=abj_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 2),
    )
    abj_c0 = combatant_card(abj_view, rules=rules_14, abj_free_esc_used=0)
    abj_entry0 = next(a for a in abj_c0["ability_cards"] if a["id"] == "abjuration_specialist")
    assert abj_entry0["status_note"] == "2/2 free esc" and abj_entry0["spent"] is False
    proj_lines = abj_c0["explanations"]["spell:projected_shield"]["lines"]
    assert any("Range: 2 + WIL (1) = 3 sq." in ln for ln in proj_lines)
    from stamina_engine.agents.decisions import AbilityOption, AbilityRequest

    ps_req = AbilityRequest(
        "A",
        obs,
        ("rx",),
        "arcane_shield",
        (AbilityOption("projected_shield:F", Quote((2, 2)), 0),),
        {"spell": "projected_shield", "target": "F", "attacker": "E", "damage": 15},
    )
    assert decision_hints(ps_req, rules_14)["spell_name"] == "Projected Shield"
    rest_view = CombatantView(
        id="A",
        team="A",
        profile=abj_prof,
        gear=abj_prof.main,
        hp=abj_prof.hp_max,
        max_stamina=abj_prof.stamina_max,
        stamina=abj_prof.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=(1, 2),
        bind_score=6,
        bind_caster="F",
    )
    rest_card = combatant_card(rest_view, rules=rules_14)
    bind_lines = rest_card["explanations"]["bind"]["lines"]
    assert any("halve Free Movement" in ln for ln in bind_lines)
    assert any("Mental blocks unaffected" in ln for ln in bind_lines)
    abj_c1 = combatant_card(abj_view, rules=rules_14, abj_free_esc_used=1)
    abj_entry1 = next(a for a in abj_c1["ability_cards"] if a["id"] == "abjuration_specialist")
    assert abj_entry1["status_note"] == "1/2 free esc" and abj_entry1["spent"] is False
    abj_c2 = combatant_card(abj_view, rules=rules_14, abj_free_esc_used=2)
    abj_entry2 = next(a for a in abj_c2["ability_cards"] if a["id"] == "abjuration_specialist")
    assert abj_entry2["status_note"] == "used" and abj_entry2["spent"] is True

    # SustainKeep & Unshaken round-trips
    sk_req = SustainKeepRequest("W", obs, ("end W",), (sus_mw,))
    sk_ans = SustainKeep(("sus-1",))
    assert decode_answer(sk_req, encode_answer("sustain_keep", sk_ans), rules) == sk_ans
    assert decision_hints(sk_req, rules)["sustained_info"][0]["name"] == "Mage Ward"

    un_req = UnshakenRequest("W", obs, ("unshaken",), 3, {"F": 2}, 0, (sus_mw,))
    un_ans = UnshakenKeep({"F": 1}, 0, ("sus-1",))
    assert decode_answer(un_req, encode_answer("unshaken", un_ans), rules) == un_ans

    # Mental Defense block frontier (no HP loss, threshold outcome labels)
    m_req = BlocksRequest(
        who="W",
        observation=obs,
        context=("spell compel_step",),
        attacker="F",
        damage=9,
        crit_dice=0,
        defense=4,
        armor=1,
        stamina=10,
        prior_perfect=0,
        affordable=6,
        nondominated=3,
        defense_kind="mental",
        mental_thresholds=(
            (1, "Step 1 sq (no OA)"),
            (3, "Step 1 sq + 1 stam"),
            (5, "Step 1 sq (provokes OAs)"),
        ),
        spell="compel_step",
    )
    mf = block_frontier(m_req, rules)
    assert all(row["mental"] is True and row["down"] is False for row in mf)
    assert any(row["threshold"] == 0 and row["effect"] == "Resisted" for row in mf)
    assert any(row["threshold"] == 5 for row in mf)

    # Event formatting for v0.14.0 events
    evs = format_event_log(
        [
            SpellDeclared("W", "fireball", ("F",), 3, 12, 0, (5, 2)),
            SpellSustained("W", "sus-1", "mage_ward", 3, ("W",), 11),
            SpellSustainEnded("W", "sus-1", "mage_ward", "dropped", True, 14),
            MentalRolled("F", "compel_step", "W", (8,), 12, 1),
            MentalResolved("F", "compel_step", "W", 4, 3, "Step 1 sq"),
            BarrierCreated("W", "bar-1", "sus-2", ((3, 2), (3, 3), (3, 4)), 24),
            BarrierDamaged("F", "bar-1", 6, 18),
            BarrierDestroyed("bar-1", "W"),
            UnshakenPreserved("W", 2, 1),
        ],
        uses_shock=False,
    )
    assert "Fireball" in evs[0]["summary"]
    assert "sustains Mage Ward" in evs[1]["summary"]
    assert "returned to ready" in evs[2]["summary"]
    assert "Compel Step" in evs[3]["summary"]
    assert "1 crit!" in evs[3]["summary"]
    assert "3+:" in evs[4]["summary"]
    assert "barrier" in evs[5]["summary"]
    assert "18 HP left" in evs[6]["summary"]
    assert "shatters" in evs[7]["summary"]
    assert "Unshaken" in evs[8]["summary"]
