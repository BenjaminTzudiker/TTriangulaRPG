"""Golden tests for packet 0.13.0:
- Direct-HP dying (`dying` variant `direct_hp`, replacing System Shock):
  - At 0 HP: incapacitated, not dying.
  - Below 0 HP: dying (no Shock counter) until stabilized or dead at -Max HP.
  - Start-of-turn dying roll: 2d12 + STR (not Will); < 10 + (-HP) loses 1 HP (can kill at -Max HP),
    10..16 + (-HP) no change, >= 17 + (-HP) stabilizes immediately.
  - Damaged while stabilized below 0 HP re-enters dying (or kills at -Max HP).
  - Helping the Dying (base-5 action, within 1 sq): 2d12 + INT >= 12 + (-HP) stabilizes immediately.
- Conditions (Incapacitated, Dying, Prone):
  - Incapacitated max stamina floors HP term at 0, active holds end, no recovery/actions/threat.
  - Prone (`movement.prone_enabled = true`): +1 stamina on attacks, OAs (counting toward OA cap),
    shots, aim steps, blocks (perfect, grazing), and Poised Guard; +1 Ranged Defense (not Melee
    Defense); 2 movement squares per crawled grid square; 2 movement squares (not doubled) to
    stand up on turn or off-turn (combining 2 dashes for AGI 0); dropping prone free on your turn
    and requiring a dash off-turn (during a dash move or 1 dash in place).
  - Dive-prone ranged reactions (`ranged.reaction_dive_prone = true`): spend 1 dash to drop prone
    in place (or drop prone during a dive move); it counts as the dive, and Prone's +1 RD doesn't
    stack with the dive's +1 against that shot (`ranged.prone_dive_stack = false`).
- Backward compatibility of `v0.12.4` (`SystemShock`, `prone_enabled=False`,
  `reaction_dive_prone=False`).
"""

import dataclasses

import pytest

from stamina_engine.agents.decisions import (
    AbilityRequest,
    Attack,
    Avoid,
    BlocksRequest,
    DropProne,
    EndTurn,
    HelpDying,
    Holds,
    Move,
    OATake,
    Pass,
    Shoot,
    StandUp,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    Dived,
    DyingHelped,
    HoldSpent,
    OpportunityDeclared,
    ProneChanged,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout, load_build
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.state import Status
from stamina_engine.rules.components.dying import DyingState
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, RuleSet, preset

RULES = preset("v0.13.0")
RULES_12_4 = preset("v0.12.4")
OPEN = parse_map("\n".join(["." * 10] * 10))


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([6] * 40))


def test_v0_13_0_settings_and_backward_compat() -> None:
    assert BASELINE == "v0.13.4"
    assert equipment_for(RULES) == "v0_12_2"
    assert RULES.dying.variant == "direct_hp"
    assert not RULES.dying.uses_shock()
    assert RULES.movement.allows_prone()
    assert RULES.ranged.allows_dive_prone()

    assert RULES_12_4.dying.variant == "system_shock"
    assert RULES_12_4.dying.uses_shock()
    assert not RULES_12_4.movement.allows_prone()
    assert not RULES_12_4.ranged.allows_dive_prone()


def test_direct_hp_dying_transitions_and_help() -> None:
    d = RULES.dying
    assert d.roll_bonus(strength=3, will=5) == 3  # 2d12 + STR (not WIL)

    # At 0 HP: incapacitated, NOT dying.
    at_zero = d.take_damage(DyingState(hp=4), 4, hp_max=12)
    assert at_zero.hp == 0 and at_zero.incapacitated and not at_zero.in_shock and not at_zero.dead

    # Below 0 HP: dying (in_shock=True, shock=0).
    s = d.take_damage(DyingState(hp=3), 5, hp_max=12)
    assert s == DyingState(hp=-2, shock=0, in_shock=True, dead=False)

    # Low roll (< 10 + 2 = 12): loses 1 HP (-2 -> -3).
    s = d.dying_roll(s, total=11, hp_max=12)
    assert s == DyingState(hp=-3, shock=0, in_shock=True, dead=False)

    # Middle band (10 + 3 = 13 .. 16 + 3 = 19): no change.
    assert d.dying_roll(s, total=13, hp_max=12) == s
    assert d.dying_roll(s, total=19, hp_max=12) == s

    # High roll (>= 17 + 3 = 20): stabilizes immediately.
    stab = d.dying_roll(s, total=20, hp_max=12)
    assert stab == DyingState(hp=-3, shock=0, in_shock=False, dead=False)
    assert d.dying_roll(stab, total=2, hp_max=12) == stab  # stabilized stops rolling

    # Damaged while stabilized below 0 HP: re-enters dying.
    again = d.take_damage(stab, 2, hp_max=12)
    assert again == DyingState(hp=-5, shock=0, in_shock=True, dead=False)

    # Death scales with -hp_max: at -11 HP with hp_max=12 still alive; bleeding 1 kills at -12.
    near = DyingState(hp=-11, shock=0, in_shock=True, dead=False)
    dead = d.dying_roll(near, total=5, hp_max=12)
    assert dead.hp == -12 and dead.dead and not dead.in_shock
    # With hp_max=10, -10 HP kills immediately.
    assert d.take_damage(DyingState(hp=2), 12, hp_max=10).dead
    assert not d.take_damage(DyingState(hp=2), 12, hp_max=12).dead

    # Helping the Dying: 2d12 + INT >= 12 + (-HP) stabilizes in one roll.
    fail_state, ok_fail = d.tend(again, total=16, hp_max=12)  # needs 12 + 5 = 17
    assert not ok_fail and fail_state.in_shock
    ok_state, ok_pass = d.tend(again, total=17, hp_max=12)
    assert ok_pass and not ok_state.in_shock and ok_state.hp == -5


def test_direct_hp_dying_and_help_in_battle() -> None:
    # A (STR 2, hp_max 12) is dropped to -3 HP; ally H (INT 2) tends A with HelpDying.
    # Also checks incapacitated max_stamina floors HP term at 0 (4 at L1).
    hero_p = derive(load_build("l1_sample"), RULES)
    helper_p = derive(
        Build(
            name="medic",
            level=1,
            attributes=Attributes(INT=2, STR=1, AGI=1),
            loadouts=(("main", Loadout(armor="none")),),
        ),
        RULES,
    )
    foe_p = derive(load_build("l1_sample"), RULES)
    b = Battle(
        RULES,
        [
            Entrant(
                "H", "red", helper_p, Listed(turns=[HelpDying("A"), EndTurn()]), "main", (2, 2)
            ),
            Entrant("A", "red", hero_p, Listed(), "main", (3, 2)),
            Entrant("F", "blue", foe_p, Listed(turns=[EndTurn()]), "main", (8, 8)),
        ],
        Dice({"initiative": [12, 12, 6, 6, 1, 1], "dying": [7, 6]}),  # 13 + INT(2) = 15 >= 12+3
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    from stamina_engine.engine.timeline import place_everyone, take_turn

    place_everyone(b)
    b.ops.set_order(("H", "A", "F"))
    b.ops.set_round(1)
    a = b.state.get("A")
    b.ops.injure(a, 15)  # 12 -> -3 HP, dying
    assert a.hp == -3 and a.dying.in_shock and a.status is Status.INCAPACITATED
    assert b.ops.max_stamina(a) == 4  # HP term floors at 0
    take_turn(b, b.state.get("H"))
    helped = [e for e in b.log if isinstance(e, DyingHelped)]
    assert len(helped) == 1 and helped[0].succeeded
    assert not b.state.get("A").dying.in_shock
    assert b.state.get("A").hp == -3 and b.state.get("A").status is Status.INCAPACITATED


def test_prone_attack_oa_block_and_poised_guard_surcharges() -> None:
    # 1. Prone melee attack (+1/step), blocks (+1/block: perfect 2,3..., grazing 2), and
    #    Poised Guard (+1 held/block -> unarmored prone costs 2 held instead of 1).
    monk_p = derive(load_build("l1_monk_unarmored"), RULES)
    foe_p = derive(load_build("l1_sample"), RULES)
    # Monk drops prone free, holds 3 on Foe (enough for 1 prone Poised Guard at cost 2,
    # NOT 2 blocks at cost 4). Foe attacks for 1 step (cost 2 + 1 prone = 3, damage 9).
    # Monk uses poised_guard_1 (spends 2 held) + 1 normal perfect block (costs 2 ready while prone).
    monk_agent = Listed(
        turns=[DropProne(), EndTurn()],
        hold_answers=[Holds({"F": 3})],
        uses=[UseAbility("poised_guard_1")],
        block_answers=[Blocks(perfect=2, grazing=0)],
    )
    foe_agent = Listed(
        turns=[DropProne(), Attack("M"), EndTurn()],
        commit=[1],
        off_turn=[Pass()],
    )
    b = Battle(
        RULES,
        [Entrant("M", "red", monk_p, monk_agent), Entrant("F", "blue", foe_p, foe_agent)],
        Dice({"initiative": [12, 12, 1, 1], "attack:F": [4]}),
        seed=0,
        round_cap=1,
        check=True,
    )
    res = b.run()
    # Both dropped prone:
    assert [e for e in res.log if isinstance(e, ProneChanged)] == [
        ProneChanged("M", True),
        ProneChanged("F", True),
    ]
    # Foe attacked while prone with base-2 longsword: 1st step cost 2 + 1 (prone) = 3!
    foe_atk_spend = [
        e for e in res.log if isinstance(e, Spent) and e.who == "F" and e.category == "attack"
    ]
    assert len(foe_atk_spend) == 1 and foe_atk_spend[0].amount == 3
    # Monk Poised Guard while prone cost 2 held (so only poised_guard_1 offered with 3 held).
    pg_reqs = [
        r
        for r in monk_agent.requests
        if isinstance(r, AbilityRequest) and r.window == "before_blocks"
    ]
    assert len(pg_reqs) == 1 and [o.name for o in pg_reqs[0].options] == ["poised_guard_1"]
    spent_hold = [e for e in res.log if isinstance(e, HoldSpent) and e.who == "M"]
    assert len(spent_hold) == 1 and spent_hold[0].tokens == 2
    # Monk's 1 extra perfect block while prone cost 2 ready stamina (1 + 1 prone), not 1!
    blk_spend = [
        e for e in res.log if isinstance(e, Spent) and e.who == "M" and e.category == "block"
    ]
    assert len(blk_spend) == 1 and blk_spend[0].amount == 2

    # 2. Prone OA +1 counts toward OA cap:
    # FIN 1 (cap 2) with 1H longsword + shield (base 2, no free hand): while prone,
    # base 2 + 1 = 3 > 2, so it CANNOT make an OA without a hold!
    # FIN 1 (cap 2) with dagger (base 1): while prone, base 1 + 1 = 2 <= 2 -> CAN make 1 step!
    dagger_p = derive(load_build("l1_caster_dagger"), RULES)
    sword_p = derive(load_build("l1_sample"), RULES)
    mover_p = derive(load_build("l1_sample"), RULES)
    b_oa = Battle(
        RULES,
        [
            Entrant(
                "S",
                "red",
                sword_p,
                Listed(turns=[DropProne(), EndTurn()], oas=[OATake("main", 1)]),
                "main",
                (2, 2),
            ),
            Entrant(
                "D",
                "red",
                dagger_p,
                Listed(turns=[DropProne(), EndTurn()], oas=[OATake("main", 1)]),
                "main",
                (4, 2),
            ),
            Entrant(
                "M",
                "blue",
                mover_p,
                Listed(
                    turns=[Move(((3, 3),)), EndTurn()],
                    avoids=[Avoid()],
                    block_answers=[Blocks()],
                ),
                "main",
                (3, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 10, 10, 1, 1], "attack:D": [2]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res_oa = b_oa.run()
    oas = [e for e in res_oa.log if isinstance(e, OpportunityDeclared)]
    # Only D (dagger, cost 1 + 1 = 2 <= cap 2) could make an OA; S (2 + 1 = 3 > 2) could not!
    assert len(oas) == 1 and oas[0].attacker == "D" and oas[0].steps == 1
    oa_spend = [
        e
        for e in res_oa.log
        if isinstance(e, Spent) and e.who == "D" and e.category == "opportunity"
    ]
    assert len(oa_spend) == 1 and oa_spend[0].amount == 2


def test_prone_crawling_and_standing_up_including_agi0_off_turn() -> None:
    # AGI 0 (5 free move, 1 sq/dash) unarmored fighter:
    # - On turn: drops prone, crawls 3 squares -> uses 6 movement sq = 5 free + 1 dash (1 stam).
    # - Off-turn in dash phase: stands up (needs 2 movement sq -> 2 dashes = 1 + 2 = 3 stam!).
    agi0_p = derive(
        Build(
            name="slow_fighter",
            level=1,
            attributes=Attributes(STR=2, FIN=1),
            loadouts=(("main", Loadout(weapon="longsword", grip="one", armor="none")),),
        ),
        RULES,
    )
    foe_p = derive(load_build("l1_sample"), RULES)
    slow_agent = Listed(
        turns=[DropProne(), Move(((3, 2), (4, 2), (5, 2))), EndTurn()],
        off_turn=[Pass(), StandUp(), Pass(), Pass()],  # opening pass, then stand up after own turn
    )
    foe_agent = Listed(turns=[EndTurn()], off_turn=[Pass(), Pass(), Pass()])
    b = Battle(
        RULES,
        [
            Entrant("S", "red", agi0_p, slow_agent, "main", (2, 2)),
            Entrant("F", "blue", foe_p, foe_agent, "main", (9, 9)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res = b.run()
    # Crawling 3 squares while prone cost 6 movement squares = 5 free + 1 dash (1 stamina).
    on_turn_dash = [
        e for e in res.log if isinstance(e, Spent) and e.who == "S" and e.category == "extra_move"
    ]
    assert len(on_turn_dash) == 1 and on_turn_dash[0].amount == 1
    # Standing up off-turn at AGI 0 combined 2 dashes (cost 1 + 2 = 3 stamina).
    off_turn_dashes = [
        e
        for e in res.log
        if isinstance(e, Spent) and e.who == "S" and e.category == "off_turn_move"
    ]
    assert [e.amount for e in off_turn_dashes] == [1, 2]
    assert not b.state.get("S").prone
    assert b.state.get("S").pos == (5, 2)


@pytest.mark.parametrize(
    ("rules", "expected_defense"),
    [
        # v0.13.0: the dive's +1 and Prone's +1 don't stack -> RD 1 + 1 = 2.
        (RULES, 2),
        # Stacking reading (ranged.prone_dive_stack = true) -> RD 1 + 1 + 1 = 3.
        (
            RULES.with_(ranged=dataclasses.replace(RULES.ranged, prone_dive_stack=True)),
            3,
        ),
    ],
)
def test_dive_prone_in_place_counts_as_dive(rules: RuleSet, expected_defense: int) -> None:
    # Archer (longbow, 4 base) shoots unarmored target (RD 1: base 1, AGI 0) 6 squares away.
    # Target spends 1 dash (1 stamina) to dive prone in place (DropProne): that counts as a
    # dive (+1 RD); Prone's +1 RD adds to it only under the stacking reading.
    # -> blocks with +1 prone surcharge (1 perfect block = 2 stamina).
    # Also verify prone shooter pays +1 on shot AND +1 on aim step!
    archer_p = derive(load_build("l1_archer"), rules)
    target_p = derive(
        Build(
            name="target_rd1",
            level=1,
            attributes=Attributes(STR=2, FIN=1),
            loadouts=(("main", Loadout(weapon="longsword", grip="one", armor="none")),),
        ),
        rules,
    )
    target_agent = Listed(
        turns=[EndTurn()],
        dives=[DropProne()],
        block_answers=[Blocks(perfect=1, grazing=0)],
        off_turn=[Pass(), Pass(), Pass()],
    )
    archer_agent = Listed(
        turns=[DropProne(), Shoot("T"), EndTurn()],
        aims=[1],  # 1 aim step while prone: shot = 4+1=5, aim = 1+1(esc)+1(prone)=3 -> total 8
        off_turn=[Pass(), Pass(), Pass()],
    )
    b = Battle(
        rules,
        [
            Entrant("A", "red", archer_p, archer_agent, "bow", (1, 2)),
            Entrant("T", "blue", target_p, target_agent, "main", (7, 2)),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [4, 3, 2]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res = b.run()
    # Prone archer paid 5 (shot 4+1) + 3 (aim 1+1esc+1prone) = 8 stamina.
    shot_spend = [
        e for e in res.log if isinstance(e, Spent) and e.who == "A" and e.category == "shot"
    ]
    assert len(shot_spend) == 1 and shot_spend[0].parts == (5, 3) and shot_spend[0].amount == 8
    # Target dived prone in place: paid 1 dash (1 stamina), became prone, emitted Dived.
    assert any(isinstance(e, Dived) and e.target == "T" for e in res.log)
    assert b.state.get("T").prone
    dive_spend = [
        e
        for e in res.log
        if isinstance(e, Spent) and e.who == "T" and e.category == "off_turn_move"
    ]
    assert len(dive_spend) == 1 and dive_spend[0].amount == 1
    # BlocksRequest defense: 1 (base) + 1 (dive), + 1 (prone) only if they stack; block_extra 1.
    blk_reqs = [r for r in target_agent.requests if isinstance(r, BlocksRequest)]
    assert len(blk_reqs) == 1
    assert blk_reqs[0].defense == expected_defense and blk_reqs[0].block_extra == 1
    blk_spend = [
        e for e in res.log if isinstance(e, Spent) and e.who == "T" and e.category == "block"
    ]
    assert len(blk_spend) == 1 and blk_spend[0].amount == 2  # 1st perfect block while prone costs 2


def test_off_turn_drop_prone_requires_dash_and_skipped_when_unaffordable() -> None:
    # Off-turn in a dash phase:
    # - A (unarmored, 1-stamina dash) spends 1 dash in place (DropProne) -> pays 1 stamina
    #   (off_turn_move), escalates by 1, and becomes prone.
    # - B (medium armor, 2-stamina dash) dashes 1 square with drop_prone=True -> pays only the
    #   2-stamina dash (no extra cost for dropping prone) and becomes prone.
    # - C (0 stamina, cannot afford a dash) is NOT offered OffTurnMove to drop prone.
    from stamina_engine.agents.decisions import OffTurnMove

    light_p = derive(load_build("l1_monk_unarmored"), RULES)
    med_p = derive(load_build("l1_sample"), RULES)
    agent_a = Listed(turns=[EndTurn()], off_turn=[DropProne(), Pass(), Pass()])
    agent_b = Listed(
        turns=[EndTurn()], off_turn=[Move(((7, 2),), drop_prone=True), Pass(), Pass()]
    )
    b = Battle(
        RULES,
        [
            Entrant("A", "red", light_p, agent_a, "main", (2, 2)),
            Entrant("B", "blue", med_p, agent_b, "main", (8, 2)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res = b.run()
    # A paid 1 stamina for 1-dash in-place drop prone and became prone at (2, 2).
    a_off = [
        e
        for e in res.log
        if isinstance(e, Spent) and e.who == "A" and e.category == "off_turn_move"
    ]
    assert [e.amount for e in a_off] == [1]
    assert b.state.get("A").prone and b.state.get("A").pos == (2, 2)
    a_reqs = [r for r in agent_a.requests if isinstance(r, OffTurnMove)]
    assert a_reqs[0].can_drop_prone and a_reqs[0].drop_prone_cost == 1
    # B paid only its medium-armor 2-stamina dash to move and drop prone at (7, 2).
    b_off = [
        e
        for e in res.log
        if isinstance(e, Spent) and e.who == "B" and e.category == "off_turn_move"
    ]
    assert [e.amount for e in b_off] == [2]
    assert b.state.get("B").prone and b.state.get("B").pos == (7, 2)

    # At 0 stamina, a standing creature cannot dash, so off-turn window doesn't offer drop prone.
    zero_agent = Listed(turns=[EndTurn()], off_turn=[Pass()])
    foe_agent = Listed(turns=[EndTurn()], off_turn=[Pass()])
    b0 = Battle(
        RULES,
        [
            Entrant("Z", "red", light_p, zero_agent, "main", (2, 2)),
            Entrant("F", "blue", med_p, foe_agent, "main", (8, 2)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    from stamina_engine.engine.procedures.off_turn import off_turn_window
    from stamina_engine.engine.timeline import place_everyone
    from stamina_engine.rules.pricing import Quote

    place_everyone(b0)
    b0.ops.set_order(("Z", "F"))
    b0.ops.set_round(1)
    z = b0.state.get("Z")
    b0.ops.spend(z, Quote((z.stamina,)), "test_drain")
    assert z.stamina == 0
    off_turn_window(b0, None)
    assert not any(isinstance(r, OffTurnMove) for r in zero_agent.requests)
