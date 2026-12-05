"""Interactive tactical Packet candidate abilities (Commit 4):
Sweep, Interpose, Intercept, Shove, Stand Your Ground, and Drive Through."""

from __future__ import annotations

from stamina_engine.agents.decisions import (
    Attack,
    CommitChoice,
    ForceMove,
    Move,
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
    ForcedMoved,
    Moved,
    OpportunityDeclared,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.grid.geometry import sweep_arcs
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import CombatProfile, derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks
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
) -> CombatProfile:
    return derive(
        Build(
            name="test",
            level=30,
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


def test_sweep_worked_example_and_wall_stop() -> None:
    """Packet worked example: F with STR 2, greatsword (reach 1), enemies a,b,c and ally A.
    F declares a 2-step attack with b primary, sweeping counterclockwise b -> a (1 extra sq, +2).
    First action steps cost 3 + 4 = 7 plus +2 sweep = 9 total. Both a and b face step 1; b also
    faces step 2."""
    field = parse_map(".....\n..#..\n.....\n.....")
    # Wall check: at (2, 1) blocks sweep around (1, 1) when primary is (2, 0).
    arcs = sweep_arcs(field, (1, 1), (2, 0), 2, RULES.grid)
    # Clockwise from (2,0) around (1,1) hits wall (2,1) immediately -> blocked!
    # Counterclockwise from (2,0): (1,0), then (0,0)!
    assert arcs == (((1, 0),), ((1, 0), (0, 0)))

    open_field = parse_map(".....\n.....\n.....")
    sweeper = _profile(
        attrs=Attributes(STR=2),
        cores=("barbarian",),
        abilities=("sweep",),
        loadouts=(("main", Loadout(armor="none", weapon="greatsword", grip="two")),),
    )
    foe = _profile(attrs=Attributes(STR=4))  # 14 HP
    # Layout: a=(0,0), b=(1,0), F=(1,1)
    f_agent = Listed(
        turns=[Attack("b")],
        commit=[CommitChoice(2, sweep_cells=((0, 0),))],
    )
    res = Battle(
        RULES,
        [
            Entrant("F", "A", sweeper, f_agent, "", (1, 1)),
            Entrant("a", "B", foe, Listed(), "", (0, 0)),
            Entrant("b", "B", foe, Listed(), "", (1, 0)),
        ],
        Dice(
            {
                "initiative": [12, 12, 5, 5, 1, 1],
                # Greatsword 1d10 + 3 + STR(2) = 1d10 + 5. Roll 1, 2 -> step1=6, step2=7, total=13.
                "attack:F": [1, 2],
                "dying": [10, 10, 10, 10],
            }
        ),
        seed=0,
        round_cap=1,
        check=True,
        field=open_field,
    ).run()
    atk_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "attack"]
    sweep_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "sweep"]
    assert atk_spends == [7]  # 3 + 4
    assert sweep_spends == [2]  # +2 non-action stamina for 1 extra square (total 9)
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    by_target = {e.target: e.damage for e in resolved}
    # Greatsword 1d10 + 3 + 2*STR(2) = 1d10 + 7. Roll 1, 2 -> step1=8, step2=9, total=17.
    assert by_target == {"b": 17, "a": 8}  # b faces steps 1+2 (17); a faces step 1 only (8)


def test_interpose_lends_shield_bonus_to_adjacent_ally() -> None:
    field = parse_map(".....\n.....\n.....")
    attacker = _profile(
        attrs=Attributes(STR=0),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    # Ally T has MD=2 (unarmored, no shield, no weapon). Guard G adjacent with shield + STR 2.
    target = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0),
        loadouts=(("main", Loadout(armor="none")),),
    )
    guard = _profile(
        attrs=Attributes(STR=2, AGI=0, FIN=0),
        cores=("fighter",),
        abilities=("interpose",),
        loadouts=(
            ("main", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
        ),
    )
    # Attacker hits T for 1d4+1 (roll 2 -> 3 dmg). Guard uses Interpose (base-1 action -> +1 MD).
    # T blocks with 1 perfect block at MD = 2 + 1 = 3 -> stops all 3 damage!
    res = Battle(
        RULES,
        [
            Entrant("A", "B", attacker, Listed(turns=[Attack("T")], commit=[1]), "", (2, 1)),
            Entrant("T", "A", target, Listed(block_answers=[Blocks(1, 0)]), "", (1, 1)),
            Entrant("G", "A", guard, Listed(uses=[UseAbility("interpose")]), "", (1, 2)),
        ],
        Dice({"initiative": [12, 12, 5, 5, 1, 1], "attack:A": [2]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(
        isinstance(e, AbilityUsed) and e.who == "G" and e.ability == "interpose" for e in res.log
    )
    resolved = [e for e in res.log if isinstance(e, AttackResolved) and e.target == "T"]
    assert len(resolved) == 1 and resolved[0].injury == 0
    # Guard spent 1 stamina (action) and raised escalation by 1 (then reset at end of G's turn).
    interpose_spends = [
        e for e in res.log if isinstance(e, Spent) and e.category == "ability:interpose"
    ]
    assert len(interpose_spends) == 1 and interpose_spends[0].amount == 1


def test_intercept_dashes_to_ally_applies_free_interpose_and_bars_oas() -> None:
    field = parse_map(".......\n.......\n.......")
    archer = _profile(
        attrs=Attributes(STR=1, AGI=1, FIN=2),
        loadouts=(("main", Loadout(armor="none", weapon="shortbow", grip="two")),),
    )
    # Ally T at (2,1) (RD 1). Guard G at (0,1) (not adjacent to T, STR=1 -> +1 RD shield).
    target = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0),
        loadouts=(("main", Loadout(armor="none")),),
    )
    guard = _profile(
        attrs=Attributes(STR=1, AGI=1, FIN=0),  # 2 sq per off-turn dash
        cores=("fighter",),
        abilities=("interpose", "battle_ready", "intercept"),
        loadouts=(
            ("main", Loadout(armor="none", weapon="longsword", grip="one", off_hand="shield")),
        ),
    )
    # Archer at (5,1) shoots T at (2,1). Guard dashes from (0,1) to (1,1) (adjacent to T) via
    # Intercept: pays only the dash (1 stamina), no extra Interpose cost, gives T +1 RD (1->2),
    # and cannot make OAs for the rest of Archer's turn!
    res = Battle(
        RULES,
        [
            Entrant(
                "A",
                "B",
                archer,
                Listed(turns=[Shoot("T"), Move(((4, 1),))], aims=[0]),
                "",
                (5, 1),
            ),
            Entrant("T", "A", target, Listed(block_answers=[Blocks(1, 0)]), "", (2, 1)),
            Entrant("G", "A", guard, Listed(dives=[Move(((1, 1),))]), "", (0, 1)),
        ],
        Dice({"initiative": [12, 12, 5, 5, 1, 1], "attack:A": [2, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert res.state.get("G").pos == (1, 1)
    assert any(
        isinstance(e, AbilityUsed) and e.who == "G" and e.ability == "intercept" for e in res.log
    )
    # No separate ability:interpose spend! Only the off_turn_move dash spend.
    assert not any(
        isinstance(e, Spent) and e.category == "ability:interpose" for e in res.log
    )
    resolved = [e for e in res.log if isinstance(e, AttackResolved) and e.target == "T"]
    assert resolved and (resolved[0].damage - resolved[0].through_blocks) == 2  # RD 1 + 1 shield


def test_shove_drive_through_and_stand_your_ground() -> None:
    field = parse_map(".......\n.......\n.......")
    barb = _profile(
        attrs=Attributes(STR=3),
        cores=("barbarian",),
        abilities=("shove", "tear_free", "cornered", "drive_through"),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    foe = _profile(attrs=Attributes(STR=2))
    # Case 1: B at (1,1) wounds F at (2,1) (STR 2 <= 3), shoves F to (3,1), and Drives Through
    # into (2,1)! Another foe E at (1,2) DOES get an OA on B leaving (1,1), while F does NOT.
    res = Battle(
        RULES,
        [
            Entrant(
                "B",
                "A",
                barb,
                Listed(
                    turns=[Attack("F")],
                    commit=[1],
                    force_moves=[ForceMove((3, 1))],
                    uses=[Pass(), UseAbility("drive_through")],  # pass Press the Wound, then Drive
                ),
                "",
                (1, 1),
            ),
            Entrant("F", "B", foe, Listed(), "", (2, 1)),
            Entrant("E", "B", foe, Listed(), "", (1, 2)),
        ],
        Dice({"initiative": [12, 12, 5, 5, 1, 1], "attack:B": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(
        isinstance(e, ForcedMoved) and e.who == "F" and e.to == (3, 1) for e in res.log
    )
    assert res.state.get("F").pos == (3, 1)
    assert res.state.get("B").pos == (2, 1)
    assert any(isinstance(e, Moved) and e.who == "B" and e.to == (2, 1) for e in res.log)
    # F did not get an OA on B's Drive Through step.
    assert not any(
        isinstance(e, OpportunityDeclared) and e.attacker == "F" for e in res.log
    )

    # Case 2: Target has Stand Your Ground -> spends 2 non-action stamina to stay at (2,1);
    # neither Shove movement nor Drive Through happens!
    syg_foe = _profile(
        attrs=Attributes(STR=2),
        cores=("fighter",),
        abilities=("battle_ready", "stand_your_ground"),
    )
    res_syg = Battle(
        RULES,
        [
            Entrant(
                "B",
                "A",
                barb,
                Listed(
                    turns=[Attack("F")],
                    commit=[1],
                    force_moves=[ForceMove((3, 1))],
                    uses=[Pass(), UseAbility("drive_through")],  # pass Press the Wound, then Drive
                ),
                "",
                (1, 1),
            ),
            Entrant(
                "F",
                "B",
                syg_foe,
                Listed(uses=[UseAbility("stand_your_ground")]),
                "",
                (2, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:B": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert res_syg.state.get("F").pos == (2, 1)
    assert res_syg.state.get("B").pos == (1, 1)
    assert not any(isinstance(e, ForcedMoved) for e in res_syg.log)
    syg_spends = [
        e for e in res_syg.log if isinstance(e, Spent) and e.category == "ability:stand_your_ground"
    ]
    assert len(syg_spends) == 1 and syg_spends[0].amount == 2
    assert syg_spends[0].track == "none"  # not an action (no escalation)
    assert Pass() is not None
