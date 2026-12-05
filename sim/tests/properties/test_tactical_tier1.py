"""Tests for Tier 1 TacticalAgent upgrades (`tactical_v2`, smart holds, proactive off-turn
dashes, smart focus-fire targeting, prone/dive-prone handling) and open-body pass-through."""

from dataclasses import replace

import pytest

from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    DiveRequest,
    DropProne,
    EndTurn,
    HoldRequest,
    Move,
    MoveOptions,
    OffTurnMove,
    Pass,
    StandUp,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.scripted import make_agent
from stamina_engine.agents.tactical import TacticalAgent
from stamina_engine.core.errors import ConfigError
from stamina_engine.core.rng import Streams
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.procedures.movement import move_options
from stamina_engine.engine.stateops import StateOps
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.grid.geometry import distance
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import derive
from stamina_engine.rules.pricing import Quote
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

    # Off-turn stand up when prone and an imminent melee foe acts before us, but NOT right
    # before our own turn (when standing up costs 0 stamina via free movement).
    b_melee = _battle(
        ".....\n.....\n.....",
        [("hero", "A", "l1_sample", (1, 1)), ("foe", "B", "l1_sample", (2, 1))],
    )
    b_melee.state.get("hero").prone = True
    ag_p = make_agent({"kind": "tactical", "dash": "proactive", "prone": "smart"}, b_melee.rules)
    req_foe_next = OffTurnMove(
        "hero",
        b_melee.observe("hero"),
        ("round 1", "off_turn", "after hero"),
        None,
        stand_up_cost=2,
    )
    assert isinstance(ag_p.off_turn_move(req_foe_next), StandUp)
    req_self_next = OffTurnMove(
        "hero",
        b_melee.observe("hero"),
        ("round 1", "off_turn", "after foe"),
        None,
        stand_up_cost=2,
    )
    assert isinstance(ag_p.off_turn_move(req_self_next), Pass)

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


def test_proactive_retreat_respects_initiative_order() -> None:
    """Fix 1: proactive off-turn retreat only counts enemies acting BEFORE our next turn,
    and never retreats right before our own turn."""
    # Order: npc1, npc0, fighter, duelist. Both enemies are 5 squares away (able to engage
    # npc1 at (5, 2) with free movement), so a 1-dash step left to (3, 2) escapes both!
    b = _battle(
        "............\n............\n............\n............\n............",
        [
            ("npc1", "B", "l1_sample", (5, 2)),
            ("npc0", "B", "l1_sample", (5, 0)),
            ("fighter", "A", "l1_sample", (10, 2)),
            ("duelist", "A", "l1_duelist", (10, 3)),
        ],
    )
    npc1 = b.state.get("npc1")
    npc1.stamina = 10
    moves = move_options(b, npc1, on_turn=False)
    assert moves is not None
    ag = make_agent("tactical_v2", b.rules)

    # After duelist -> npc1 acts NEXT: must Pass (use own free movement instead of dashing!).
    req_own_next = OffTurnMove(
        "npc1", b.observe("npc1"), ("round 1", "off_turn", "after duelist"), moves
    )
    assert isinstance(ag.off_turn_move(req_own_next), Pass)

    # After npc1 -> npc0 acts next, then fighter & duelist BEFORE npc1's next turn:
    # both fighter and duelist are imminent engagers -> npc1 retreats!
    req_foes_before = OffTurnMove(
        "npc1", b.observe("npc1"), ("round 1", "off_turn", "after npc1"), moves
    )
    assert isinstance(ag.off_turn_move(req_foes_before), Move)

    # Now check npc0 when npc0 is engaged by fighter & duelist, after duelist -> npc1 acts next,
    # then npc0 acts BEFORE fighter & duelist -> 0 imminent engagers -> npc0 must Pass!
    b2 = _battle(
        "............\n............\n............\n............\n............",
        [
            ("npc1", "B", "l1_sample", (1, 0)),
            ("npc0", "B", "l1_sample", (5, 2)),
            ("fighter", "A", "l1_sample", (10, 2)),
            ("duelist", "A", "l1_duelist", (10, 3)),
        ],
    )
    npc0 = b2.state.get("npc0")
    npc0.stamina = 4  # low stamina, engaged by 2 enemies, yet acts before BOTH of them!
    moves0 = move_options(b2, npc0, on_turn=False)
    assert moves0 is not None
    req_npc0 = OffTurnMove(
        "npc0", b2.observe("npc0"), ("round 1", "off_turn", "after duelist"), moves0
    )
    assert isinstance(ag.off_turn_move(req_npc0), Pass)


def test_hold_aware_routing_prevents_suicidal_escape_through_3_hold() -> None:
    """Fix 2: route avoidance includes enemy held tokens on us so we never blow our budget
    leaving a heavily held square."""
    # Order: npc1, fighter, flanker. npc1 at (4, 2) is adjacent to fighter (at (5, 2)) and
    # just within flanker's reach (at (10, 2)). A 1-dash retreat to (2, 2) drops flanker
    # (imminent 2 -> 1). With 0 holds: dash (1) + base avoid (1) = 2 <= budget (5).
    # With 3 held tokens on npc1: dash (1) + base avoid (1) + hold (3) = 5; at stamina 8
    # (budget = 4), 0 holds (2 <= 4) retreats, while 3 holds (5 > 4) refuses!
    b = _battle(
        "............\n............\n............\n............\n............",
        [
            ("npc1", "B", "l1_duelist", (4, 2)),  # light armor: dash base = 1
            ("fighter", "A", "l1_sample", (5, 2)),
            ("flanker", "A", "l1_sample", (10, 2)),
        ],
    )
    npc1 = b.state.get("npc1")
    fighter = b.state.get("fighter")
    npc1.stamina = 8  # budget = 8 / 2 = 4
    moves = move_options(b, npc1, on_turn=False)
    assert moves is not None
    ag = make_agent("tactical_v2", b.rules)

    # With 0 holds: dash (1) + avoid (1) = 2 <= 4 -> retreats!
    req_no_hold = OffTurnMove(
        "npc1", b.observe("npc1"), ("round 1", "off_turn", "after npc1"), moves
    )
    assert isinstance(ag.off_turn_move(req_no_hold), Move)

    # With 3 held tokens on npc1: dash (1) + avoid (1) + hold (3) = 5 > 4 -> refuses!
    fighter.holds["npc1"] = 3
    req_held = OffTurnMove(
        "npc1", b.observe("npc1"), ("round 1", "off_turn", "after npc1"), moves
    )
    assert isinstance(ag.off_turn_move(req_held), Pass)


def test_recovery_turn_does_not_march_into_melee() -> None:
    """Fix 3: at 0 stamina (unable to attack), smart targeting backs away / holds space
    with free movement instead of marching straight into enemy melee reach."""
    b = _battle(
        "..........\n..........\n..........\n..........\n..........",
        [
            ("npc1", "B", "l1_sample", (4, 2)),
            ("fighter", "A", "l1_sample", (6, 2)),
        ],
    )
    npc1 = b.state.get("npc1")
    npc1.stamina = 0
    npc1.free_move_left = 5
    moves = move_options(b, npc1, on_turn=True)
    assert moves is not None
    ag = make_agent("tactical_v2", b.rules)

    req = TurnCommand(
        "npc1",
        b.observe("npc1"),
        ("round 3", "turn npc1"),
        targets=(),
        moves=moves,
    )
    ans = ag.turn_command(req)
    # Must NOT step closer to fighter at (6, 2); should either step away (dist > 2) or EndTurn!
    if isinstance(ans, Move):
        end_pos = ans.path[-1]
        assert distance(end_pos, (6, 2), b.rules.grid) > distance((4, 2), (6, 2), b.rules.grid)
    else:
        assert isinstance(ans, EndTurn)

    # Same for an archer at 0 stamina (shots == ()): never march toward melee enemies!
    b_arch = _battle(
        "..........\n..........\n..........\n..........\n..........",
        [
            ("arch", "B", "l1_archer", (2, 2)),
            ("fighter", "A", "l1_sample", (8, 2)),
        ],
    )
    arch = b_arch.state.get("arch")
    arch.stamina = 0
    arch.free_move_left = 6
    moves_a = move_options(b_arch, arch, on_turn=True)
    assert moves_a is not None
    req_a = TurnCommand(
        "arch",
        b_arch.observe("arch"),
        ("round 3", "turn arch"),
        targets=(),
        moves=moves_a,
        shots=(),
    )
    ans_a = ag.turn_command(req_a)
    if isinstance(ans_a, Move):
        assert distance(ans_a.path[-1], (8, 2), b_arch.rules.grid) >= distance(
            (2, 2), (8, 2), b_arch.rules.grid
        )
    else:
        assert isinstance(ans_a, EndTurn)


def test_smart_kite_maximizes_distance_and_dive_avoids_melee_reach() -> None:
    """Fix 4: (a) smart `_kite` uses full free movement to maximize distance from melee foes
    instead of a 1-square corner hop; (b) smart `dive()` refuses to dive into a melee enemy's
    threatened squares just for +1 cover."""
    # (a) Archer at (8, 4) adjacent to duelist at (7, 4), plenty of open space to the left/up.
    b = _battle(
        "..........\n..........\n..........\n..........\n..........\n..........",
        [
            ("archer", "B", "l1_archer", (8, 4)),
            ("duelist", "A", "l1_duelist", (7, 4)),
        ],
    )
    archer = b.state.get("archer")
    archer.free_move_left = 6
    moves = move_options(b, archer, on_turn=True)
    assert moves is not None
    ag = make_agent("tactical_v2", b.rules)
    req = TurnCommand(
        "archer",
        b.observe("archer"),
        ("round 2", "turn archer"),
        targets=(),
        moves=moves,
        shots=("duelist",),
    )
    ans = ag.turn_command(req)
    assert isinstance(ans, Move)
    # Must put real distance (>= 4 squares) between itself and duelist, not a 1-sq hop!
    assert distance(ans.path[-1], (7, 4), b.rules.grid) >= 4

    # (b) Archer at (8, 4) is NOT threatened by duelist at (6, 4); enemy shooter fires at it.
    # Square (7, 4) has half cover (level 1) from shooter at (0, 4), but is adjacent to duelist!
    b2 = _battle(
        "..........\n..........\n..........\n..........\n..........\n..........",
        [
            ("npc_archer", "B", "l1_archer", (8, 4)),
            ("duelist", "A", "l1_duelist", (6, 4)),
            ("enemy_archer", "A", "l1_archer", (0, 4)),
        ],
    )
    na = b2.state.get("npc_archer")
    na.stamina = 6
    dive_moves = MoveOptions(
        start=(8, 4),
        on_turn=False,
        max_squares=1,
        price_by_length=(0, 1),
        destinations={(7, 4): 1},  # only dive option lands adjacent to duelist!
        no_entry=frozenset({(6, 4), (0, 4)}),
        no_stop=frozenset({(6, 4), (0, 4)}),
    )
    req_dive = DiveRequest(
        who="npc_archer",
        observation=b2.observe("npc_archer"),
        context=("round 2", "shot"),
        shooter="enemy_archer",
        damage=6,
        crit_dice=0,
        cover=0,
        moves=dive_moves,
        cover_after={(7, 4): 1},  # half cover, +2 defense, but right in duelist's sword!
        defense=1,
        defense_after={(7, 4): 4},
        armor=1,
        limit=4,
    )
    # Staying upright isn't fatal (hp=10 vs limit=4), so archer must NOT dive into duelist's reach!
    ans_dive = ag.dive(req_dive)
    assert isinstance(ans_dive, Pass)


def test_second_wind_respects_aim_limit_and_piercing() -> None:
    """Fix 5: `before_blocks` passes `limit` and `armor`, and `AbilityPolicy` uses them so
    Second Wind doesn't fire on an aim-capped shot that blocks cleanly without extra stamina."""
    b = _battle(
        ".....\n.....\n.....",
        [("fighter", "B", "l1_sample", (1, 1)), ("archer", "A", "l1_archer", (4, 1))],
    )
    fighter = b.state.get("fighter")
    fighter.stamina = 4
    ag = make_agent("tactical_v2", b.rules)
    sw_opt = AbilityOption("second_wind", "Second Wind", Quote((0,)))

    # Aim-capped shot: damage=10, defense=2, armor=2, limit=2!
    # With `limit=2`, 0p0g already caps injury at 2 HP both before and after Second Wind.
    # Without `limit` in facts, AbilityPolicy thought 0p0g took 8 HP and popped Second Wind!
    req_capped = AbilityRequest(
        who="fighter",
        observation=b.observe("fighter"),
        context=("round 2", "shot"),
        window="before_blocks",
        options=(sw_opt,),
        facts={
            "attacker": "archer",
            "damage": 10,
            "crit_dice": 0,
            "defense": 2,
            "armor": 2,
            "ranged": 1,
            "limit": 2,
        },
    )
    assert isinstance(ag.ability(req_capped), Pass)

    # Without the cap (high-damage melee hit damage=12, no limit, armor=2, stamina=2):
    # Second Wind recovers +4 stamina -> saves multiple HP (>= w) -> DOES fire!
    fighter.stamina = 2
    req_uncapped = AbilityRequest(
        who="fighter",
        observation=b.observe("fighter"),
        context=("round 2", "attack"),
        window="before_blocks",
        options=(sw_opt,),
        facts={
            "attacker": "archer",
            "damage": 12,
            "crit_dice": 0,
            "defense": 2,
            "armor": 2,
            "ranged": 0,
        },
    )
    assert isinstance(ag.ability(req_uncapped), UseAbility)

    # Also verify `declare_blocks` populates `limit` and pierced `armor` in `before_blocks` facts.
    from stamina_engine.engine.procedures.melee import declare_blocks
    from stamina_engine.rules.exchange import AttackRoll, StepRoll

    seen: list[AbilityRequest] = []
    orig_ability = b.broker.agents["fighter"].ability

    def spy_ability(r: AbilityRequest) -> UseAbility | Pass:
        seen.append(r)
        return orig_ability(r)

    b.broker.agents["fighter"].ability = spy_ability  # type: ignore[method-assign]
    b.state.turn_of = "archer"
    fighter.stamina = 4
    declare_blocks(
        b,
        b.state.get("archer"),
        fighter,
        AttackRoll((StepRoll((6, 4), 10, 0),)),
        defense=2,
        ranged=True,
        armor=1,
        limit=2,
    )
    assert len(seen) == 1
    assert seen[0].facts["limit"] == 2
    assert seen[0].facts["armor"] == 1


def test_tactical_v2_does_not_run_through_reach_hold_screen_to_reach_backliner() -> None:
    """Regression (session_991b40): when a reach-2 frontliner with Hold the Line screens a
    backliner, tactical_v2 must engage the frontliner (or approach at 0 exposure) instead of
    burning 8+ OA avoidance stamina walking through the screen twice."""
    from stamina_engine.agents.grid_view import Board
    from stamina_engine.model.build import Attributes, Build, Loadout

    arena = (
        "############\n"
        "#..........#\n"
        "#..........#\n"
        "#....==....#\n"
        "#....==....#\n"
        "#..........#\n"
        "#..........#\n"
        "############"
    )
    rules = preset("v0.13.3")
    field = parse_map(arena, "test")
    reach_guard_build = Build(
        name="reach_guard",
        level=15,
        attributes=Attributes(STR=3, AGI=1, FIN=2),
        loadouts=(("main", Loadout(armor="heavy", weapon="spear", grip="two")),),
        cores=("fighter",),
    )
    entrants = [
        Entrant(
            "guard",
            "A",
            derive(reach_guard_build, rules),
            make_agent("tactical_v2", rules),
            pos=(3, 3),
        ),
        Entrant(
            "backliner",
            "A",
            derive(load_build("l1_archer"), rules),
            make_agent("tactical_v2", rules),
            pos=(1, 2),
        ),
        Entrant(
            "duelist",
            "B",
            derive(load_build("l1_duelist"), rules),
            make_agent("tactical_v2", rules),
            pos=(8, 2),
        ),
        Entrant(
            "barbarian",
            "B",
            derive(load_build("l1_barbarian"), rules),
            make_agent("tactical_v2", rules),
            pos=(9, 4),
        ),
    ]
    b = Battle(rules, entrants, Streams(7), seed=7, field=field, check=True)
    for e in entrants:
        if e.pos is not None:
            b.ops.place(b.state.get(e.id), e.pos)
    b.state.order = ("guard", "backliner", "duelist", "barbarian")
    b.state.round = 1
    guard = b.state.get("guard")
    assert guard.gear.weapon is not None and guard.gear.weapon.reach == 2
    guard.stamina = 15
    guard.reach_hold = 3
    backliner = b.state.get("backliner")
    backliner.stamina = 11

    # 1. Both Duelist and Barbarian engage `guard` (1 OA = 4 stam) rather than running through
    #    two 4-stam OAs (8+ stam) to reach `backliner`.
    for who in ("duelist", "barbarian"):
        c = b.state.get(who)
        c.free_move_left = c.gear.movement
        moves = move_options(b, c, on_turn=True)
        assert moves is not None
        ag = make_agent("tactical_v2", b.rules)
        obs = b.observe(who)
        ans = ag.turn_command(
            TurnCommand(who, obs, ("round 1", f"turn {who}"), targets=(), moves=moves)
        )
        assert isinstance(ans, Move)
        assert distance(ans.path[-1], (3, 3), b.rules.grid) == 1
        rt = Board(obs, b.rules).routes(moves, moves.max_squares, include_holds=True)[ans.path[-1]]
        assert int(rt.exposure) <= 4

    # 2. If the screen hold is too expensive even for 1 OA (reach_hold = 6 -> 7 stam OA),
    #    `_approach` moves along a 0-exposure path and never pays OA stamina without attacking!
    guard.reach_hold = 6
    for who in ("duelist", "barbarian"):
        c = b.state.get(who)
        c.free_move_left = c.gear.movement
        moves = move_options(b, c, on_turn=True)
        assert moves is not None
        ag = make_agent("tactical_v2", b.rules)
        obs = b.observe(who)
        ans = ag.turn_command(
            TurnCommand(who, obs, ("round 1", f"turn {who}"), targets=(), moves=moves)
        )
        assert isinstance(ans, Move)
        rt = Board(obs, b.rules).routes(moves, c.gear.movement, include_holds=True)[ans.path[-1]]
        assert rt.exposure == 0
        assert not Board(obs, b.rules).threatening(ans.path[-1])


def test_tactical_v2_respects_hold_screen_but_slips_past_unheld_guard_for_archer() -> None:
    """With a 3-hold reach-1 guard blocking a healthy archer, tactical_v2 attacks the guard
    at 0 exposure; if the guard has 0 hold (1 stam OA), it still dives onto the archer."""
    arena = "#####\n#...#\n#...#\n#...#\n#####"
    b = _battle(
        arena,
        [
            ("guard", "A", "l1_sample", (2, 2)),
            ("archer", "A", "l1_archer", (1, 1)),
            ("hero", "B", "l1_duelist", (3, 2)),
        ],
    )
    hero = b.state.get("hero")
    hero.free_move_left = hero.gear.movement
    guard = b.state.get("guard")
    archer = b.state.get("archer")
    guard.stamina = 15
    archer.stamina = 10

    # With a 3-hold on guard (4 stam OA to pass), hero stays at 0 exposure and attacks guard!
    guard.reach_hold = 3
    moves = move_options(b, hero, on_turn=True)
    assert moves is not None
    ag = make_agent("tactical_v2", b.rules)
    obs = b.observe("hero")
    ans_held = ag.turn_command(
        TurnCommand("hero", obs, ("round 1", "turn hero"), targets=("guard",), moves=moves)
    )
    assert not isinstance(ans_held, Move)

    # With 0 hold on guard (only 1 stam OA to slip past), hero can dive onto the unengaged archer.
    guard.reach_hold = 0
    ag2 = make_agent("tactical_v2", b.rules)
    obs2 = b.observe("hero")
    ans_free = ag2.turn_command(
        TurnCommand("hero", obs2, ("round 1", "turn hero"), targets=("guard",), moves=moves)
    )
    assert isinstance(ans_free, Move)
    assert distance(ans_free.path[-1], (1, 1), b.rules.grid) == 1


def test_tactical_v2_parses_real_off_turn_context_and_avoids_yoyo_or_prefight_retreat() -> None:
    """Regression (session_593887):
    1. `_next_turn_after_context` must parse real engine `"off-turn after <id>"` labels (not
       just `"after <id>"`) so agents recognize when their own turn is next.
    2. Do not partially retreat during `"off-turn before the fight"` when unthreatened.
    3. Do not yo-yo backwards in `"off-turn after <me>"` right after ending your own turn when
       nobody on the board has moved, and never spend 2+ dashes on a healthy partial retreat."""
    from stamina_engine.model.build import Attributes, Build, Loadout

    arena = (
        "############\n"
        "#..........#\n"
        "#..........#\n"
        "#....==....#\n"
        "#....==....#\n"
        "#..........#\n"
        "#..........#\n"
        "############"
    )
    rules = preset("v0.13.3")
    field = parse_map(arena, "test")
    reach_guard = Build(
        name="reach_guard",
        level=15,
        attributes=Attributes(STR=3, AGI=1, FIN=2),
        loadouts=(("main", Loadout(armor="heavy", weapon="spear", grip="two")),),
        cores=("fighter",),
    )
    entrants = [
        Entrant(
            "guard", "A", derive(reach_guard, rules), make_agent("tactical_v2", rules), pos=(3, 3)
        ),
        Entrant(
            "rogue",
            "A",
            derive(load_build("l1_duelist"), rules),
            make_agent("tactical_v2", rules),
            pos=(1, 2),
        ),
        Entrant(
            "barb",
            "B",
            derive(load_build("l1_barbarian"), rules),
            make_agent("tactical_v2", rules),
            pos=(8, 5),
        ),
    ]
    b = Battle(rules, entrants, Streams(1), seed=1, field=field, check=True)
    for e in entrants:
        if e.pos is not None:
            b.ops.place(b.state.get(e.id), e.pos)
    b.state.order = ("guard", "rogue", "barb")
    b.state.round = 1

    barb = b.state.get("barb")
    ag = make_agent("tactical_v2", rules)
    assert isinstance(ag, TacticalAgent)

    # 1. Real engine context `"off-turn after rogue"` recognizes barb acts next -> Pass!
    ctx_after_rogue = ("round 1", "turn rogue", "off-turn after rogue")
    assert ag._next_turn_after_context(b.observe("barb"), ctx_after_rogue) == "barb"
    m_off = move_options(b, barb, on_turn=False)
    assert m_off is not None
    assert isinstance(
        ag.off_turn_move(OffTurnMove("barb", b.observe("barb"), ctx_after_rogue, m_off)),
        Pass,
    )

    # 2. Pre-fight `"off-turn before the fight"` does not partially retreat when unthreatened.
    assert isinstance(
        ag.off_turn_move(
            OffTurnMove("barb", b.observe("barb"), ("round 1", "off-turn before the fight"), m_off)
        ),
        Pass,
    )

    # 3. After advancing on its own turn against a 6-hold wall and ending its turn, barb must NOT
    #    immediately spend off-turn dashes retreating backwards in `"off-turn after barb"`.
    guard = b.state.get("guard")
    guard.stamina = 12
    guard.reach_hold = 6
    barb.free_move_left = barb.gear.movement
    m_turn = move_options(b, barb, on_turn=True)
    assert m_turn is not None
    ctx_turn = ("round 1", "turn barb")
    mv = ag.turn_command(TurnCommand("barb", b.observe("barb"), ctx_turn, targets=(), moves=m_turn))
    assert isinstance(mv, Move)
    barb.pos = mv.path[-1]
    m_post = move_options(b, barb, on_turn=True)
    end = ag.turn_command(
        TurnCommand("barb", b.observe("barb"), ctx_turn, targets=(), moves=m_post)
    )
    assert isinstance(end, EndTurn)
    m_after = move_options(b, barb, on_turn=False)
    assert m_after is not None
    ctx_after_barb = ("round 1", "turn barb", "off-turn after barb")
    assert isinstance(
        ag.off_turn_move(OffTurnMove("barb", b.observe("barb"), ctx_after_barb, m_after)),
        Pass,
    )


