"""Golden tests for Packet 0.13.5 rules and all 14 new class-tree abilities:
- Prone and dive-prone ranged reactions shelved in v0.13.5 (preserved in v0.13.0–v0.13.4)
- Steady Aim restricted to shots made on your turn (not during Opportunist in dash phases)
- Heavy Impact (Fighter T2 / Barbarian T2): Piercing 1 on heavy melee by STR/steps (+ OA at STR 5)
- Lock Down (Fighter T3, Hard to Shake): held move OA >=1 HP stops mover (free or 1 dash)
- Shield Wall (Fighter T3, Interpose + STR 3): ally holds + 1-2 Step-4 blocks at protector Defense
- Bind the Blade (Fighter T3, Duelist + FIN 2): Step-4 spend 1 held stam on attacker for +1 MD
- Measured Tempo (Fighter T3, Duelist + FIN 3): first Duelist melee step on turn doesn't escalate
- Sand in the Eyes (Rogue T1, CUN 1 + free hand): base-1 action on adjacent foe (+1 esc, 1/round)
- Hit and Run (Rogue T3): free dash-distance slip before/after/split around any Opportunist action
- Pinpoint Aim (Rogue T3): up to 1 aim die can crit per shot (d6 Critical Range Table + weapon crit)
- Merciless (Rogue T3 / Barbarian T3): follow-up OA after melee HP damage immediately ends turn
- Circle the Guard (Rogue T3, CUN 3): circling a foe waives escalation on first melee step vs it
- Swift Step (Monk T2): +1 dash square on turn, in dash phases, and on dives (no armor ban)
- Fluid Reserve (Monk T3): dash-phase spend 1 held on enemy to shift remaining hold to visible foes
- Disrupting Strike (Monk T3): melee HP damage adds +1 escalation to target (uncapped, incl. OAs)
- Closing Charge (Barbarian T2): first on-turn dash ending in melee reach doesn't escalate
"""

from __future__ import annotations

import pytest

from stamina_engine.agents.decisions import (
    AimChoice,
    AimRequest,
    Attack,
    BlocksRequest,
    DiveRequest,
    EndTurn,
    HoldRequest,
    Holds,
    Move,
    OATake,
    OffTurnMove,
    Pass,
    SandInTheEyes,
    ShiftHold,
    Shoot,
    TakeOA,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.analysis.ranged import shot as ranged_shot_dist
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import ConfigError, RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AbilityUsed,
    AttackResolved,
    AttackRolled,
    EscalationAdded,
    HoldEnded,
    HoldShifted,
    LockedDown,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout, validate
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, preset

RULES = preset("v0.13.5")
RULES_134 = preset("v0.13.4")
TABLE = load_table(equipment_for(RULES))
OPEN = parse_map("\n".join(["." * 10] * 10))
WALL_MAP = parse_map(
    "\n".join(
        [
            "..........",
            "....#.....",
            "....#.....",
            "....#.....",
            "....#.....",
            "..........",
        ]
    )
)


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([3] * 60))


def _of(agent: Listed, kind: type) -> list[object]:
    return [r for r in agent.requests if isinstance(r, kind)]


def _build(
    name: str,
    attrs: Attributes,
    weapon: str | None = "longsword",
    *,
    grip: str = "one",
    armor: str = "light",
    off_hand: str | None = None,
    cores: tuple[str, ...] = (),
    abilities: tuple[str, ...] = (),
    level: int = 30,
    budget: str = "ignore",
) -> Build:
    return Build(
        name=name,
        level=level,
        attributes=attrs,
        loadouts=(("main", Loadout(armor=armor, weapon=weapon, grip=grip, off_hand=off_hand)),),
        cores=cores,
        abilities=abilities,
        budget=budget,
    )


# --- 1. Preset, Prone shelving, and catalog validation -------------------------------


def test_v0_13_5_preset_and_prone_shelved() -> None:
    assert BASELINE == "v0.13.5"
    assert not RULES.movement.allows_prone()
    assert not RULES.ranged.allows_dive_prone()
    assert RULES.resources.steady_aim_on_turn_only()
    assert RULES.resources.ability_catalog_version() == "v0_13_5"

    assert RULES_134.movement.allows_prone()
    assert RULES_134.ranged.allows_dive_prone()
    assert not RULES_134.resources.steady_aim_on_turn_only()
    assert RULES.digest() != RULES_134.digest()

    # In v0.13.5, TurnCommand.can_drop_prone and DiveRequest.can_dive_prone are both False.
    a = Listed(turns=[Shoot("B"), EndTurn()], aims=[0], off_turn=[Pass()])
    b = Listed(turns=[EndTurn()], dives=[Pass()], block_answers=[Blocks(2, 0)], off_turn=[Pass()])
    Battle(
        RULES,
        [
            Entrant(
                "A",
                "red",
                derive(_build("a", Attributes(FIN=1), "shortbow", grip="two"), RULES),
                a,
                pos=(1, 2),
            ),
            Entrant("B", "blue", derive(_build("b", Attributes(AGI=1)), RULES), b, pos=(5, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    turn_reqs = _of(a, TurnCommand)
    assert turn_reqs and not turn_reqs[0].can_drop_prone  # type: ignore[attr-defined]
    dive_reqs = _of(b, DiveRequest)
    assert dive_reqs and not dive_reqs[0].can_dive_prone  # type: ignore[attr-defined]


def test_v0_13_5_ability_prereqs_and_version_gating() -> None:
    # New abilities rejected under v0.13.4, accepted under v0.13.5.
    cc_bad = _build(
        "barb",
        Attributes(STR=2),
        "greatsword",
        grip="two",
        cores=("barbarian",),
        abilities=("tear_free", "closing_charge"),
        budget="check",
    )
    with pytest.raises(ConfigError, match="not available in v0_13_4"):
        validate(cc_bad, RULES_134, TABLE)
    validate(cc_bad, RULES, TABLE)

    # Patient Opportunist remains shelved in v0.13.5.
    po = _build(
        "rog",
        Attributes(CUN=1),
        "dagger",
        cores=("rogue",),
        abilities=("quick_hands", "patient_opportunist"),
        budget="check",
    )
    with pytest.raises(ConfigError, match="shelved in v0_13_4"):
        validate(po, RULES, TABLE)

    # Attribute prerequisites: STR 3 (Shield Wall), FIN 2 (Bind), FIN 3 (Measured), CUN 1/3.
    sw_low = _build(
        "f",
        Attributes(STR=2),
        "longsword",
        off_hand="shield",
        cores=("fighter",),
        abilities=("interpose", "battle_ready", "stand_your_ground", "shield_wall"),
        budget="check",
    )
    with pytest.raises(ConfigError, match="STR 3"):
        validate(sw_low, RULES, TABLE)
    validate(
        _build(
            "f",
            Attributes(STR=3),
            "longsword",
            off_hand="shield",
            cores=("fighter",),
            abilities=("interpose", "battle_ready", "stand_your_ground", "shield_wall"),
            budget="check",
        ),
        RULES,
        TABLE,
    )

    sand_low = _build(
        "r",
        Attributes(CUN=0),
        "dagger",
        cores=("rogue",),
        abilities=("sand_in_the_eyes",),
        budget="check",
    )
    with pytest.raises(ConfigError, match="CUN 1"):
        validate(sand_low, RULES, TABLE)

    cg_low = _build(
        "r",
        Attributes(CUN=2),
        "dagger",
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "circle_the_guard"),
        budget="check",
    )
    with pytest.raises(ConfigError, match="CUN 3"):
        validate(cg_low, RULES, TABLE)

    mt_low = _build(
        "f",
        Attributes(FIN=2),
        "rapier",
        cores=("fighter",),
        abilities=("duelist", "battle_ready", "stand_your_ground", "measured_tempo"),
        budget="check",
    )
    with pytest.raises(ConfigError, match="FIN 3"):
        validate(mt_low, RULES, TABLE)


# --- 2. Steady Aim restricted to on your turn ----------------------------------------


def test_steady_aim_restricted_to_own_turn_in_v0_13_5() -> None:
    rogue = _build(
        "R",
        Attributes(AGI=1, FIN=1, CUN=3),
        "shortbow",
        grip="two",
        cores=("rogue",),
        abilities=("steady_aim",),
    )
    foe = _build("F", Attributes(STR=1), "longsword")

    def run_opp_shot(rules_obj: object) -> list[AimRequest]:
        r_agent = Listed(
            turns=[EndTurn()],
            hold_answers=[Holds({"F": 4})],
            off_turn=[Pass(), Shoot("F"), Pass()],
            aims=[AimChoice(0, use_hold=False)],
        )
        f_agent = Listed(turns=[EndTurn()], off_turn=[Pass()], block_answers=[Blocks(2, 0)])
        Battle(
            rules_obj,  # type: ignore[arg-type]
            [
                Entrant("R", "red", derive(rogue, rules_obj), r_agent, pos=(1, 2)),  # type: ignore[arg-type]
                Entrant("F", "blue", derive(foe, rules_obj), f_agent, pos=(5, 2)),  # type: ignore[arg-type]
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()
        return [req for req in r_agent.requests if isinstance(req, AimRequest)]

    reqs_135 = run_opp_shot(RULES)
    assert reqs_135 and reqs_135[0].steady_aim_held == 0
    reqs_134 = run_opp_shot(RULES_134)
    assert reqs_134 and reqs_134[0].steady_aim_held == 4

    # On your own turn in v0.13.5, Steady Aim STILL works!
    r_on_turn = Listed(
        turns=[EndTurn(), Shoot("F"), EndTurn()],
        hold_answers=[Holds({"F": 4}), Holds()],
        off_turn=[Pass()],
        aims=[AimChoice(2, use_hold=True)],
    )
    f_on_turn = Listed(turns=[EndTurn()], off_turn=[Pass()], block_answers=[Blocks(3, 0)])
    Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue, RULES), r_on_turn, pos=(1, 2)),
            Entrant("F", "blue", derive(foe, RULES), f_on_turn, pos=(5, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        field=OPEN,
        seed=1,
        round_cap=2,
        check=True,
    ).run()
    on_turn_aims = [req for req in r_on_turn.requests if isinstance(req, AimRequest)]
    assert on_turn_aims and on_turn_aims[0].steady_aim_held == 4


# --- 3. Heavy Impact (Fighter T2 / Barbarian T2) -------------------------------------


@pytest.mark.parametrize(
    ("strength", "steps", "expect_armor_applied"),
    [
        (2, 2, 3),  # STR 2 needs 3 steps -> no Piercing 1 against heavy armor (3)
        (2, 3, 2),  # STR 2 with 3 steps -> Piercing 1 -> armor 2
        (3, 1, 3),  # STR 3 needs 2 steps -> no Piercing 1
        (3, 2, 2),  # STR 3 with 2 steps -> Piercing 1 -> armor 2
        (5, 1, 2),  # STR 5 needs 1 step -> Piercing 1 -> armor 2
    ],
)
def test_heavy_impact_thresholds(
    strength: int, steps: int, expect_armor_applied: int
) -> None:
    attacker = _build(
        "A",
        Attributes(STR=strength, FIN=0),
        "greatsword",
        grip="two",
        cores=("fighter",),
        abilities=("battle_ready", "heavy_impact"),
    )
    defender = _build("D", Attributes(STR=3), "longsword", armor="heavy")
    a_agent = Listed(turns=[Attack("D"), EndTurn()], commit=[steps], off_turn=[Pass()])
    d_agent = Listed(turns=[EndTurn()], block_answers=[Blocks(0, 0)], off_turn=[Pass()])
    # Non-crit faces (3 on d10) so only Heavy Impact reduces armor.
    res = Battle(
        RULES,
        [
            Entrant("A", "red", derive(attacker, RULES), a_agent, pos=(2, 2)),
            Entrant("D", "blue", derive(defender, RULES), d_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:A": [3] * 10}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    assert resolved and resolved[0].armor_applied == expect_armor_applied
    blk_reqs = _of(d_agent, BlocksRequest)
    assert blk_reqs and blk_reqs[0].armor == expect_armor_applied  # type: ignore[attr-defined]


def test_heavy_impact_applies_to_oa_only_at_str_5() -> None:
    def oa_armor(strength: int) -> int:
        holder = _build(
            "H",
            Attributes(STR=strength, FIN=3),  # FIN 3 -> base OA cap 3 (1 greatsword step)
            "greatsword",
            grip="two",
            cores=("barbarian",),
            abilities=("tear_free", "heavy_impact"),
        )
        mover = _build("M", Attributes(STR=3), "longsword", armor="heavy")
        h_agent = Listed(turns=[EndTurn()], oas=[OATake("main", 1)], off_turn=[Pass()])
        m_agent = Listed(
            turns=[Move(((4, 2),)), EndTurn()],
            block_answers=[Blocks(0, 0)],
            off_turn=[Pass()],
        )
        res = Battle(
            RULES,
            [
                Entrant("H", "red", derive(holder, RULES), h_agent, pos=(2, 2)),
                Entrant("M", "blue", derive(mover, RULES), m_agent, pos=(3, 2)),
            ],
            Dice({"initiative": [1, 1, 10, 10], "attack:H": [3] * 10}),
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()
        resolved = [e for e in res.log if isinstance(e, AttackResolved)]
        assert resolved
        return resolved[0].armor_applied

    assert oa_armor(4) == 3
    assert oa_armor(5) == 2


# --- 4. Lock Down (Fighter T3) -------------------------------------------------------


def test_lock_down_free_move_and_single_dash_cancel() -> None:
    # Part A: Free movement -> stays in square and loses all remaining free movement.
    fighter = _build(
        "F",
        Attributes(STR=2, FIN=1),
        "longsword",
        cores=("fighter",),
        abilities=("battle_ready", "hard_to_shake", "stand_your_ground", "lock_down"),
    )
    mover = _build("M", Attributes(AGI=1), "dagger", armor="none")
    f_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"M": 2})],  # spending all 2 held on OA still triggers Lock Down!
        oas=[OATake("main", 1, use_held=2)],
        off_turn=[Pass()],
    )
    m_agent = Listed(
        turns=[Move(((4, 2), (5, 2), (6, 2))), EndTurn()],
        block_answers=[Blocks(0, 0)],
        off_turn=[Pass()],
    )
    res = Battle(
        RULES,
        [
            Entrant("F", "red", derive(fighter, RULES), f_agent, pos=(2, 2)),
            Entrant("M", "blue", derive(mover, RULES), m_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:F": [2]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert res.state.get("M").pos == (3, 2)  # stayed in source square
    assert res.state.get("F").holds.get("M", 0) == 0  # hold emptied by OA, still triggered!
    assert any(isinstance(e, LockedDown) and e.mode == "free" for e in res.log)
    # Next TurnCommand for M shows free_move_left == 0!
    m_turns = [r for r in m_agent.requests if isinstance(r, TurnCommand)]
    assert len(m_turns) >= 2 and m_turns[1].observation.me.free_move_left == 0

    # Part B: Multi-dash move -> cancels ONLY dash 1; unstarted dash 2 is NOT paid!
    f_agent2 = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"M": 2})],
        oas=[OATake("main", 1, use_held=2)],
        off_turn=[Pass()],
    )
    # In dash phase after F's turn, M (AGI 0 -> 1 sq/dash) declares a 3-sq (3-dash) move!
    m_agent2 = Listed(
        turns=[EndTurn()],
        off_turn=[Pass(), Move(((4, 2), (5, 2), (6, 2))), Pass()],
        block_answers=[Blocks(0, 0)],
    )
    mover_agi0 = _build("M", Attributes(AGI=0), "dagger", armor="none")
    res2 = Battle(
        RULES,
        [
            Entrant("F", "red", derive(fighter, RULES), f_agent2, pos=(2, 2)),
            Entrant("M", "blue", derive(mover_agi0, RULES), m_agent2, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:F": [2]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    dash_spends = [
        e
        for e in res2.log
        if isinstance(e, Spent) and e.who == "M" and e.category == "off_turn_move"
    ]
    assert len(dash_spends) == 1  # ONLY Dash 1 paid; Dash 2 & Dash 3 never paid!
    assert res2.state.get("M").pos == (3, 2)
    assert any(isinstance(e, LockedDown) and e.mode == "dash" for e in res2.log)


# --- 5. Shield Wall (Fighter T3) -----------------------------------------------------


def test_shield_wall_ally_holds_and_protector_defense() -> None:
    # Fighter (STR 3, AGI 2, FIN 2, shield -> MD 2 base + 1 wpn + 1 FIN + 1 AGI + 1 shield = 6)
    # protects shielded ally (MD 3) with 3 held stamina -> 2 Shield Wall blocks stop 12 dmg!
    fighter = _build(
        "F",
        Attributes(STR=3, AGI=2, FIN=2),
        "longsword",
        off_hand="shield",
        cores=("fighter",),
        abilities=("interpose", "battle_ready", "stand_your_ground", "shield_wall"),
    )
    ally = _build("A", Attributes(STR=2, AGI=0, FIN=0), "dagger", off_hand="shield", armor="none")
    enemy = _build("E", Attributes(STR=2, FIN=0), "greatsword", grip="two")

    f_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"A": 3})],
        uses=[UseAbility("shield_wall_2")],
        off_turn=[Pass()],
    )
    a_agent = Listed(
        turns=[EndTurn()],
        block_answers=[Blocks(1, 0)],  # ally's 1st perfect block still costs 1 (not 3)!
        off_turn=[Pass()],
    )
    e_agent = Listed(
        turns=[Attack("A"), EndTurn()],
        commit=[2],
        off_turn=[Pass()],
    )
    # 2 greatsword steps: each 1d10 + 3 + 2*2 = 1d10 + 7; faces [4, 4] -> 11 + 11 = 22 dmg.
    # Shield Wall 2 blocks at F's MD 6 stops 12 -> 10 remaining; A blocks 1 perfect (MD 4) -> 6 dmg.
    res = Battle(
        RULES,
        [
            Entrant("F", "red", derive(fighter, RULES), f_agent, pos=(2, 2)),
            Entrant("A", "red", derive(ally, RULES), a_agent, pos=(3, 2)),
            Entrant("E", "blue", derive(enemy, RULES), e_agent, pos=(4, 2)),
        ],
        Dice({"initiative": [12, 12, 8, 8, 1, 1], "attack:E": [4, 4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # F's HoldRequest included ally "A"
    h_reqs = _of(f_agent, HoldRequest)
    assert h_reqs and "A" in h_reqs[0].targets  # type: ignore[attr-defined]
    # F spent 3 held stam on A (1 + 2), non-action (escalation stayed 0)
    assert res.state.get("F").holds.get("A", 0) == 0
    assert res.state.get("F").trackers.actions_this_turn == 0
    # Ally faced 22 - 12 = 10 damage, and paid only 1 stamina for its own first perfect block!
    a_blks = _of(a_agent, BlocksRequest)
    assert a_blks and a_blks[0].damage == 10  # type: ignore[attr-defined]
    a_blk_spend = [
        e for e in res.log if isinstance(e, Spent) and e.who == "A" and e.category == "block"
    ]
    assert a_blk_spend and a_blk_spend[0].amount == 1


def test_shield_wall_ally_hold_ends_into_returning_when_ally_downed() -> None:
    fighter = _build(
        "F",
        Attributes(STR=3),
        "longsword",
        off_hand="shield",
        cores=("fighter",),
        abilities=("interpose", "battle_ready", "stand_your_ground", "shield_wall"),
    )
    ally = _build("A", Attributes(STR=0), "dagger", armor="none")  # 10 HP
    enemy = _build("E", Attributes(STR=3), "greatsword", grip="two")
    f_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"A": 3})],
        uses=[Pass()],
        off_turn=[Pass()],
    )
    a_agent = Listed(turns=[EndTurn()], block_answers=[Blocks(0, 0)], off_turn=[Pass()])
    e_agent = Listed(turns=[Attack("A"), EndTurn()], commit=[1], off_turn=[Pass()])
    res = Battle(
        RULES,
        [
            Entrant("F", "red", derive(fighter, RULES), f_agent, pos=(2, 2)),
            Entrant("A", "red", derive(ally, RULES), a_agent, pos=(3, 2)),
            Entrant("E", "blue", derive(enemy, RULES), e_agent, pos=(4, 2)),
        ],
        Dice({"initiative": [12, 12, 8, 8, 1, 1], "attack:E": [8]}),  # 17 dmg -> downs A
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert res.state.get("F").holds.get("A", 0) == 0
    assert res.state.get("F").parked == 3
    assert any(
        isinstance(e, HoldEnded) and e.who == "F" and e.target == "A" and e.reason == "target_down"
        for e in res.log
    )


# --- 6. Bind the Blade & Measured Tempo (Fighter T3) ---------------------------------


def test_bind_the_blade_and_measured_tempo() -> None:
    duelist_f = _build(
        "F",
        Attributes(STR=1, AGI=0, FIN=3),
        "rapier",  # 1H medium, empty off-hand -> Duelist active; base MD = 2+1+1 = 4
        cores=("fighter",),
        abilities=(
            "duelist",
            "battle_ready",
            "stand_your_ground",
            "bind_the_blade",
            "measured_tempo",
        ),
    )
    enemy = _build("E", Attributes(STR=4), "longsword")
    f_agent = Listed(
        turns=[Attack("E"), EndTurn()],
        commit=[2],  # rapier base 2: Measured Tempo freezes step 1 -> parts (2, 2) = 4, esc +1!
        hold_answers=[Holds({"E": 2})],
        uses=[UseAbility("bind_the_blade")],
        block_answers=[Blocks(2, 0)],
        off_turn=[Pass()],
    )
    e_agent = Listed(
        turns=[Attack("F"), EndTurn()],
        commit=[1],
        block_answers=[Blocks(2, 0)],
        off_turn=[Pass()],
    )
    res = Battle(
        RULES,
        [
            Entrant("F", "red", derive(duelist_f, RULES), f_agent, pos=(2, 2)),
            Entrant("E", "blue", derive(enemy, RULES), e_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:F": [1, 1], "attack:E": [4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # Measured Tempo: 2-step rapier cost 2 + 2 = 4 (not 2 + 3 = 5)!
    atk_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "F" and e.category == "attack"
    ]
    assert atk_spends and atk_spends[0].parts == (2, 2) and atk_spends[0].amount == 4
    assert any(
        isinstance(e, AbilityUsed) and e.who == "F" and e.ability == "measured_tempo"
        for e in res.log
    )
    # Bind the Blade: spent 1 held stam on E (2 -> 1), raising F's MD from 4 to 5!
    f_blks = _of(f_agent, BlocksRequest)
    assert f_blks and f_blks[0].defense == 5  # type: ignore[attr-defined]
    assert res.state.get("F").holds.get("E", 0) == 1


# --- 7. Sand in the Eyes (Rogue T1) --------------------------------------------------


def test_sand_in_the_eyes_on_turn_opportunist_and_once_per_round_cap() -> None:
    rogue1 = _build(
        "R1",
        Attributes(CUN=1, AGI=1),
        "dagger",  # 1H, free hand!
        cores=("rogue",),
        abilities=("sand_in_the_eyes",),
    )
    rogue2 = _build(
        "R2",
        Attributes(CUN=1, AGI=1),
        "dagger",
        cores=("rogue",),
        abilities=("sand_in_the_eyes",),
    )
    enemy = _build("E", Attributes(STR=1), "longsword")
    r1_agent = Listed(turns=[SandInTheEyes("E"), EndTurn()], off_turn=[Pass()])
    r2_agent = Listed(turns=[EndTurn()], off_turn=[Pass()])
    e_agent = Listed(turns=[Attack("R1"), EndTurn()], commit=[1], off_turn=[Pass()])
    res = Battle(
        RULES,
        [
            Entrant("R1", "red", derive(rogue1, RULES), r1_agent, pos=(2, 2)),
            Entrant("R2", "red", derive(rogue2, RULES), r2_agent, pos=(4, 2)),
            Entrant("E", "blue", derive(enemy, RULES), e_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [12, 12, 8, 8, 1, 1], "attack:E": [4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # R1 sanded E -> +1 escalation on E; R2 cannot sand E a second time before E's turn ends!
    assert any(
        isinstance(e, EscalationAdded) and e.who == "E" and e.source == "sand_in_the_eyes"
        for e in res.log
    )
    r2_turns = _of(r2_agent, TurnCommand)
    assert r2_turns and r2_turns[0].sand_targets == ()  # type: ignore[attr-defined]
    # E's first attack step on its turn paid base 2 + 1 (sanded escalation) = 3!
    e_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "E" and e.category == "attack"
    ]
    assert e_spends and e_spends[0].amount == 3


# --- 8. Hit and Run (Rogue T3) -------------------------------------------------------


def test_hit_and_run_split_movement_for_melee_and_shot() -> None:
    # Rogue (AGI 1 -> dash distance 2) slips 1 sq before shooting, then 1 sq after!
    rogue = _build(
        "R",
        Attributes(AGI=1, FIN=1, CUN=3),  # Opportunist cap = 5 (shortbow base 3 fits)
        "shortbow",
        grip="two",
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "hit_and_run"),
    )
    foe = _build("F", Attributes(STR=1), "longsword")
    # Wall at x=4, y=1..4. R starts at (3, 1) (total cover from F at (5, 2)), slips to (3, 0)
    # to peek past wall, shoots F, then uses remaining 1 sq to duck back to (3, 1)!
    r_agent = Listed(
        turns=[EndTurn()],
        off_turn=[Shoot("F", slip_path=((3, 0),)), Pass()],
        aims=[0],
        dives=[Move(((3, 1),))],
    )
    f_agent = Listed(
        turns=[EndTurn()], dives=[Pass()], block_answers=[Blocks(2, 0)], off_turn=[Pass()]
    )
    res = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue, RULES), r_agent, pos=(3, 1)),
            Entrant("F", "blue", derive(foe, RULES), f_agent, pos=(5, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        field=WALL_MAP,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert res.state.get("R").pos == (3, 1)  # peeked to (3, 0), shot, ducked back to (3, 1)!
    hr_dives = [req for req in r_agent.requests if isinstance(req, DiveRequest) and req.hit_and_run]
    assert hr_dives and hr_dives[0].moves.max_squares == 1
    assert any(
        isinstance(e, AbilityUsed) and e.who == "R" and e.ability == "hit_and_run"
        for e in res.log
    )


# --- 9. Pinpoint Aim (Rogue T3) ------------------------------------------------------


def test_pinpoint_aim_caps_at_one_aim_crit_plus_weapon_crit() -> None:
    rogue = _build(
        "R",
        Attributes(FIN=1),  # crit_widen = 1 -> d6 crits on 5-6
        "shortbow",
        grip="two",
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "pinpoint_aim"),
    )
    target = _build("T", Attributes(STR=2), "longsword", armor="medium")
    # Weapon d4 rolls 4 (crit #1); free aim d6 rolls 6 (aim crit #1); bought d6 rolls 5 (capped!)
    r_agent = Listed(turns=[Shoot("T"), EndTurn()], aims=[1], off_turn=[Pass()])
    t_agent = Listed(
        turns=[EndTurn()], dives=[Pass()], block_answers=[Blocks(0, 0)], off_turn=[Pass()]
    )
    res = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue, RULES), r_agent, pos=(1, 2)),
            Entrant("T", "blue", derive(target, RULES), t_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:R": [4, 6, 5]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    rolled = [e for e in res.log if isinstance(e, AttackRolled)]
    assert rolled and rolled[0].crit_dice == 2  # 1 weapon + 1 aim (second aim crit capped!)

    # Exact distribution check via analysis/ranged.py
    prof = derive(rogue, RULES).main
    assert prof.weapon is not None
    dist = ranged_shot_dist(prof.weapon, 2, 1, "band 1", RULES, 0, pinpoint_aim=True)
    max_crits = max(c for (_, c, _) in dist)
    assert max_crits == 2  # weapon (<=1) + aim (<=1) = 2


# --- 10. Merciless (Rogue T3 / Barbarian T3) -----------------------------------------


def test_merciless_followup_oa_ends_turn_after_press_the_wound() -> None:
    barb = _build(
        "B",
        Attributes(STR=2, FIN=3),  # OA cap 3 -> can 1-step greatsword OA!
        "greatsword",
        grip="two",
        cores=("barbarian",),
        abilities=("tear_free", "cornered", "merciless"),
    )
    foe = _build("F", Attributes(STR=6), "dagger", armor="none")  # 16 HP -> survives 1st hit!
    b_agent = Listed(
        turns=[Attack("F"), Attack("F"), EndTurn()],  # 2nd Attack must NOT run because turn ends!
        commit=[1],
        uses=[UseAbility("press_the_wound")],
        oas=[OATake("main", 1)],
        off_turn=[Pass()],
    )
    f_agent = Listed(
        turns=[EndTurn()],
        block_answers=[Blocks(0, 0), Blocks(0, 0)],
        off_turn=[Pass()],
    )
    res = Battle(
        RULES,
        [
            Entrant("B", "red", derive(barb, RULES), b_agent, pos=(2, 2)),
            Entrant("F", "blue", derive(foe, RULES), f_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:B": [2, 2]}),  # 2+3+4+3=12 dmg (<16 HP on 1st)
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # Press the Wound ran BEFORE Merciless OA; Merciless fired; B got only 1 TurnCommand!
    ab_names = [e.ability for e in res.log if isinstance(e, AbilityUsed) and e.who == "B"]
    assert ab_names == ["press_the_wound", "merciless"]
    assert len(_of(b_agent, TurnCommand)) == 1
    assert len(_of(b_agent, TakeOA)) == 1


# --- 11. Circle the Guard (Rogue T3) -------------------------------------------------


def test_circle_the_guard_freezes_first_melee_step() -> None:
    rogue = _build(
        "R",
        Attributes(AGI=1, FIN=1, CUN=3),
        "shortsword",  # base 1
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "circle_the_guard"),
    )
    foe = _build("F", Attributes(STR=0), "longsword")
    # R starts adjacent at (2, 2) to F at (3, 2), circles to (3, 1), attacks 2 steps.
    r_agent = Listed(
        turns=[Move(((3, 1),)), Attack("F"), EndTurn()],
        commit=[2],  # without Circle: 1+2=3; with Circle: 1+1=2!
        avoids=[],
        off_turn=[Pass()],
    )
    f_agent = Listed(
        turns=[EndTurn()], oas=[OATake()], block_answers=[Blocks(2, 0)], off_turn=[Pass()]
    )
    res = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue, RULES), r_agent, pos=(2, 2)),
            Entrant("F", "blue", derive(foe, RULES), f_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:R": [3, 3]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    atk_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "R" and e.category == "attack"
    ]
    assert atk_spends and atk_spends[0].parts == (1, 1) and atk_spends[0].amount == 2
    assert any(
        isinstance(e, AbilityUsed) and e.who == "R" and e.ability == "circle_the_guard"
        for e in res.log
    )


# --- 12. Swift Step (Monk T2) --------------------------------------------------------


def test_swift_step_adds_one_square_to_all_dashes_even_in_armor() -> None:
    monk = _build(
        "M",
        Attributes(STR=3, AGI=1),  # AGI 1 normally 2 sq/dash; Swift Step -> 3 sq/dash!
        "longsword",
        armor="heavy",  # no armor restriction!
        cores=("monk",),
        abilities=("ready_poise", "swift_step"),
    )
    prof = derive(monk, RULES).main
    assert prof.squares_per_purchase == 3
    assert prof.extra_squares_per_purchase == 3


# --- 13. Fluid Reserve (Monk T3) -----------------------------------------------------


def test_fluid_reserve_shifts_enemy_holds_in_dash_phase() -> None:
    monk = _build(
        "M",
        Attributes(AGI=1, WIL=2),
        "dagger",
        cores=("monk",),
        abilities=("ready_poise", "release_the_breath", "fluid_reserve"),
    )
    e1 = _build("E1", Attributes(STR=1), "longsword")
    e2 = _build("E2", Attributes(STR=1), "longsword")
    e3 = _build("E3", Attributes(STR=1), "longsword")
    # Wall at x=4, y=1..4: M at (2, 2) sees E1 (3, 2) and E2 (2, 4), NOT E3 behind wall (6, 2)!
    m_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"E1": 4})],
        # Opening pass, then after M's turn shift 2 of E1's remaining 3 onto E2 (leaving 1 on E1)!
        off_turn=[Pass(), ShiftHold("E1", {"E2": 2}), Pass()],
    )
    def _idle() -> Listed:
        return Listed(turns=[EndTurn()], off_turn=[Pass()])

    res = Battle(
        RULES,
        [
            Entrant("M", "red", derive(monk, RULES), m_agent, pos=(2, 2)),
            Entrant("E1", "blue", derive(e1, RULES), _idle(), pos=(3, 2)),
            Entrant("E2", "blue", derive(e2, RULES), _idle(), pos=(2, 4)),
            Entrant("E3", "blue", derive(e3, RULES), _idle(), pos=(6, 2)),
        ],
        Dice({"initiative": [12, 12, 6, 6, 4, 4, 1, 1]}),
        field=WALL_MAP,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # E3 behind total cover is NOT in fluid_targets; E2 IS!
    ot_reqs = [
        r for r in m_agent.requests if isinstance(r, OffTurnMove) and r.fluid_sources
    ]
    assert ot_reqs
    assert "E2" in ot_reqs[0].fluid_targets and "E3" not in ot_reqs[0].fluid_targets
    assert res.state.get("M").holds == {"E1": 1, "E2": 2}
    assert res.state.get("M").trackers.actions_this_turn == 0  # non-action!
    assert any(isinstance(e, HoldShifted) and e.who == "M" and e.source == "E1" for e in res.log)

    # Shifting onto unseen E3 is rejected by Broker!
    m_bad = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"E1": 3})],
        off_turn=[Pass(), ShiftHold("E1", {"E3": 2}), Pass()],
    )
    with pytest.raises(RulesError, match="can't shift held stamina onto E3"):
        Battle(
            RULES,
            [
                Entrant("M", "red", derive(monk, RULES), m_bad, pos=(2, 2)),
                Entrant("E1", "blue", derive(e1, RULES), _idle(), pos=(3, 2)),
                Entrant("E2", "blue", derive(e2, RULES), _idle(), pos=(2, 4)),
                Entrant("E3", "blue", derive(e3, RULES), _idle(), pos=(6, 2)),
            ],
            Dice({"initiative": [12, 12, 6, 6, 4, 4, 1, 1]}),
            field=WALL_MAP,
            seed=1,
            round_cap=1,
            check=True,
        ).run()


# --- 14. Disrupting Strike (Monk T3) -------------------------------------------------


def test_disrupting_strike_stacks_on_each_melee_wound() -> None:
    monk = _build(
        "M",
        Attributes(STR=1, FIN=1),
        "shortsword",
        cores=("monk",),
        abilities=("ready_poise", "release_the_breath", "disrupting_strike"),
    )
    foe = _build("F", Attributes(STR=1), "longsword", armor="none")
    m_agent = Listed(
        turns=[Attack("F"), Attack("F"), EndTurn()],
        commit=[1, 1],
        off_turn=[Pass()],
    )
    f_agent = Listed(
        turns=[Attack("M"), EndTurn()],
        commit=[1],
        block_answers=[Blocks(0, 0), Blocks(0, 0)],
        off_turn=[Pass()],
    )
    res = Battle(
        RULES,
        [
            Entrant("M", "red", derive(monk, RULES), m_agent, pos=(2, 2)),
            Entrant("F", "blue", derive(foe, RULES), f_agent, pos=(3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:M": [2, 2], "attack:F": [4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    escs = [
        e for e in res.log if isinstance(e, EscalationAdded) and e.source == "disrupting_strike"
    ]
    assert len(escs) == 2  # both separate melee wounds stacked +1 each -> +2 escalation!
    f_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "F" and e.category == "attack"
    ]
    assert f_spends and f_spends[0].amount == 4  # longsword base 2 + 2 disrupted escalation!


# --- 15. Closing Charge (Barbarian T2) -----------------------------------------------


def test_closing_charge_waives_first_on_turn_dash_into_reach_only() -> None:
    barb = _build(
        "B",
        Attributes(STR=2, AGI=0),  # free move 5, dash 1 sq
        "greatsword",
        grip="two",
        armor="light",
        cores=("barbarian",),
        abilities=("tear_free", "closing_charge"),
    )
    foe = _build("F", Attributes(STR=1), "longsword")
    # B at (0, 2), F at (7, 2): B moves 5 free to (5, 2), then 1 dash to (6, 2) (adjacent to F),
    # then attacks with 1 greatsword step! Closing Charge waives dash escalation -> attack costs 3!
    b_agent = Listed(
        turns=[
            Move(((1, 2), (2, 2), (3, 2), (4, 2), (5, 2), (6, 2))),
            Attack("F"),
            EndTurn(),
        ],
        commit=[1],
        off_turn=[Pass()],
    )
    f_agent = Listed(turns=[EndTurn()], block_answers=[Blocks(2, 0)], off_turn=[Pass()])
    res = Battle(
        RULES,
        [
            Entrant("B", "red", derive(barb, RULES), b_agent, pos=(0, 2)),
            Entrant("F", "blue", derive(foe, RULES), f_agent, pos=(7, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:B": [4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    dash_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "B" and e.category == "extra_move"
    ]
    atk_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "B" and e.category == "attack"
    ]
    assert dash_spends and dash_spends[0].amount == 1  # paid normal dash cost
    assert atk_spends and atk_spends[0].amount == 3  # base 3 + 0 escalation (waived!)
    assert any(
        isinstance(e, AbilityUsed) and e.who == "B" and e.ability == "closing_charge"
        for e in res.log
    )
