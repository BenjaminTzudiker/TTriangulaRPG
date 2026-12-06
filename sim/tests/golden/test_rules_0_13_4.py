"""Golden tests for Packet 0.13.4 rules and abilities:
- Free draws keep the "before you attack, shoot or cast" window (with shield-removal exception);
  Duelist's extra Movement square closes it once used
- Rogue core Opportunist: 2 + CUN cap + built-in free dash-distance melee slip, paid before the
  slip (no withdraw; lost if the target isn't in reach afterwards)
- Patient Opportunist shelved in v0.13.4 (kept in v0.13.3)
- Duelist (Fighter T1 / Rogue T1): +1 movement & once-per-turn Fencing Footwork
- Off-Balance (Rogue T2): grazing melee block disables non-hold OAs until end of next turn
- Slip Away (Rogue T2, CUN 2: +1 MD) & Clean Escape (Rogue T3, CUN 4: +2 MD, +2 RD on dives)
- Trained Guard (Monk T3, INT 3 or WIL 3): up to 3 Poised Guard / Deflect Missiles blocks
"""

from __future__ import annotations

import pytest

from stamina_engine.agents.decisions import (
    AbilityRequest,
    Attack,
    Avoid,
    AvoidOA,
    BlocksRequest,
    Commitment,
    DiveRequest,
    Draw,
    DropProne,
    EndTurn,
    ForcedMoveRequest,
    ForceMove,
    Holds,
    Move,
    OATake,
    OffTurnMove,
    Pass,
    Shoot,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import ConfigError, RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AbilityUsed,
    AttackAvoided,
    AttackResolved,
    AttackRolled,
    OpportunityDeclared,
    OpportunityUnavailable,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout, validate
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, preset

RULES = preset("v0.13.4")
RULES_133 = preset("v0.13.3")
TABLE = load_table(equipment_for(RULES))
OPEN = parse_map("\n".join(["." * 10] * 10))


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([5] * 40))


def _of(agent: Listed, kind: type) -> list[object]:
    return [r for r in agent.requests if isinstance(r, kind)]


# --- Preset & backward compatibility -------------------------------------------------


def test_v0_13_4_preset_and_backward_compat() -> None:
    assert BASELINE == "v0.13.4"
    assert equipment_for(RULES) == "v0_13_3"
    assert RULES.resources.opportunist_cap_base() == 2
    assert RULES.resources.opportunist_has_melee_slip()
    assert RULES.resources.ability_catalog_version() == "v0_13_4"

    assert RULES_133.resources.opportunist_cap_base() == 1
    assert not RULES_133.resources.opportunist_has_melee_slip()
    assert RULES_133.resources.ability_catalog_version() == "v0_13_3"
    assert RULES.digest() != RULES_133.digest()

    # Patient Opportunist is shelved in v0.13.4, still valid in v0.13.3.
    po_build = Build(
        "po_rogue",
        10,
        Attributes(AGI=1, FIN=1, CUN=1),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "patient_opportunist"),
    )
    with pytest.raises(ConfigError, match="shelved in v0_13_4"):
        validate(po_build, RULES, TABLE)
    validate(po_build, RULES_133, load_table(equipment_for(RULES_133)))


# --- Free draws before attacking (and shield-removal exception) ------------------------


def test_free_draws_after_moving_and_shield_exception() -> None:
    fighter_b = Build(
        "switcher",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (
            ("sword", Loadout(armor="none", weapon="longsword", grip="one")),
            ("sword2h", Loadout(armor="none", weapon="longsword", grip="two")),
            ("board", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
            ("dagger", Loadout(armor="none", weapon="dagger", grip="one")),
        ),
        cores=("fighter",),
    )
    dummy_b = Build(
        "dummy",
        1,
        Attributes(STR=1, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )

    # 1) Moving first leaves the free draw window open (v0.13.4 and v0.13.3 alike).
    for rules, expected_cost, expected_advances in ((RULES, 0, False), (RULES_133, 0, False)):
        f_agent = Listed(
            turns=[Move(((2, 2),)), Draw("dagger"), EndTurn()],
            off_turn=[Pass()],
        )
        d_agent = Listed(turns=[EndTurn()], off_turn=[Pass()])
        b = Battle(
            rules,
            [
                Entrant("F", "red", derive(fighter_b, rules), f_agent, "sword", (1, 2)),
                Entrant("D", "blue", derive(dummy_b, rules), d_agent, "main", (8, 2)),
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            round_cap=1,
            seed=0,
            check=True,
            field=OPEN,
        )
        b.run()
        tcs = _of(f_agent, TurnCommand)
        assert isinstance(tcs[0], TurnCommand) and isinstance(tcs[1], TurnCommand)
        # Before moving: dagger draw is free (0 stam, not an action).
        before_dag = next(d for d in tcs[0].draws if d.loadout == "dagger")
        assert before_dag.quote.total == 0 and not before_dag.quote.advances
        # After moving (before attacking): still free.
        after_dag = next(d for d in tcs[1].draws if d.loadout == "dagger")
        assert after_dag.quote.total == expected_cost
        assert bool(after_dag.quote.advances) is expected_advances

    # 2) Shield removal: moving first, then switching directly from board (1H longsword +
    # shield) to sword2h (2H longsword) costs only 1 (shield removal), the grip change free.
    f2 = Listed(
        turns=[Move(((2, 2),)), Draw("sword2h"), EndTurn()],
        off_turn=[Pass()],
    )
    d2 = Listed(turns=[EndTurn()], off_turn=[Pass()])
    b2 = Battle(
        RULES,
        [
            Entrant("F", "red", derive(fighter_b, RULES), f2, "board", (1, 2)),
            Entrant("D", "blue", derive(dummy_b, RULES), d2, "main", (8, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    b2.run()
    tcs2 = _of(f2, TurnCommand)
    # tcs2[1]: after moving, switching board -> sword2h costs 1 (shield removal) and advances.
    drop_and_2h = next(d for d in tcs2[1].draws if d.loadout == "sword2h")  # type: ignore[attr-defined]
    assert drop_and_2h.quote.total == 1 and drop_and_2h.quote.advances
    assert b2.state.get("F").loadout == "sword2h"


def test_duelist_extra_square_closes_free_draws() -> None:
    duelist_b = Build(
        "duelist",
        2,
        Attributes(STR=2, AGI=1, FIN=1),
        (
            ("rapier", Loadout(armor="none", weapon="rapier", grip="one")),
            ("greatsword", Loadout(armor="none", weapon="greatsword", grip="two")),
        ),
        cores=("fighter",),
        abilities=("duelist",),
    )
    dummy_b = Build("d", 1, Attributes(STR=1), (("m", Loadout(weapon="dagger", grip="one")),))
    six = tuple((x, 2) for x in range(2, 8))  # 6 squares: (2,2) .. (7,2)
    seven = six + ((8, 2),)  # 7 squares: uses Duelist's extra square

    def run(path: tuple[tuple[int, int], ...]) -> tuple[Listed, Battle]:
        agent = Listed(turns=[Move(path), Draw("greatsword"), EndTurn()], off_turn=[Pass()])
        b = Battle(
            RULES,
            [
                Entrant("F", "red", derive(duelist_b, RULES), agent, "rapier", (1, 2)),
                Entrant(
                    "D",
                    "blue",
                    derive(dummy_b, RULES),
                    Listed(turns=[EndTurn()], off_turn=[Pass()]),
                    "m",
                    (1, 8),
                ),
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            round_cap=1,
            seed=0,
            check=True,
            field=OPEN,
        )
        b.run()
        return agent, b

    # 6 squares (Movement 7 with Duelist): the extra square is unused, so drawing the greatsword
    # is still free, and the 6 squares already moved use up its Movement of 6.
    a6, b6 = run(six)
    tc6 = _of(a6, TurnCommand)
    assert isinstance(tc6[1], TurnCommand)
    gs6 = next(d for d in tc6[1].draws if d.loadout == "greatsword")
    assert gs6.quote.total == 0 and not gs6.quote.advances
    assert isinstance(tc6[2], TurnCommand)
    assert tc6[2].observation.me.free_move_left == 0

    # 7 squares: the extra square was used, so the greatsword draw is an action (base 3).
    a7, b7 = run(seven)
    tc7 = _of(a7, TurnCommand)
    assert isinstance(tc7[1], TurnCommand)
    gs7 = next(d for d in tc7[1].draws if d.loadout == "greatsword")
    assert gs7.quote.total == 3 and gs7.quote.advances


# --- Opportunist 2 + CUN cap + free melee slip --------------------------------------


def test_opportunist_2_plus_cun_and_free_melee_slip() -> None:
    rogue_b = Build(
        "rogue",
        1,
        Attributes(STR=1, AGI=1, FIN=1, CUN=0),  # 2 + 0 = 2 budget in v0.13.4; dash = 2 sq
        (("main", Loadout(armor="light", weapon="rapier", grip="one")),),
        cores=("rogue",),
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    # Rogue at (1, 2), Foe at (4, 2) -> distance 3; slipping 2 sq to (3, 2) puts Rogue adjacent!
    r_agent = Listed(
        off_turn=[Attack("F", slip_path=((2, 2), (3, 2))), Pass()],
        commit=[1],
        turns=[EndTurn()],
    )
    f_agent = Listed(
        off_turn=[Pass()],
        block_answers=[Blocks(0, 0)],
        turns=[EndTurn()],
    )
    b = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue_b, RULES), r_agent, "main", (1, 2)),
            Entrant("F", "blue", derive(foe_b, RULES), f_agent, "main", (4, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:R": [4]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res = b.run()
    ots = _of(r_agent, OffTurnMove)
    first_ot = ots[0]
    assert isinstance(first_ot, OffTurnMove)
    assert first_ot.opportunist_budget == 2  # 2 + CUN(0)
    assert first_ot.opportunist_slip is not None
    assert first_ot.opportunist_slip.max_squares == 2
    assert (3, 2) in first_ot.opportunist_slip_targets
    assert "F" in first_ot.opportunist_slip_targets[(3, 2)]

    # The attack is declared and paid before the slip (still at (1, 2)), with no withdrawal.
    (comm,) = _of(r_agent, Commitment)
    assert isinstance(comm, Commitment)
    assert not comm.allow_withdraw
    assert comm.observation.me.pos == (1, 2)
    assert b.state.get("R").pos == (3, 2)
    # Rapier (base 2) 1-step costs 2 stamina (no escalation from free slip!), fits 2 + 0 budget!
    assert comm.quotes[0].total == 2
    assert any(isinstance(e, AttackResolved) and e.attacker == "R" for e in res.log)

    # Confirm broker rejects withdrawing (0 steps) when allow_withdraw=False.
    bad_r = Listed(
        off_turn=[Attack("F", slip_path=((2, 2), (3, 2))), Pass()],
        commit=[0],
        turns=[EndTurn()],
    )
    b_bad = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue_b, RULES), bad_r, "main", (1, 2)),
            Entrant(
                "F",
                "blue",
                derive(foe_b, RULES),
                Listed(off_turn=[Pass()], turns=[EndTurn()]),
                "main",
                (4, 2),
            ),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    with pytest.raises(RulesError, match=r"committed 0; options 1\.\."):
        b_bad.run()


def test_opportunist_slip_attack_lost_if_target_not_in_reach() -> None:
    # R pays for the attack, then slips away from G (no avoidance paid). G's opportunity attack
    # downs R mid-slip, so the paid attack on F is lost: no roll, stamina stays spent.
    rogue_b = Build(
        "rogue",
        1,
        Attributes(STR=1, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="light", weapon="rapier", grip="one")),),
        cores=("rogue",),
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    guard_b = Build(
        "guard",
        4,
        Attributes(FIN=3),
        (("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    r_agent = Listed(
        off_turn=[Attack("F", slip_path=((2, 2), (3, 2))), Pass()],
        commit=[1],
        avoids=[Avoid()],
        block_answers=[Blocks(0, 0)],
        turns=[EndTurn()],
    )
    b = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue_b, RULES), r_agent, "main", (1, 2)),
            Entrant(
                "F",
                "blue",
                derive(foe_b, RULES),
                Listed(off_turn=[Pass()], turns=[EndTurn()]),
                "main",
                (4, 2),
            ),
            Entrant(
                "G",
                "blue",
                derive(guard_b, RULES),
                Listed(off_turn=[Pass()], oas=[OATake("main", 2)], turns=[EndTurn()]),
                "main",
                (1, 3),
            ),
            # A passive ally keeps the battle going after R goes down.
            Entrant(
                "A",
                "red",
                derive(foe_b, RULES),
                Listed(off_turn=[Pass()], turns=[EndTurn()]),
                "main",
                (8, 8),
            ),
        ],
        Dice({"initiative": [10, 10, 1, 1, 1, 2, 2, 2], "attack:G": [4, 4]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res = b.run()
    assert len(_of(r_agent, Commitment)) == 1
    assert any(isinstance(e, OpportunityDeclared) and e.attacker == "G" for e in res.log)
    assert not b.state.get("R").active
    assert any(isinstance(e, AttackAvoided) and e.attacker == "R" for e in res.log)
    assert not any(isinstance(e, AttackRolled) and e.attacker == "R" for e in res.log)
    assert not any(isinstance(e, AttackResolved) and e.attacker == "R" for e in res.log)


def test_opportunist_v0_13_3_keeps_1_plus_cun_and_no_slip() -> None:
    rogue_b = Build(
        "rogue",
        1,
        Attributes(STR=1, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=1, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    r_agent = Listed(off_turn=[Pass()], turns=[EndTurn()])
    f_agent = Listed(off_turn=[Pass()], turns=[EndTurn()])
    b = Battle(
        RULES_133,
        [
            Entrant("R", "red", derive(rogue_b, RULES_133), r_agent, "main", (1, 2)),
            Entrant("F", "blue", derive(foe_b, RULES_133), f_agent, "main", (2, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    b.run()
    first_ot = _of(r_agent, OffTurnMove)[0]
    assert isinstance(first_ot, OffTurnMove)
    assert first_ot.opportunist_budget == 1  # 1 + CUN(0) in v0.13.3
    assert first_ot.opportunist_slip is None


# --- Duelist (+1 movement, loadout sync, Fencing Footwork) ---------------------------


def test_duelist_movement_bonus_and_loadout_sync() -> None:
    duelist_b = Build(
        "duelist",
        2,
        Attributes(STR=2, AGI=1, FIN=1),
        (
            ("rapier", Loadout(armor="none", weapon="rapier", grip="one")),
            ("greatsword", Loadout(armor="none", weapon="greatsword", grip="two")),
            ("board", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
            ("twin", Loadout(armor="none", weapon="dagger", grip="one", off_hand="dagger")),
        ),
        cores=("fighter",),
        abilities=("duelist",),
    )
    validate(duelist_b, RULES, TABLE)
    prof = derive(duelist_b, RULES, TABLE)
    assert prof.loadout("rapier").duelist_active
    assert prof.loadout("rapier").movement == 7  # 5 + 1 odd AGI + 1 Duelist
    assert not prof.loadout("greatsword").duelist_active
    assert prof.loadout("greatsword").movement == 6
    assert not prof.loadout("board").duelist_active
    assert prof.loadout("board").movement == 6
    assert not prof.loadout("twin").duelist_active
    assert prof.loadout("twin").movement == 6

    # Switching from rapier -> greatsword at start of turn drops free_move_left from 7 to 6.
    f_agent = Listed(turns=[Draw("greatsword"), EndTurn()], off_turn=[Pass()])
    d_agent = Listed(turns=[EndTurn()], off_turn=[Pass()])
    dummy_d = Build("d", 1, Attributes(STR=1), (("m", Loadout(weapon="dagger", grip="one")),))
    b = Battle(
        RULES,
        [
            Entrant("F", "red", prof, f_agent, "rapier", (1, 2)),
            Entrant("D", "blue", derive(dummy_d, RULES), d_agent, "m", (8, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    b.run()
    tcs = _of(f_agent, TurnCommand)
    assert isinstance(tcs[0], TurnCommand) and isinstance(tcs[1], TurnCommand)
    assert tcs[0].observation.me.free_move_left == 7
    assert tcs[1].observation.me.free_move_left == 6


def test_duelist_fencing_footwork_avoids_target_oa_unless_held_and_once_per_turn() -> None:
    duelist_b = Build(
        "duelist",
        2,
        Attributes(STR=2, AGI=1, FIN=1),
        (("rapier", Loadout(armor="none", weapon="rapier", grip="one")),),
        cores=("fighter",),
        abilities=("duelist",),
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )

    # Case 1: target has NO hold -> Duelist steps away with 0 OA from target, spends all free move,
    # and does not get a second footwork prompt after a second attack on the same turn.
    d_agent = Listed(
        turns=[Attack("F"), EndTurn()],
        commit=[1],
        force_moves=[ForceMove((2, 2))],
        off_turn=[Pass()],
    )
    f_agent = Listed(turns=[EndTurn()], block_answers=[Blocks(0, 0)], off_turn=[Pass()])
    b = Battle(
        RULES,
        [
            Entrant("D", "red", derive(duelist_b, RULES), d_agent, "rapier", (3, 2)),
            Entrant("F", "blue", derive(foe_b, RULES), f_agent, "main", (4, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:D": [4]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res = b.run()
    fms = _of(d_agent, ForcedMoveRequest)
    assert len(fms) == 1
    assert isinstance(fms[0], ForcedMoveRequest)
    assert fms[0].ability == "duelist_footwork"
    assert not _of(d_agent, AvoidOA)  # No OA from target F!
    assert not any(isinstance(e, OpportunityDeclared) for e in res.log)
    assert b.state.get("D").pos == (2, 2)
    # After footwork, free_move_left is 0 on the next TurnCommand.
    tcs = _of(d_agent, TurnCommand)
    assert isinstance(tcs[1], TurnCommand)
    assert tcs[1].observation.me.free_move_left == 0

    # Case 2: target HOLDS the Duelist -> Fencing Footwork DOES provoke from target!
    d2 = Listed(
        turns=[Attack("F"), EndTurn()],
        commit=[1],
        force_moves=[ForceMove((2, 2))],
        avoids=[Avoid()],
        block_answers=[Blocks(0, 0)],
        off_turn=[Pass()],
    )
    f2 = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"D": 2})],
        block_answers=[Blocks(2, 0)],  # stop damage so hold stays intact!
        oas=[OATake("main", 1)],
        off_turn=[Pass()],
    )
    b2 = Battle(
        RULES,
        [
            Entrant("F", "blue", derive(foe_b, RULES), f2, "main", (4, 2)),
            Entrant("D", "red", derive(duelist_b, RULES), d2, "rapier", (3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:D": [1], "attack:F": [4]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res2 = b2.run()
    assert len(_of(d2, AvoidOA)) == 1  # Target F provoked because it held D!
    assert any(isinstance(e, OpportunityDeclared) and e.attacker == "F" for e in res2.log)


# --- Off-Balance (Rogue T2) ----------------------------------------------------------


def test_off_balance_disables_ready_oa_keeps_held_oa_and_expires_after_next_turn() -> None:
    rogue_b = Build(
        "ob_rogue",
        10,
        Attributes(STR=1, AGI=1, FIN=1, CUN=2),
        (("main", Loadout(armor="light", weapon="rapier", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "off_balance"),
    )
    validate(rogue_b, RULES, TABLE)
    ally_b = Build(
        "ally",
        1,
        Attributes(STR=1, AGI=1, FIN=1, CUN=1),
        (("main", Loadout(armor="none", weapon="shortbow", grip="two")),),
    )
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )

    # Round 1 turn order: R (init 12) -> A (init 7) -> F (init 2).
    # R attacks F; F makes a grazing block -> F becomes Off-Balance (2 turn-ends: end of R's
    # turn decrements to 1; persists through A's entire turn; clears at end of A's turn!).
    # On A's turn: A shoots F point-blank (no OA: OpportunityUnavailable "off_balance") and
    # walks away from F (no AvoidOA, no OA!).
    r_agent = Listed(
        turns=[Attack("F"), EndTurn()],
        commit=[1],
        off_turn=[Pass()],
    )
    a_agent = Listed(
        turns=[Shoot("F"), Move(((3, 4),)), EndTurn()],
        aims=[0],
        off_turn=[Pass()],
    )
    f_agent = Listed(
        turns=[EndTurn()],
        block_answers=[Blocks(0, 1), Blocks(0, 0)],  # graze R's melee, no-block A's shot
        dives=[Pass()],
        off_turn=[Pass()],
    )
    b = Battle(
        RULES,
        [
            Entrant("R", "red", derive(rogue_b, RULES), r_agent, "main", (2, 2)),
            Entrant("A", "red", derive(ally_b, RULES), a_agent, "main", (3, 3)),
            Entrant("F", "blue", derive(foe_b, RULES), f_agent, "main", (3, 2)),
        ],
        Dice({"initiative": [10, 10, 6, 6, 1, 1], "attack:R": [4], "attack:A": [2, 3]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res = b.run()
    assert any(isinstance(e, AbilityUsed) and e.ability == "off_balance" for e in res.log)
    # On A's turn, A saw F as off_balance, shot without taking an OA, and moved without AvoidOA!
    a_tc = _of(a_agent, TurnCommand)[0]
    assert isinstance(a_tc, TurnCommand)
    assert a_tc.observation.view("F").off_balance
    assert any(
        isinstance(e, OpportunityUnavailable) and e.attacker == "F" and e.reason == "off_balance"
        for e in res.log
    )
    assert not _of(a_agent, AvoidOA)
    assert not any(isinstance(e, OpportunityDeclared) and e.attacker == "F" for e in res.log)
    # At end of A's turn, Off-Balance cleared! So on F's turn (and Round 2) off_balance is False.
    f_tc = _of(f_agent, TurnCommand)[0]
    assert isinstance(f_tc, TurnCommand)
    assert not f_tc.observation.me.off_balance

    # Held stamina STILL permits OAs while Off-Balance (paid strictly from held stamina)!
    # Give F medium armor so the grazing block's 1 leaked damage is absorbed by armor (0 HP
    # lost -> hold stays intact while F becomes Off-Balance!).
    foe_armored = Build(
        "foe_arm",
        10,
        Attributes(STR=3, AGI=1, FIN=1, CUN=0),
        (("main", Loadout(armor="heavy", weapon="longsword", grip="one")),),
    )
    f_hold = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"R": 2})],  # hold 2 on R -> pays 1-step longsword OA purely from hold
        block_answers=[Blocks(0, 1)],  # graze R's attack -> F becomes Off-Balance, 0 injury
        oas=[OATake("main", 1)],
        off_turn=[Pass()],
    )
    r_hold = Listed(
        turns=[Attack("F"), Move(((1, 2),)), EndTurn()],
        commit=[1],
        avoids=[Avoid()],
        block_answers=[Blocks(0, 0)],
        off_turn=[Pass()],
    )
    b2 = Battle(
        RULES,
        [
            Entrant("F", "blue", derive(foe_armored, RULES), f_hold, "main", (3, 2)),
            Entrant("R", "red", derive(rogue_b, RULES), r_hold, "main", (2, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:R": [1], "attack:F": [4]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    res2 = b2.run()
    assert any(isinstance(e, AbilityUsed) and e.ability == "off_balance" for e in res2.log)
    assert any(isinstance(e, OpportunityDeclared) and e.attacker == "F" for e in res2.log)


# --- Slip Away (Rogue T2) & Clean Escape (Rogue T3) ----------------------------------


def test_slip_away_and_clean_escape_melee_and_ranged_dives() -> None:
    # Clean Escape requires Slip Away.
    bad_ce = Build(
        "bad_ce",
        30,
        Attributes(AGI=2, FIN=2, CUN=4),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "clean_escape"),
    )
    with pytest.raises(ConfigError, match="Slip Away"):
        validate(bad_ce, RULES, TABLE)

    # Slip Away needs Cunning 2; Clean Escape needs Cunning 4.
    no_cun = Build(
        "no_cun",
        10,
        Attributes(AGI=2, FIN=2, CUN=1),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "slip_away"),
    )
    with pytest.raises(ConfigError, match="Slip Away requires CUN 2"):
        validate(no_cun, RULES, TABLE)
    cun3 = Build(
        "cun3",
        30,
        Attributes(AGI=2, FIN=2, CUN=3),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "slip_away", "clean_escape"),
    )
    with pytest.raises(ConfigError, match="Clean Escape requires CUN 4"):
        validate(cun3, RULES, TABLE)

    ce_rogue = Build(
        "ce_rogue",
        30,
        Attributes(AGI=2, FIN=2, CUN=4),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "duck_and_roll", "slip_away", "clean_escape"),
    )
    validate(ce_rogue, RULES, TABLE)
    sa_rogue = Build(
        "sa_rogue",
        11,
        Attributes(AGI=2, FIN=2, CUN=2),
        (("main", Loadout(armor="light", weapon="dagger", grip="one")),),
        cores=("rogue",),
        abilities=("quick_hands", "slip_away"),
    )
    validate(sa_rogue, RULES, TABLE)
    fighter_b = Build(
        "fighter",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    archer_b = Build(
        "archer",
        1,
        Attributes(STR=1, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="shortbow", grip="two")),),
    )

    # 1) Slip Away (+1 MD) vs Clean Escape (+2 MD) on non-OA melee attack, no OA from attacker.
    for build, expected_bonus in ((sa_rogue, 1), (ce_rogue, 2)):
        prof = derive(build, RULES, TABLE)
        base_md = prof.main.melee_defense
        r_ag = Listed(
            dives=[Move(((4, 2),))],  # move from (3, 2) out of F(2, 2)'s reach 1
            block_answers=[Blocks(1, 0)],
            turns=[EndTurn()],
            off_turn=[Pass()],
        )
        f_ag = Listed(
            turns=[Attack("R"), EndTurn()],
            commit=[1],
            off_turn=[Pass()],
        )
        b = Battle(
            RULES,
            [
                Entrant("F", "red", derive(fighter_b, RULES), f_ag, "main", (2, 2)),
                Entrant("R", "blue", prof, r_ag, "main", (3, 2)),
            ],
            Dice({"initiative": [10, 10, 1, 1], "attack:F": [5]}),
            round_cap=1,
            seed=0,
            check=True,
            field=OPEN,
        )
        b.run()
        (dv,) = _of(r_ag, DiveRequest)
        assert isinstance(dv, DiveRequest)
        assert dv.melee_dive_bonus == expected_bonus
        assert (4, 2) in dv.moves.destinations
        assert (2, 3) not in dv.moves.destinations  # still in F's reach!
        assert not _of(r_ag, AvoidOA)  # no OA from attacker F!
        (blk,) = _of(r_ag, BlocksRequest)
        assert isinstance(blk, BlocksRequest)
        assert blk.defense == base_md + expected_bonus

    # 2) Clean Escape ranged dive gives +2 RD (and does not stack with Prone's +1 RD).
    ce_prof = derive(ce_rogue, RULES, TABLE)
    base_rd = ce_prof.main.ranged_defense
    r_rng = Listed(
        dives=[DropProne()],  # dive prone in place: counts as dive (+2 RD), not +3 RD!
        block_answers=[Blocks(1, 0)],
        turns=[EndTurn()],
        off_turn=[Pass()],
    )
    a_rng = Listed(turns=[Shoot("R"), EndTurn()], aims=[0], off_turn=[Pass()])
    b_rng = Battle(
        RULES,
        [
            Entrant("A", "red", derive(archer_b, RULES), a_rng, "main", (1, 2)),
            Entrant("R", "blue", ce_prof, r_rng, "main", (5, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:A": [3, 3]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    b_rng.run()
    (blk_rng,) = _of(r_rng, BlocksRequest)
    assert isinstance(blk_rng, BlocksRequest)
    assert blk_rng.cover == 1  # Duck and Roll upgrades 0 -> 1 (half cover, +1 RD)
    # Clean Escape (+2 RD, max(2, 1 prone) = 2) + Duck and Roll (+1 RD half cover) = +3 RD!
    assert blk_rng.defense == base_rd + 2 + 1


# --- Trained Guard (Monk T3, INT 3 or WIL 3) -----------------------------------------


def test_trained_guard_attr_prereq_and_three_poised_guard_blocks() -> None:
    def _monk(intel: int, wil: int) -> Build:
        return Build(
            "monk",
            15,
            Attributes(AGI=2, FIN=1, INT=intel, WIL=wil),
            (("main", Loadout(armor="none", weapon="dagger", grip="one")),),
            cores=("monk",),
            abilities=("ready_poise", "release_the_breath", "trained_guard"),
            budget="check",
        )

    # Fails if neither INT >= 3 nor WIL >= 3.
    with pytest.raises(ConfigError, match="INT 3 or WIL 3"):
        validate(_monk(2, 2), RULES, TABLE)
    # Passes with INT 3 or WIL 3.
    validate(_monk(3, 0), RULES, TABLE)
    validate(_monk(0, 3), RULES, TABLE)

    # In battle: Monk with Trained Guard and 3 held stamina on F can buy poised_guard_3!
    monk_prof = derive(_monk(0, 3), RULES, TABLE)
    foe_b = Build(
        "foe",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    m_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"F": 3})],
        uses=[UseAbility("poised_guard_3")],
        block_answers=[Blocks(3, 0)],
        off_turn=[Pass()],
    )
    f_agent = Listed(
        turns=[Attack("M"), EndTurn()],
        commit=[2],
        off_turn=[Pass()],
    )
    b = Battle(
        RULES,
        [
            Entrant("M", "red", monk_prof, m_agent, "main", (2, 2)),
            Entrant("F", "blue", derive(foe_b, RULES), f_agent, "main", (3, 2)),
        ],
        Dice({"initiative": [10, 10, 1, 1], "attack:F": [5, 5]}),
        round_cap=1,
        seed=0,
        check=True,
        field=OPEN,
    )
    b.run()
    (ab_req,) = _of(m_agent, AbilityRequest)
    assert isinstance(ab_req, AbilityRequest)
    names = [o.name for o in ab_req.options]
    assert "poised_guard_3" in names
    (blk,) = _of(m_agent, BlocksRequest)
    assert isinstance(blk, BlocksRequest)
    assert blk.free_perfect == 3
