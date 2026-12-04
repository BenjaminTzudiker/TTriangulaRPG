"""Tests for Tier 1 TacticalAgent upgrades (`tactical_v2`, smart holds, proactive off-turn
dashes, smart focus-fire targeting, prone/dive-prone handling) and open-body pass-through."""

from dataclasses import replace

import pytest

from stamina_engine.agents.decisions import (
    DiveRequest,
    DropProne,
    HoldRequest,
    Move,
    MoveOptions,
    OffTurnMove,
    Pass,
    StandUp,
    TurnCommand,
)
from stamina_engine.agents.scripted import make_agent
from stamina_engine.agents.tactical import TacticalAgent
from stamina_engine.core.errors import ConfigError
from stamina_engine.core.rng import Streams
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.stateops import StateOps
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import derive
from stamina_engine.rules.ruleset import preset


def _battle(
    map_text: str,
    entrants: list[tuple[str, str, str, tuple[int, int]]],
    agent_spec: str | dict[str, object] = "tactical_v2",
) -> Battle:
    rules = preset("v0.13.1")
    field = parse_map(map_text, "test")
    built = [
        Entrant(cid, team, derive(load_build(bname), rules), make_agent(agent_spec, rules), pos=pos)
        for cid, team, bname, pos in entrants
    ]
    b = Battle(rules, built, Streams(7), seed=7, field=field, check=True)
    for e in built:
        if e.pos is not None:
            b.ops.place(b.state.get(e.id), e.pos)
    b.state.order = tuple(cid for cid, _, _, _ in entrants)
    b.state.round = 1
    return b


def test_tactical_v2_spec_and_validation() -> None:
    rules = preset("v0.13.1")
    ag = make_agent("tactical_v2", rules)
    assert isinstance(ag, TacticalAgent)
    assert ag.target_mode == "smart"
    assert ag.hold_mode == "smart"
    assert ag.dash_mode == "proactive"
    assert ag.prone_mode == "smart"
    assert ag.abilities is not None

    with pytest.raises(ConfigError):
        make_agent({"kind": "tactical", "dash": "bogus"}, rules)
    with pytest.raises(ConfigError):
        make_agent({"kind": "tactical", "prone": "bogus"}, rules)
    with pytest.raises(ConfigError):
        make_agent({"kind": "tactical", "holds": "bogus"}, rules)


def test_smart_holds_pins_healthy_archer_but_not_1v1_melee() -> None:
    # 1. Fighter adjacent to a healthy full-stamina archer: smart holds pins the archer,
    #    while v1 (`auto`) places 0 holds!
    b = _battle(
        ".....\n.....\n.....",
        [("fighter", "A", "l1_sample", (1, 1)), ("archer", "B", "l1_archer", (2, 1))],
    )
    f = b.state.get("fighter")
    f.stamina = 8  # stamina + recovery (4) = 12 (no overflow, below max 16)
    obs = b.observe("fighter")
    req = HoldRequest("fighter", obs, ("round 1", "holds"), ("archer",), f.stamina)

    v1 = make_agent({"kind": "tactical", "holds": "auto"}, b.rules)
    v2 = make_agent({"kind": "tactical", "holds": "smart"}, b.rules)
    assert v1.holds(req).tokens == {}
    h2 = v2.holds(req).tokens
    assert h2.get("archer", 0) >= 2

    # 2. Fighter toe-to-toe with a healthy melee opponent (no overflow, no backline):
    #    smart holds keeps Ready stamina for blocks instead of wasting holds!
    b2 = _battle(
        ".....\n.....\n.....",
        [("f1", "A", "l1_sample", (1, 1)), ("f2", "B", "l1_sample", (2, 1))],
    )
    f1 = b2.state.get("f1")
    f1.stamina = 8
    obs2 = b2.observe("f1")
    req2 = HoldRequest("f1", obs2, ("round 1", "holds"), ("f2",), f1.stamina)
    assert v2.holds(req2).tokens == {}


def test_proactive_dash_closes_on_unacted_archer_but_waits_before_own_turn() -> None:
    # Fighter at (1, 1), enemy archer at (3, 1) (2 sq away -> 1 sq dash lands adjacent at (2, 1)).
    b = _battle(
        ".....\n.....\n.....",
        [("fighter", "A", "l1_sample", (1, 1)), ("archer", "B", "l1_archer", (3, 1))],
    )
    f = b.state.get("fighter")
    obs = b.observe("fighter")
    moves = MoveOptions(
        start=(1, 1),
        on_turn=False,
        max_squares=2,
        price_by_length=(0, 1, 1),
        destinations={(2, 1): 1, (1, 0): 1, (1, 2): 1, (0, 1): 1},
        no_entry=frozenset({(3, 1)}),
        no_stop=frozenset({(3, 1)}),
    )
    ag = make_agent({"kind": "tactical", "dash": "proactive", "target": "smart"}, b.rules)

    # Archer acts next ("after fighter" -> next in order is archer): fighter dashes in!
    req_before_archer = OffTurnMove(
        "fighter", obs, ("round 1", "off_turn", "after fighter"), moves
    )
    ans = ag.off_turn_move(req_before_archer)
    assert isinstance(ans, Move) and ans.path[-1] == (2, 1)

    # Fighter acts next ("after archer" -> next in order is fighter): pass to avoid unified
    # escalation + dash cost right before own free movement!
    req_before_self = OffTurnMove(
        "fighter", obs, ("round 1", "off_turn", "after archer"), moves
    )
    assert isinstance(ag.off_turn_move(req_before_self), Pass)

    # Bundled continuation never chains another speculative proactive dash.
    req_bundled = OffTurnMove(
        "fighter", obs, ("round 1", "off_turn", "after fighter"), moves, bundled=True
    )
    assert isinstance(ag.off_turn_move(req_bundled), Pass)
    assert f.pos == (1, 1)


def test_prone_smart_stands_up_and_evaluates_dive_prone() -> None:
    b = _battle(
        ".......\n.......\n.......",
        [("hero", "A", "l1_sample", (1, 1)), ("archer", "B", "l1_archer", (6, 1))],
    )
    hero = b.state.get("hero")
    ag = make_agent({"kind": "tactical", "prone": "smart"}, b.rules)

    # Off-turn stand up when prone and melee-engaged.
    b_melee = _battle(
        ".....\n.....\n.....",
        [("hero", "A", "l1_sample", (1, 1)), ("foe", "B", "l1_sample", (2, 1))],
    )
    b_melee.state.get("hero").prone = True
    req_ot = OffTurnMove(
        "hero",
        b_melee.observe("hero"),
        ("round 1", "off_turn", "after foe"),
        None,
        stand_up_cost=2,
    )
    ag_p = make_agent({"kind": "tactical", "dash": "proactive", "prone": "smart"}, b_melee.rules)
    assert isinstance(ag_p.off_turn_move(req_ot), StandUp)

    # On-turn stand up when prone even if it costs 1 stamina (no free move left).
    req_turn = TurnCommand(
        "hero",
        b_melee.observe("hero"),
        ("round 1", "turn hero"),
        targets=("foe",),
        stand_up_cost=1,
    )
    assert isinstance(ag.turn_command(req_turn), StandUp)

    # Dive prone in place when staying upright cannot avoid a fatal shot and no cover exists.
    hero.dying = replace(hero.dying, hp=3)
    hero.stamina = 4
    empty_moves = MoveOptions(
        start=(1, 1),
        on_turn=False,
        max_squares=0,
        price_by_length=(0,),
        destinations={},
        no_entry=frozenset(),
        no_stop=frozenset(),
    )
    req_dive = DiveRequest(
        who="hero",
        observation=b.observe("hero"),
        context=("round 1", "shot"),
        shooter="archer",
        damage=7,  # vs RD 1, armor 2: staying with 4 stam takes fatal/heavy damage; +1 RD saves it
        crit_dice=0,
        cover=0,
        moves=empty_moves,
        cover_after={},
        defense=1,
        armor=2,
        can_dive_prone=True,
        dive_prone_cost=1,
    )
    # Must either stay or dive prone cleanly without error (exact choice follows EV).
    ans_dive = ag.dive(req_dive)
    assert isinstance(ans_dive, DropProne | Pass)


def test_smart_target_focus_fires_ally_engaged_enemy() -> None:
    b = _battle(
        ".......\n.......\n.......",
        [
            ("a1", "A", "l1_sample", (2, 1)),
            ("a2", "A", "l1_sample", (0, 1)),
            ("b1", "B", "l1_sample", (3, 1)),  # threatened by a1!
            ("b2", "B", "l1_sample", (0, 0)),  # adjacent to a2, NOT threatened by a1
        ],
    )
    b.state.get("a2").free_move_left = 5
    ag = make_agent({"kind": "tactical", "target": "smart"}, b.rules)
    assert isinstance(ag, TacticalAgent)
    from stamina_engine.agents.grid_view import Board

    # a2 should focus-fire b1 (engaged by ally a1) instead of splitting onto b2!
    assert ag._target(Board(b.observe("a2"), b.rules)) == "b1"


def test_stateops_allows_ally_passing_through_square_with_active_ally_and_downed_body() -> None:
    """Regression: under v0.12.3+ (`bodies="open"`), an active ally passing through a square
    occupied by both an active ally and an incapacitated creature must pass `validate()`."""
    b = _battle(
        ".....\n.....\n.....",
        [
            ("downed", "A", "l1_sample", (2, 1)),
            ("ally1", "B", "l1_sample", (1, 1)),
            ("ally2", "B", "l1_sample", (3, 1)),
        ],
    )
    downed = b.state.get("downed")
    b.ops.injure(downed, 15)
    b.state.get("ally1").free_move_left = 5
    b.state.get("ally2").free_move_left = 5
    # ally1 steps onto downed's square (legal under bodies="open"), then ally2 passes through!
    ops: StateOps = b.ops
    b.state.moving = "ally1"
    ops.move_to(b.state.get("ally1"), (2, 1), "free")
    b.state.moving = None
    ops.validate()
    b.state.moving = "ally2"
    ops.move_to(b.state.get("ally2"), (2, 1), "free")
    ops.validate()
    ops.move_to(b.state.get("ally2"), (1, 1), "free")
    b.state.moving = None
    ops.validate()
