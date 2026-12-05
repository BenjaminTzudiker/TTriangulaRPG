"""Golden tests for Packet 0.13.3:
- Held vs ready stamina spend choice on opportunity attacks (`opportunity.hold_spend_order`)
- Explicit OA outcome events: OpportunityDeclared, OpportunityDeclined, OpportunityUnavailable
"""

import pytest

from stamina_engine.agents.decisions import (
    Attack,
    Avoid,
    Draw,
    EndTurn,
    Holds,
    Move,
    OATake,
    Pass,
    Shoot,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import ConfigError, RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AbilityUsed,
    AttackResolved,
    Drew,
    HoldSet,
    HoldSpent,
    OpportunityDeclared,
    OpportunityDeclined,
    OpportunityProvoked,
    OpportunityUnavailable,
    Recovered,
    RecoverySkipped,
    Spent,
    WeaponThrown,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, preset

OPEN = parse_map(
    "\n".join(
        [
            "#######",
            "#.....#",
            "#.....#",
            "#.....#",
            "#######",
        ]
    ),
    name="oa_choice_room",
)


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}
        self.default = ScriptedDice([3] * 100)

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.get(name, self.default)


def _fighter(
    weapon: str | None = "longsword", grip: str = "one", fin: int = 1, str_: int = 1
) -> Build:
    return Build(
        "f",
        1,
        Attributes(STR=str_, AGI=1, FIN=fin, INT=0, WIL=0, CUN=0),
        loadouts=(("main", Loadout(armor="light", weapon=weapon, grip=grip)),),
    )


def _archer() -> Build:
    return Build(
        "arch",
        1,
        Attributes(STR=0, AGI=2, FIN=1, INT=0, WIL=0, CUN=1),
        loadouts=(("main", Loadout(armor="light", weapon="shortbow", grip="two")),),
    )


def test_v0_13_3_is_baseline_with_hold_spend_choice() -> None:
    assert BASELINE == "v0.13.3"
    v132 = preset("v0.13.2")
    v133 = preset("v0.13.3")
    assert not v132.opportunity.allows_hold_spend_choice()
    assert v133.opportunity.allows_hold_spend_choice()
    assert v133.digest() != v132.digest()


def test_point_blank_oa_can_spend_ready_stamina_to_preserve_hold() -> None:
    """Under v0.13.3, Fighter holds 4 stamina on an adjacent archer; when the archer declares
    a point-blank shot, Fighter makes a 1-step longsword OA (cost 2, base cap 2) with
    use_held=0, paying 2 ready stamina and preserving all 4 held stamina."""
    rules = preset("v0.13.3")
    dice = Dice({"initiative": [10, 10, 1, 1]})
    f_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"A": 4})],
        oas=[OATake("main", 1, use_held=0)],
        block_answers=[Blocks(3, 0)],  # stop A's shot so injury doesn't break the hold
        off_turn=[Pass()],
    )
    a_agent = Listed(
        turns=[Shoot("F"), EndTurn()],
        aims=[0],
        block_answers=[Blocks(0, 0)],
        off_turn=[Pass()],
    )
    b = Battle(
        rules,
        [
            Entrant("F", "red", derive(_fighter("longsword", fin=1), rules), f_agent, pos=(2, 2)),
            Entrant("A", "blue", derive(_archer(), rules), a_agent, pos=(3, 2)),
        ],
        dice,
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    )
    res = b.run()
    assert any(isinstance(e, HoldSet) and e.who == "F" and e.tokens == 4 for e in res.log)
    assert any(
        isinstance(e, OpportunityDeclared) and e.attacker == "F" and e.steps == 1 for e in res.log
    )
    assert not any(isinstance(e, HoldSpent) and e.who == "F" for e in res.log)
    assert any(
        isinstance(e, Spent) and e.who == "F" and e.category == "opportunity" and e.amount == 2
        for e in res.log
    )
    # Hold on A stays intact at 4 (point-blank OA didn't spend or end it)!
    assert res.state.get("F").holds.get("A", 0) == 4


def test_oa_partial_hold_split_and_default_held_first() -> None:
    """With 4 held stamina and base cap 2, a 2-step longsword OA (cost 5) can split 3 held +
    2 ready (or default to 4 held + 1 ready when use_held=None)."""
    rules = preset("v0.13.3")

    def run_split(use_held: int | None) -> tuple[int, list[HoldSpent], list[Spent]]:
        dice = Dice({"initiative": [10, 10, 1, 1]})
        f_agent = Listed(
            turns=[EndTurn()],
            hold_answers=[Holds({"A": 4})],
            oas=[OATake("main", 2, use_held=use_held)],
            block_answers=[Blocks(3, 0)],
            off_turn=[Pass()],
        )
        a_agent = Listed(
            turns=[Shoot("F"), EndTurn()],
            aims=[0],
            block_answers=[Blocks(0, 0)],
            off_turn=[Pass()],
        )
        res = Battle(
            rules,
            [
                Entrant(
                    "F", "red", derive(_fighter("longsword", fin=1), rules), f_agent, pos=(2, 2)
                ),
                Entrant("A", "blue", derive(_archer(), rules), a_agent, pos=(3, 2)),
            ],
            dice,
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()
        hs = [e for e in res.log if isinstance(e, HoldSpent) and e.who == "F"]
        sp = [
            e
            for e in res.log
            if isinstance(e, Spent) and e.who == "F" and e.category == "opportunity"
        ]
        return res.state.get("F").holds.get("A", 0), hs, sp

    rem_def, hs_def, sp_def = run_split(None)
    assert rem_def == 0
    assert hs_def[0].tokens == 4
    assert sp_def[0].amount == 1

    rem_split, hs_split, sp_split = run_split(3)
    assert rem_split == 1
    assert hs_split[0].tokens == 3
    assert sp_split[0].amount == 2


def test_oa_hold_spend_choice_validation_rules() -> None:
    """Broker rejects: (a) choosing ready stamina under v0.13.2, (b) exceeding base ready cap
    under v0.13.3, and (c) spending ready stamina on a held-only unarmed OA."""
    # (a) v0.13.2 forbids use_held < min(tokens, quote.total)
    v132 = preset("v0.13.2")
    with pytest.raises(RulesError, match="held stamina first"):
        Battle(
            v132,
            [
                Entrant(
                    "F",
                    "red",
                    derive(_fighter("longsword", fin=1), v132),
                    Listed(
                        turns=[EndTurn()],
                        hold_answers=[Holds({"A": 4})],
                        oas=[OATake("main", 1, use_held=0)],
                        off_turn=[Pass()],
                    ),
                    pos=(2, 2),
                ),
                Entrant(
                    "A",
                    "blue",
                    derive(_archer(), v132),
                    Listed(turns=[Shoot("F"), EndTurn()], off_turn=[Pass()]),
                    pos=(3, 2),
                ),
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()

    # (b) v0.13.3 rejects ready_spent > base ready_cap (2-step longsword = 5, cap 2, use_held 2)
    v133 = preset("v0.13.3")
    with pytest.raises(RulesError, match="base OA cap"):
        Battle(
            v133,
            [
                Entrant(
                    "F",
                    "red",
                    derive(_fighter("longsword", fin=1), v133),
                    Listed(
                        turns=[EndTurn()],
                        hold_answers=[Holds({"A": 4})],
                        oas=[OATake("main", 2, use_held=2)],
                        off_turn=[Pass()],
                    ),
                    pos=(2, 2),
                ),
                Entrant(
                    "A",
                    "blue",
                    derive(_archer(), v133),
                    Listed(turns=[Shoot("F"), EndTurn()], off_turn=[Pass()]),
                    pos=(3, 2),
                ),
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()

    # (c) v0.13.3 still enforces held-only on ordinary unarmed OAs
    with pytest.raises(RulesError, match="entirely from held stamina"):
        Battle(
            v133,
            [
                Entrant(
                    "U",
                    "red",
                    derive(_fighter(weapon=None, fin=1), v133),
                    Listed(
                        turns=[EndTurn()],
                        hold_answers=[Holds({"A": 2})],
                        oas=[OATake("unarmed", 1, use_held=0)],
                        off_turn=[Pass()],
                    ),
                    pos=(2, 2),
                ),
                Entrant(
                    "A",
                    "blue",
                    derive(_archer(), v133),
                    Listed(turns=[Shoot("U"), EndTurn()], off_turn=[Pass()]),
                    pos=(3, 2),
                ),
            ],
            Dice({"initiative": [10, 10, 1, 1]}),
            field=OPEN,
            seed=1,
            round_cap=1,
            check=True,
        ).run()


def test_oa_declined_and_unavailable_events_distinguish_all_three_outcomes() -> None:
    """Leaving a square threatened by 3 enemies produces distinct events:
    - D (dagger, FIN 1) can OA and declines -> OpportunityDeclined
    - G (greatsword base 3, FIN 1 cap 2, no hold) cannot OA -> OpportunityUnavailable(cap_too_low)
    - U (unarmed, no hold) cannot OA -> OpportunityUnavailable(needs_hold)
    """
    rules = preset("v0.13.3")
    res = Battle(
        rules,
        [
            Entrant(
                "M",
                "blue",
                derive(_fighter("dagger", fin=1), rules),
                Listed(
                    turns=[Move(((4, 2),)), EndTurn()],
                    avoids=[Avoid(())],
                    off_turn=[Pass()],
                    hold_answers=[Holds({})],
                ),
                pos=(3, 2),
            ),
            Entrant(
                "D",
                "red",
                derive(_fighter("dagger", fin=1), rules),
                Listed(
                    turns=[EndTurn()],
                    oas=[OATake("main", 0)],
                    off_turn=[Pass()],
                    hold_answers=[Holds({})],
                ),
                pos=(2, 2),
            ),
            Entrant(
                "G",
                "red",
                derive(_fighter("greatsword", grip="two", fin=1, str_=2), rules),
                Listed(turns=[EndTurn()], off_turn=[Pass()], hold_answers=[Holds({})]),
                pos=(3, 1),
            ),
            Entrant(
                "U",
                "red",
                derive(_fighter(weapon=None, fin=1), rules),
                Listed(turns=[EndTurn()], off_turn=[Pass()], hold_answers=[Holds({})]),
                pos=(3, 3),
            ),
        ],
        Dice({"initiative": [12, 12, 5, 5, 4, 4, 3, 3]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()

    provoked = [e for e in res.log if isinstance(e, OpportunityProvoked)]
    assert len(provoked) == 1
    assert set(provoked[0].enemies) == {"D", "G", "U"}

    declined = [e for e in res.log if isinstance(e, OpportunityDeclined)]
    assert len(declined) == 1
    assert declined[0].attacker == "D" and declined[0].target == "M"

    unavail = {e.attacker: e.reason for e in res.log if isinstance(e, OpportunityUnavailable)}
    assert unavail == {"G": "cap_too_low", "U": "needs_hold"}
    assert not any(isinstance(e, OpportunityDeclared) for e in res.log)


def test_oa_unavailable_no_stamina_reason() -> None:
    """A dagger fighter who spent all ready stamina blocking cannot make an OA -> no_stamina."""
    rules = preset("v0.13.3")
    res = Battle(
        rules,
        [
            Entrant(
                "M",
                "blue",
                derive(_fighter("longsword", fin=1), rules),
                Listed(
                    turns=[Attack("F"), Move(((4, 2),)), EndTurn()],
                    commit=[2],
                    avoids=[Avoid(())],
                    off_turn=[Pass()],
                    hold_answers=[Holds({})],
                ),
                pos=(3, 2),
            ),
            Entrant(
                "F",
                "red",
                derive(_fighter("dagger", fin=1), rules),
                Listed(
                    turns=[EndTurn()],
                    block_answers=[Blocks(4, 4)],  # 1+2+3+4 + 4 = 14 stamina -> 0 ready left
                    off_turn=[Pass()],
                    hold_answers=[Holds({})],
                ),
                pos=(2, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack": [6, 6, 6, 6]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    unavail = [e for e in res.log if isinstance(e, OpportunityUnavailable)]
    assert len(unavail) == 1
    assert unavail[0].attacker == "F"
    assert unavail[0].reason == "no_stamina"


# --- Packet 0.13.3: v0_13_3 weapon table, Thrown weapons, Quick Throw, turn-start Second Wind ---


def test_v0_13_3_weapon_table_rapier_javelin_thrown_dagger_and_no_greataxe() -> None:
    """v0.13.3 selects v0_13_3: adds Rapier & Javelin, adds Thrown to Dagger, removes Greataxe.
    v0.13.2 keeps v0_12_2 (including Greataxe and non-thrown Dagger)."""
    v132 = preset("v0.13.2")
    v133 = preset("v0.13.3")
    assert equipment_for(v132) == "v0_12_2"
    assert equipment_for(v133) == "v0_13_3"

    t132 = load_table(equipment_for(v132))
    t133 = load_table(equipment_for(v133))
    assert t132.weapon("greataxe").base == 3
    with pytest.raises(ConfigError, match="no weapon 'greataxe'"):
        t133.weapon("greataxe")

    # Rapier: base 2, 1H, 1d8 + 2 + AGI + FIN
    rapier_b = Build(
        "r",
        1,
        Attributes(STR=0, AGI=2, FIN=2),
        (("m", Loadout(armor="none", weapon="rapier", grip="one")),),
        ("fighter",),
        budget="ignore",
    )
    rw = derive(rapier_b, v133).main.weapon
    assert rw is not None
    assert rw.base == 2 and rw.reach == 1 and not rw.ranged and rw.thrown is None
    assert str(rw.damage) == "1d8 + 6"  # 2 + AGI(2) + FIN(2)

    # Javelin: base 2, 1H melee 1d6 + 2 + STR + FIN; Thrown shot cost 4, 1d8 + STR, band width 2
    jav_b = Build(
        "j",
        1,
        Attributes(STR=2, AGI=0, FIN=1),
        (("m", Loadout(armor="none", weapon="javelin", grip="one", off_hand="shield")),),
        ("fighter",),
        budget="ignore",
    )
    jw = derive(jav_b, v133).main.weapon
    assert jw is not None and jw.thrown is not None
    assert jw.base == 2 and str(jw.damage) == "1d6 + 5"  # 2 + STR(2) + FIN(1)
    assert jw.thrown.base == 4 and str(jw.thrown.damage) == "1d8 + 2"
    assert jw.thrown.band_width == 3  # 2 + odd(FIN=1)
    assert not jw.thrown.precise and jw.thrown.is_thrown

    # Dagger: melee unchanged; Thrown shot cost 3, 1d4 + FIN, band width 1, Precise
    dag_b = Build(
        "d",
        1,
        Attributes(STR=0, AGI=1, FIN=4),
        (("m", Loadout(armor="none", weapon="dagger", grip="one")),),
        ("fighter",),
        budget="ignore",
    )
    dw = derive(dag_b, v133).main.weapon
    assert dw is not None and dw.thrown is not None
    assert dw.thrown.base == 3 and str(dw.thrown.damage) == "1d4 + 4"
    assert dw.thrown.band_width == 3  # 1 + odd(FIN=4)=2
    assert dw.thrown.precise and dw.thrown.is_thrown
    assert dw.thrown.damage.limit_flat == 0  # FIN counts like aim; Precise raises aim limit to FIN


def test_thrown_javelin_empties_hand_keeps_shield_and_locks_normal_draw() -> None:
    """Throwing a Javelin with a shield pays 4 stamina, uses ranged rules, leaves main hand
    empty (dropping melee-weapon MD while keeping shield MD/RD and gaining free-hand unarmed),
    and counts as shooting for Drawing Weapons."""
    rules = preset("v0.13.3")
    jav_build = Build(
        "J",
        1,
        Attributes(STR=2, AGI=0, FIN=1),
        (
            ("jav", Loadout(armor="none", weapon="javelin", grip="one", off_hand="shield")),
            ("sword", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
        ),
        ("fighter",),
        budget="ignore",
    )
    target_build = Build(
        "T",
        1,
        Attributes(STR=0, AGI=0, FIN=0),
        (("m", Loadout(armor="none", weapon="dagger", grip="one")),),
        budget="ignore",
    )
    j_prof = derive(jav_build, rules)
    assert j_prof.main.melee_defense == 4  # base 2 + weapon 1 + shield 1
    assert j_prof.main.unarmed is None  # both hands full

    # Attack roll: javelin 1d8=5 + STR(2)=7, free aim 1d6=3 -> total 10, limit 7.
    res = Battle(
        rules,
        [
            Entrant(
                "J",
                "A",
                j_prof,
                Listed(turns=[Shoot("T"), EndTurn()], aims=[0], off_turn=[Pass()]),
                pos=(1, 2),
            ),
            Entrant(
                "T",
                "B",
                derive(target_build, rules),
                Listed(
                    turns=[EndTurn()],
                    block_answers=[Blocks(0, 0)],
                    off_turn=[Pass()],
                ),
                pos=(4, 2),  # distance 3 <= band_width 3 (band 1, no penalty)
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:J": [5, 3]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # Paid 4 stamina for thrown javelin, hand emptied, weapon thrown event emitted!
    assert any(
        isinstance(e, WeaponThrown) and e.who == "J" and e.weapon == "javelin" and e.hand == "main"
        for e in res.log
    )
    assert any(
        isinstance(e, Spent) and e.who == "J" and e.category == "shot" and e.amount == 4
        for e in res.log
    )
    # Aim limit capped unblocked 10 down to 7 (5 + STR 2)!
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    assert len(resolved) == 1 and resolved[0].injury == 7
    j_state = res.state.get("J")
    assert j_state.main_thrown is True
    assert j_state.gear.weapon is None
    assert j_state.gear.shield == "shield"
    assert j_state.gear.melee_defense == 3  # lost weapon +1, kept base 2 + shield 1
    assert j_state.gear.ranged_defense == 2  # base 1 + shield 1
    assert j_state.gear.unarmed is not None  # free hand now available!
    assert j_state.used_weapon is True  # counts as shooting for Drawing Weapons


def test_thrown_dagger_precise_aim_limit_and_dual_dagger_throws() -> None:
    """Thrown Dagger is Precise (aim limit = max(die, FIN)): with FIN 4, rolling 1 on d4 + 3 on
    free aim = 8 total takes 4 HP (not capped to 1). Dual daggers throw off-hand then main hand."""
    rules = preset("v0.13.3")
    dag_build = Build(
        "R",
        1,
        Attributes(STR=0, AGI=0, FIN=4),
        (("dual", Loadout(armor="none", weapon="dagger", grip="one", off_hand="dagger")),),
        ("rogue",),
        budget="ignore",
    )
    target_build = Build(
        "T",
        1,
        Attributes(STR=2, AGI=0, FIN=0),
        (("m", Loadout(armor="none", weapon="longsword", grip="one")),),
        budget="ignore",
    )
    res = Battle(
        rules,
        [
            Entrant(
                "R",
                "A",
                derive(dag_build, rules),
                Listed(
                    turns=[Shoot("T"), Shoot("T"), EndTurn()],
                    aims=[0, 0],
                    off_turn=[Pass()],
                ),
                pos=(1, 2),
            ),
            Entrant(
                "T",
                "B",
                derive(target_build, rules),
                Listed(
                    turns=[EndTurn()],
                    block_answers=[Blocks(0, 0), Blocks(0, 0)],
                    off_turn=[Pass()],
                ),
                pos=(4, 2),  # distance 3 <= dagger band_width 3 (1 + odd(4)=2)
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:R": [1, 3, 1, 2]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    thrown = [e for e in res.log if isinstance(e, WeaponThrown)]
    assert [(e.weapon, e.hand) for e in thrown] == [("dagger", "off"), ("dagger", "main")]
    # First throw: d4=1 (not crit at FIN 4 since 2-4 crit), FIN=4, free aim=3 -> total 8;
    # Precise aim limit = max(1, 4) = 4 HP!
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    assert resolved[0].injury == 4
    r_state = res.state.get("R")
    assert r_state.gear.weapon is None and r_state.gear.off_hand_weapon is None
    assert r_state.gear.unarmed is not None


def test_quick_throw_band_width_and_free_post_throw_draw() -> None:
    """Quick Throw (Fighter T1 / Rogue T1) grants +1 band width on Thrown weapons and lets you
    draw 1 weapon into your free hand for 0 stamina (not an action) right after throwing, while
    refusing shield equip/remove."""
    rules = preset("v0.13.3")
    qt_build = Build(
        "Q",
        2,
        Attributes(STR=2, AGI=0, FIN=1),
        (
            ("jav", Loadout(armor="none", weapon="javelin", grip="one", off_hand="shield")),
            ("sword", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
            ("bow", Loadout(armor="none", weapon="longbow", grip="two")),  # removes shield -> NO
        ),
        ("fighter",),
        abilities=("quick_throw",),
        budget="ignore",
    )
    prof = derive(qt_build, rules)
    jw = prof.main.weapon
    assert jw is not None and jw.thrown is not None
    assert jw.thrown.band_width == 4  # 2 base + 1 Quick Throw + 1 odd(FIN=1)

    target_build = Build(
        "T",
        1,
        Attributes(STR=2, AGI=0, FIN=0),
        (("m", Loadout(armor="none", weapon="dagger", grip="one")),),
        budget="ignore",
    )
    seen_qt_draws: list[tuple[str, tuple[str, ...]]] = []

    class CaptureQuickThrow(Listed):
        def react_draw(self, request):  # type: ignore[no-untyped-def]
            if request.reason == "quick_throw":
                seen_qt_draws.append((request.reason, tuple(d.loadout for d in request.draws)))
                assert all(d.quote.total == 0 and not d.quote.advances for d in request.draws)
                return Draw("sword")
            return super().react_draw(request)

    res = Battle(
        rules,
        [
            Entrant(
                "Q",
                "A",
                prof,
                CaptureQuickThrow(turns=[Shoot("T"), EndTurn()], aims=[0], off_turn=[Pass()]),
                pos=(1, 2),
            ),
            Entrant(
                "T",
                "B",
                derive(target_build, rules),
                Listed(
                    turns=[EndTurn()],
                    block_answers=[Blocks(0, 0)],
                    off_turn=[Pass()],
                ),
                pos=(5, 2),  # distance 4 <= Quick Throw band width 4!
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:Q": [3, 2]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    # Offered 'jav' (reload javelin) and 'sword' (draw longsword), NOT 'bow' (changes shield)!
    assert seen_qt_draws == [("quick_throw", ("jav", "sword"))]
    assert any(
        isinstance(e, Drew) and e.who == "Q" and e.loadout == "sword" and e.cost == 0
        for e in res.log
    )
    assert any(
        isinstance(e, AbilityUsed) and e.who == "Q" and e.ability == "quick_throw"
        for e in res.log
    )
    # Escalation only advanced once (for the throw), NOT for the free Quick Throw draw!
    q_state = res.state.get("Q")
    assert q_state.loadout == "sword" and not q_state.main_thrown
    assert q_state.gear.weapon is not None and q_state.gear.weapon.name == "longsword"


def test_second_wind_turn_start_v0_13_3_escalation_and_blocked_after_move() -> None:
    """Under v0.13.3, Second Wind is offered at turn start before moving or acting (0 stam,
    +1 escalation, skips end-of-turn recovery), is NOT offered after moving/acting, and is NOT
    offered on turn start under v0.13.2."""
    v133 = preset("v0.13.3")
    v132 = preset("v0.13.2")
    f_build = Build(
        "F",
        1,
        Attributes(STR=2, AGI=1, FIN=1),
        (("m", Loadout(armor="none", weapon="longsword", grip="one")),),
        ("fighter",),
        budget="ignore",
    )
    e_build = Build(
        "E",
        1,
        Attributes(STR=0, AGI=0, FIN=0),
        (("m", Loadout(armor="none", weapon="dagger", grip="one")),),
        budget="ignore",
    )

    # 1. Under v0.13.3: F dashes in opening dash phase (spending 1 stam -> 15/16, esc=1), then
    # at start of F's turn uses Second Wind (0 stam, +1 esc -> esc=2, recovers +1 to 16/16),
    # then attacks E (1-step longsword costs base 2 + esc 2 = 4 stam), then skips recovery.
    res = Battle(
        v133,
        [
            Entrant(
                "F",
                "A",
                derive(f_build, v133),
                Listed(
                    off_turn=[Move(((2, 2),)), Pass()],
                    turns=[UseAbility("second_wind"), Attack("E"), EndTurn()],
                    commit=[1],
                    hold_answers=[Holds({})],
                ),
                pos=(1, 2),
            ),
            Entrant(
                "E",
                "B",
                derive(e_build, v133),
                Listed(
                    off_turn=[Pass()],
                    turns=[EndTurn()],
                    block_answers=[Blocks(0, 0)],
                ),
                pos=(3, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:F": [4]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert any(
        isinstance(e, AbilityUsed) and e.who == "F" and e.ability == "second_wind"
        and e.window == "turn"
        for e in res.log
    )
    assert any(isinstance(e, Recovered) and e.who == "F" and e.amount == 1 for e in res.log)
    # Attack after dash (esc 1) + Second Wind (esc +1 -> 2) paid base 2 + 2 = 4 stamina!
    atk_spends = [
        e for e in res.log if isinstance(e, Spent) and e.who == "F" and e.category == "attack"
    ]
    assert len(atk_spends) == 1 and atk_spends[0].amount == 4
    assert any(isinstance(e, RecoverySkipped) and e.who == "F" for e in res.log)

    # 2. After moving on turn, Second Wind is no longer offered on turn!
    seen_after_move: list[tuple[str, ...]] = []

    class ProbeAfterMove(Listed):
        def turn_command(self, request):  # type: ignore[no-untyped-def]
            seen_after_move.append(tuple(a.name for a in request.abilities))
            return super().turn_command(request)

    Battle(
        v133,
        [
            Entrant(
                "F",
                "A",
                derive(f_build, v133),
                ProbeAfterMove(
                    off_turn=[Move(((2, 2),)), Pass()],
                    turns=[Move(((1, 2),)), EndTurn()],
                    hold_answers=[Holds({})],
                ),
                pos=(1, 2),
            ),
            Entrant(
                "E",
                "B",
                derive(e_build, v133),
                Listed(off_turn=[Pass()], turns=[EndTurn()]),
                pos=(5, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert seen_after_move == [("second_wind",), ()]

    # 3. Under v0.13.2, Second Wind is NOT offered on turn start.
    seen_v132: list[tuple[str, ...]] = []

    class ProbeV132(Listed):
        def turn_command(self, request):  # type: ignore[no-untyped-def]
            seen_v132.append(tuple(a.name for a in request.abilities))
            return super().turn_command(request)

    Battle(
        v132,
        [
            Entrant(
                "F",
                "A",
                derive(f_build, v132),
                ProbeV132(
                    off_turn=[Move(((2, 2),)), Pass()],
                    turns=[EndTurn()],
                    hold_answers=[Holds({})],
                ),
                pos=(1, 2),
            ),
            Entrant(
                "E",
                "B",
                derive(e_build, v132),
                Listed(off_turn=[Pass()], turns=[EndTurn()]),
                pos=(5, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        field=OPEN,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    assert seen_v132 == [()]

