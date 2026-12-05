"""Passive & procedure-modifier Packet candidate abilities (Commit 2):
Battle-Ready, Quick Hands, Hard to Shake, Unshaken, Tumble, Duck and Roll,
Many Hands, Deflect Missiles, Release the Breath, Relentless Fury, and Packet Riposte."""

from __future__ import annotations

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
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AbilityUsed,
    AttackResolved,
    Dived,
    Drew,
    HoldEnded,
    HoldsReturned,
    OpportunityAvoided,
    OpportunityDeclared,
    Recovered,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.pricing import Pricing, Track, Trackers
from stamina_engine.rules.ruleset import BASELINE, preset

RULES = preset(BASELINE)
TABLE = load_table(equipment_for(RULES))


class Dice:
    def __init__(self, faces: dict[str, list[int]]) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in faces.items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources[name]


def _profile(
    *,
    attrs: Attributes | None = None,
    cores: tuple[str, ...] = ("fighter",),
    abilities: tuple[str, ...] = (),
    loadouts: tuple[tuple[str, Loadout], ...] | None = None,
) -> object:
    return derive(
        Build(
            name="test",
            level=25,
            attributes=attrs or Attributes(STR=2, AGI=1, FIN=1),
            loadouts=loadouts
            or (("main", Loadout(armor="none", weapon="longsword", grip="one")),),
            cores=cores,
            abilities=abilities,
            budget="ignore",
        ),
        RULES,
        TABLE,
    )


def test_battle_ready_and_quick_hands_draw_pricing() -> None:
    p = Pricing(RULES)
    prof = derive(
        Build(
            name="switch",
            level=10,
            attributes=Attributes(STR=0, AGI=1, FIN=1),  # 1 STR short of medium armor req 1
            loadouts=(
                ("bow", Loadout(armor="medium", weapon="shortbow", grip="two")),
                ("sword1", Loadout(armor="medium", weapon="longsword", grip="one")),
                ("sword2", Loadout(armor="medium", weapon="longsword", grip="two")),
                ("dag", Loadout(armor="medium", weapon="dagger", grip="one")),
            ),
            cores=("fighter", "rogue"),
            abilities=("battle_ready", "quick_hands"),
            budget="ignore",
        ),
        RULES,
        TABLE,
    )
    t = Trackers(actions_this_turn=2)

    # Without Battle-Ready: drawing longsword after attacking is forbidden, grip swap is forbidden.
    assert (
        p.draw(
            prof.loadout("bow"),
            prof.loadout("sword1"),
            on_turn=True,
            used_weapon=True,
            bow_hands=True,
            trackers=t,
        )
        is None
    )
    assert (
        p.draw(
            prof.loadout("sword1"),
            prof.loadout("sword2"),
            on_turn=True,
            used_weapon=True,
            bow_hands=False,
            trackers=t,
        )
        is None
    )

    # With Battle-Ready: drawing longsword after attacking costs base(2) + esc(2) + arm(1) = 5.
    q_sword = p.draw(
        prof.loadout("bow"),
        prof.loadout("sword1"),
        on_turn=True,
        used_weapon=True,
        bow_hands=True,
        trackers=t,
        battle_ready=True,
    )
    assert q_sword is not None and q_sword.total == 5 and q_sword.advances == 1

    # With Battle-Ready: changing grip off-turn costs weapon base(2) + esc(2) + arm(1) = 5.
    q_grip = p.draw(
        prof.loadout("sword1"),
        prof.loadout("sword2"),
        on_turn=False,
        used_weapon=True,
        bow_hands=False,
        trackers=t,
        battle_ready=True,
    )
    assert q_grip is not None and q_grip.total == 5 and q_grip.advances == 1

    # Quick Hands: drawing dagger off-turn costs flat 1 stamina, non-action (no esc, no arm tax).
    q_dag = p.draw(
        prof.loadout("bow"),
        prof.loadout("dag"),
        on_turn=False,
        used_weapon=True,
        bow_hands=True,
        trackers=t,
        quick_hands=True,
    )
    assert q_dag is not None and q_dag.total == 1 and q_dag.advances == 0
    assert q_dag.track is Track.NONE

    # In battle: Quick Hands draws dagger in reaction without raising escalation.
    field = parse_map(".....\n.....\n.....")
    attacker = _profile()
    rogue = derive(
        Build(
            name="r",
            level=10,
            attributes=Attributes(STR=1, AGI=1, FIN=1),
            loadouts=(
                ("bow", Loadout(armor="medium", weapon="shortbow", grip="two")),
                ("dag", Loadout(armor="medium", weapon="dagger", grip="one")),
            ),
            cores=("rogue",),
            abilities=("quick_hands",),
            budget="ignore",
        ),
        RULES,
        TABLE,
    )
    res = Battle(
        RULES,
        [
            Entrant("A", "A", attacker, Listed(turns=[Attack("R")], commit=[1]), "", (1, 1)),  # type: ignore[arg-type]
            Entrant("R", "B", rogue, Listed(react_draws=[Draw("dag")]), "bow", (2, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    drew = [e for e in res.log if isinstance(e, Drew) and e.who == "R"]
    assert len(drew) == 1 and drew[0].cost == 1
    assert res.state.get("R").trackers.actions_this_turn == 0


def test_hard_to_shake_persists_across_leaving_and_tumble_pays_once() -> None:
    field = parse_map(".......\n.......\n.......")
    # F has spear (reach 2) and Hard to Shake; holds 2 on M.
    # M leaves two squares in F's reach: without Tumble pays 1+2=3 TWICE, and F keeps the hold!
    holder = derive(
        Build(
            name="h",
            level=10,
            attributes=Attributes(STR=2, AGI=1, FIN=1),
            loadouts=(("main", Loadout(armor="none", weapon="spear", grip="two")),),
            cores=("fighter",),
            abilities=("battle_ready", "hard_to_shake"),
            budget="ignore",
        ),
        RULES,
        TABLE,
    )
    mover_plain = _profile()
    res = Battle(
        RULES,
        [
            Entrant("F", "A", holder, Listed(hold_answers=[Holds({"M": 2})]), "", (1, 1)),
            Entrant(
                "M",
                "B",
                mover_plain,  # type: ignore[arg-type]
                Listed(
                    turns=[Move(((3, 1), (4, 1)))],
                    avoids=[Avoid(("F",)), Avoid(("F",))],
                ),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    avoid_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "avoid"]
    assert avoid_spends == [3, 3]  # 1 + 2 held on both squares left in reach 2
    assert res.state.get("F").holds.get("M") == 2  # hold did not end

    # With Tumble, M pays F ONCE (3 stamina) and leaves the second square for free!
    mover_tumble = _profile(cores=("rogue",), abilities=("tumble",))
    res_t = Battle(
        RULES,
        [
            Entrant("F", "A", holder, Listed(hold_answers=[Holds({"M": 2})]), "", (1, 1)),
            Entrant(
                "M",
                "B",
                mover_tumble,  # type: ignore[arg-type]
                Listed(
                    turns=[Move(((3, 1), (4, 1)))],
                    avoids=[Avoid(("F",))],
                ),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    avoid_t = [e for e in res_t.log if isinstance(e, OpportunityAvoided)]
    assert len(avoid_t) == 1
    assert [e.amount for e in res_t.log if isinstance(e, Spent) and e.category == "avoid"] == [3]


def test_unshaken_keeps_hold_on_small_wound_clamps_max_and_breaks_on_large() -> None:
    field = parse_map(".....\n.....\n.....")
    # Fighter with WIL=3 and Unshaken holds 4 on A.
    # Packet 0.13.3: no per-hold erosion; attack HP loss <= WIL keeps holds intact, subject only
    # to normal maximum-stamina clamping.
    holder = _profile(attrs=Attributes(STR=0, AGI=0, FIN=0, WIL=3), abilities=("unshaken",))
    attacker_small = _profile(
        attrs=Attributes(STR=0),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    # Case 1: F (L25: max_stam=19, rec=7) spends 9 stam (3-step longsword: 2+3+4) before end of
    # turn, recovering +7 to 17/19 (13 ready + 4 held = 17, 2 below max_stamina).
    # Taking 2 HP damage drops max_stamina 19 -> 17 (over = 0) -> FULL hold of 4 stays intact!
    res_no_clamp = Battle(
        RULES,
        [
            Entrant(
                "F",
                "A",
                holder,
                Listed(
                    turns=[Attack("A"), EndTurn()],
                    commit=[3],
                    hold_answers=[Holds({"A": 4})],
                ),
                "",
                (1, 1),
            ),  # type: ignore[arg-type]
            Entrant(
                "A",
                "B",
                attacker_small,  # type: ignore[arg-type]
                Listed(turns=[Attack("F")], commit=[1], block_answers=[Blocks(5, 0)]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:F": [1, 1, 1], "attack:A": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert res_no_clamp.state.get("F").holds.get("A") == 4
    assert res_no_clamp.state.get("F").parked == 0

    # Case 2: F is at full 14/14 stamina (10 ready + 4 held). Taking 2 HP damage drops max_stamina
    # 14 -> 12 (over = 2). Unshaken keeps the hold from breaking, but max-stamina clamping still
    # drops 2 excess stamina (tokens-first clamps hold 4 -> 2) regardless of Will.
    res_clamp = Battle(
        RULES,
        [
            Entrant("F", "A", holder, Listed(hold_answers=[Holds({"A": 4})]), "", (1, 1)),  # type: ignore[arg-type]
            Entrant(
                "A",
                "B",
                attacker_small,  # type: ignore[arg-type]
                Listed(turns=[Attack("F")], commit=[1]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert res_clamp.state.get("F").holds.get("A") == 2
    assert res_clamp.state.get("F").parked == 0

    # Case 3: Roll 4 -> 5 HP damage (> WIL 3) => hold breaks completely.
    res_big = Battle(
        RULES,
        [
            Entrant("F", "A", holder, Listed(hold_answers=[Holds({"A": 4})]), "", (1, 1)),  # type: ignore[arg-type]
            Entrant(
                "A",
                "B",
                attacker_small,  # type: ignore[arg-type]
                Listed(turns=[Attack("F")], commit=[1]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [4, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert res_big.state.get("F").holds == {}


def test_duck_and_roll_grants_half_cover_in_open_ground() -> None:
    field = parse_map("..........\n..........\n..........")
    archer = _profile(
        attrs=Attributes(STR=1, AGI=1, FIN=2),
        loadouts=(("main", Loadout(armor="none", weapon="shortbow", grip="two")),),
    )
    rogue = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0),  # RD=1 unarmored
        cores=("rogue",),
        abilities=("duck_and_roll",),
    )
    # Archer at (1,1) shoots Rogue at (5,1) in open ground. Rogue dives to (6,1) (still no cover).
    # Defense should be RD(1) + dive(+1) + Duck and Roll half cover(+1) = 3!
    res = Battle(
        RULES,
        [
            Entrant(
                "A",
                "A",
                archer,  # type: ignore[arg-type]
                Listed(turns=[Shoot("R")], aims=[0]),
                "",
                (1, 1),
            ),
            Entrant(
                "R",
                "B",
                rogue,  # type: ignore[arg-type]
                Listed(dives=[Move(((6, 1),))], block_answers=[Blocks(1, 0)]),
                "",
                (5, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [4, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    dived = [e for e in res.log if isinstance(e, Dived)]
    assert dived and dived[0].cover == 1  # half cover
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    # 1 perfect block at defense 3 reduces damage by 3
    assert resolved and (resolved[0].damage - resolved[0].through_blocks) == 3


def test_many_hands_freezes_escalation_on_second_and_third_enemy_only() -> None:
    field = parse_map(".....\n.....\n.....")
    monk = _profile(
        attrs=Attributes(STR=2, AGI=0, FIN=0),
        cores=("monk",),
        abilities=("many_hands",),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    foe = _profile(attrs=Attributes(STR=2))
    # Monk at (2,1) attacks F1 (1,1), then F2 (3,1), then F3 (2,0), then F4 (2,2), 1 step each:
    # F1: esc 0 -> cost 1, esc becomes 1.
    # F2 (1st freeze): esc 1 -> cost 2, esc STAYS 1!
    # F3 (2nd freeze): esc 1 -> cost 2, esc STAYS 1!
    # F4 (cap 2 reached): esc 1 -> cost 2, esc becomes 2!
    m_agent = Listed(
        turns=[Attack("F1"), Attack("F2"), Attack("F3"), Attack("F4")],
        commit=[1, 1, 1, 1],
    )
    res = Battle(
        RULES,
        [
            Entrant("M", "A", monk, m_agent, "", (2, 1)),  # type: ignore[arg-type]
            Entrant("F1", "B", foe, Listed(), "", (1, 1)),  # type: ignore[arg-type]
            Entrant("F2", "B", foe, Listed(), "", (3, 1)),  # type: ignore[arg-type]
            Entrant("F3", "B", foe, Listed(), "", (2, 0)),  # type: ignore[arg-type]
            Entrant("F4", "B", foe, Listed(), "", (2, 2)),  # type: ignore[arg-type]
        ],
        Dice({"initiative": [12, 12, 9, 9, 7, 7, 5, 5, 3, 3], "attack:M": [1, 1, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    costs = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "attack"]
    assert costs == [1, 2, 2, 2]
    assert res.state.get("M").trackers.actions_this_turn == 0  # reset at end of turn


def test_deflect_missiles_allows_poised_guard_on_ranged_attacks() -> None:
    field = parse_map("..........\n..........\n..........")
    monk = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0),
        cores=("monk",),
        abilities=("deflect_missiles",),
        loadouts=(("main", Loadout(armor="none")),),
    )
    archer = _profile(
        attrs=Attributes(STR=1, AGI=1, FIN=2),
        loadouts=(("main", Loadout(armor="none", weapon="shortbow", grip="two")),),
    )
    res = Battle(
        RULES,
        [
            Entrant(
                "M",
                "A",
                monk,  # type: ignore[arg-type]
                Listed(
                    hold_answers=[Holds({"A": 2})],
                    uses=[UseAbility("poised_guard_2")],
                    block_answers=[Blocks(2, 0)],
                ),
                "",
                (5, 1),
            ),
            Entrant(
                "A",
                "B",
                archer,  # type: ignore[arg-type]
                Listed(turns=[Shoot("M")], aims=[0]),
                "",
                (1, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [4, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    used = [e for e in res.log if isinstance(e, AbilityUsed) and e.ability == "poised_guard_2"]
    assert len(used) == 1
    assert res.state.get("M").holds == {}


def test_release_the_breath_returns_hold_to_ready_when_target_drops() -> None:
    field = parse_map(".....\n.....\n.....")
    monk = _profile(cores=("monk",), abilities=("release_the_breath",))
    ally = _profile(
        attrs=Attributes(STR=4),
        loadouts=(("main", Loadout(armor="none", weapon="greatsword", grip="two")),),
    )
    weak = _profile(attrs=Attributes(STR=0))  # 10 HP
    # Monk holds 4 on Weak; Ally downs Weak with 2-step greatsword (roll 10,10 -> 20+14 = 34 dmg).
    # Monk immediately gets 4 stamina returned to ready (not parked)!
    res = Battle(
        RULES,
        [
            Entrant("M", "A", monk, Listed(hold_answers=[Holds({"W": 4})]), "", (1, 1)),  # type: ignore[arg-type]
            Entrant(
                "A",
                "A",
                ally,  # type: ignore[arg-type]
                Listed(turns=[Attack("W")], commit=[2]),
                "",
                (2, 0),
            ),
            Entrant("W", "B", weak, Listed(), "", (2, 1)),  # type: ignore[arg-type]
        ],
        Dice({"initiative": [12, 12, 8, 8, 1, 1], "attack:A": [10, 10]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(
        isinstance(e, HoldEnded) and e.who == "M" and e.reason == "target_down_ready"
        for e in res.log
    )
    assert any(
        isinstance(e, HoldsReturned) and e.who == "M" and e.tokens == 4 for e in res.log
    )
    assert res.state.get("M").holds == {} and res.state.get("M").parked == 0


def test_relentless_fury_refunds_most_expensive_step() -> None:
    field = parse_map(".....\n.....\n.....")
    barb = _profile(
        attrs=Attributes(STR=2),
        cores=("barbarian",),
        abilities=("relentless_fury",),
        loadouts=(("main", Loadout(armor="none", weapon="longsword", grip="one")),),
    )
    foe = _profile(attrs=Attributes(STR=2))
    # 3-step longsword attack: step costs 2, 3, 4 (total 9). Press the Wound with Relentless Fury
    # refunds 4 (the most expensive step) instead of base 2!
    res = Battle(
        RULES,
        [
            Entrant(
                "B",
                "A",
                barb,  # type: ignore[arg-type]
                Listed(turns=[Attack("F")], commit=[3], uses=[UseAbility("press_the_wound")]),
                "",
                (1, 1),
            ),
            Entrant("F", "B", foe, Listed(), "", (2, 1)),  # type: ignore[arg-type]
            Entrant("F2", "B", foe, Listed(), "", (4, 1)),  # type: ignore[arg-type]
        ],
        Dice({"initiative": [12, 12, 5, 5, 1, 1], "attack:B": [1, 1, 1], "dying": [10, 10]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    recs = [e for e in res.log if isinstance(e, Recovered) and e.who == "B"]
    assert recs[0].amount == 4  # Press the Wound recovery (before end-of-turn recovery)


def test_packet_riposte_requires_perfect_blocks_alone() -> None:
    field = parse_map(".....\n.....\n.....")
    attacker = _profile(
        attrs=Attributes(STR=0),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    # Defender has light armor (1) and Riposte, MD=3.
    defender = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0),
        cores=("rogue",),
        abilities=("riposte",),
        loadouts=(("main", Loadout(armor="light", weapon="dagger", grip="one")),),
    )
    # Case 1: Roll 2 (damage 2 + 1 = 3). 1 perfect block stops all 3 -> 0 to armor -> Riposte fires!
    res_clean = Battle(
        RULES,
        [
            Entrant(
                "A",
                "A",
                attacker,  # type: ignore[arg-type]
                Listed(turns=[Attack("D")], commit=[1]),
                "",
                (1, 1),
            ),
            Entrant(
                "D",
                "B",
                defender,  # type: ignore[arg-type]
                Listed(block_answers=[Blocks(1, 0)], oas=[OATake("main", 1)]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [2], "attack:D": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(
        isinstance(e, OpportunityDeclared) and e.attacker == "D" for e in res_clean.log
    )

    # Case 2: Roll 3 (damage 3 + 1 = 4). 1 perfect block leaves 1 soaked by armor -> NO Riposte!
    res_armor = Battle(
        RULES,
        [
            Entrant(
                "A",
                "A",
                attacker,  # type: ignore[arg-type]
                Listed(turns=[Attack("D")], commit=[1]),
                "",
                (1, 1),
            ),
            Entrant(
                "D",
                "B",
                defender,  # type: ignore[arg-type]
                Listed(block_answers=[Blocks(1, 0)], oas=[OATake("main", 1)]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [3], "attack:D": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert not any(
        isinstance(e, OpportunityDeclared) and e.attacker == "D" for e in res_armor.log
    )
    # Case 3: Grazing block used -> NO Riposte even if 0 damage gets through!
    res_graze = Battle(
        RULES,
        [
            Entrant(
                "A",
                "A",
                attacker,  # type: ignore[arg-type]
                Listed(turns=[Attack("D")], commit=[1]),
                "",
                (1, 1),
            ),
            Entrant(
                "D",
                "B",
                defender,  # type: ignore[arg-type]
                Listed(block_answers=[Blocks(1, 1)], oas=[OATake("main", 1)]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:A": [3], "attack:D": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert not any(
        isinstance(e, OpportunityDeclared) and e.attacker == "D" for e in res_graze.log
    )
    assert Pass() is not None  # keep Pass import checked if used
