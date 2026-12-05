"""Hold, Aim, Dash-Phase & Avoidance Packet candidate abilities (Commit 3):
Steady Aim, Hold the Line, Ready Poise, Patient Opportunist, Cornered, and Tear Free."""

from __future__ import annotations

import pytest

from stamina_engine.agents.decisions import (
    AimChoice,
    Attack,
    Avoid,
    Holds,
    Move,
    OATake,
    Pass,
    Shoot,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AttackDeclared,
    HoldEnded,
    HoldSet,
    HoldSpent,
    Injured,
    OpportunityDeclared,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import CombatProfile, derive, equipment_for
from stamina_engine.model.equipment import load_table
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


def test_steady_aim_worked_example_from_packet() -> None:
    """Packet worked example: hold 6 on target, shoot longbow (base 4 -> esc 1):
    3 aim steps from hold cost 2 each (spending all 6 held, 0 esc),
    4th aim step from ready costs 2, 5th costs 3 (total ready = 4+2+3 = 9, esc = 3)."""
    field = parse_map("..........\n..........\n..........")
    archer = _profile(
        attrs=Attributes(STR=2, AGI=0, FIN=2),
        cores=("rogue",),
        abilities=("steady_aim",),
        loadouts=(("main", Loadout(armor="none", weapon="longbow", grip="two")),),
    )
    orc = _profile(attrs=Attributes(STR=4))  # 14 HP
    # Round 1: Archer holds 6 on Orc. Round 2: Archer shoots Orc with 5 aims using Steady Aim!
    a_agent = Listed(
        turns=[Pass(), Shoot("O")],  # type: ignore[list-item]
        hold_answers=[Holds({"O": 6}), Holds()],
        aims=[AimChoice(5, use_hold=True)],
    )
    # Wait: TurnCommand expects EndTurn() not Pass() on round 1!
    from stamina_engine.agents.decisions import EndTurn

    a_agent.turns = [EndTurn(), Shoot("O")]
    res = Battle(
        RULES,
        [
            Entrant("A", "A", archer, a_agent, "", (1, 1)),
            Entrant("O", "B", orc, Listed(), "", (7, 1)),
        ],
        Dice(
            {
                "initiative": [12, 12, 1, 1],
                # longbow 1d10 + 1 free aim (FIN 2) + 5 paid aims = 7 rolls
                "attack:A": [3, 1, 1, 1, 1, 1, 1],
                "dying": [10, 10, 10, 10],
            }
        ),
        seed=0,
        round_cap=2,
        check=True,
        field=field,
    ).run()
    shot_spends = [e for e in res.log if isinstance(e, Spent) and e.category == "shot"]
    assert len(shot_spends) == 1
    assert shot_spends[0].parts == (4, 2, 3)  # shot(4), 4th aim(2), 5th aim(3)
    assert shot_spends[0].amount == 9
    hold_spends = [e for e in res.log if isinstance(e, HoldSpent) and e.who == "A"]
    assert len(hold_spends) == 1 and hold_spends[0].tokens == 6
    assert res.state.get("A").holds == {}


def test_hold_the_line_covers_multiple_enemies_and_persists() -> None:
    field = parse_map(".......\n.......\n.......")
    fighter = _profile(
        attrs=Attributes(STR=2, AGI=0, FIN=1),
        cores=("fighter",),
        abilities=("battle_ready", "hard_to_shake", "stand_your_ground", "hold_the_line"),
        loadouts=(("main", Loadout(armor="none", weapon="spear", grip="two")),),
    )
    foe = _profile(attrs=Attributes(STR=2))
    # Fighter holds 3 across entire reach (reach 2).
    # E1 leaves a square in reach and pays 1+3=4; reach_hold stays 3!
    # E2 leaves a square in reach and takes an OA spending 2 from reach_hold (leaving 1)!
    res = Battle(
        RULES,
        [
            Entrant(
                "F",
                "A",
                fighter,
                Listed(hold_answers=[Holds(reach=3)], oas=[OATake("main", 1)]),
                "",
                (3, 1),
            ),
            Entrant(
                "E1",
                "B",
                foe,
                Listed(turns=[Move(((1, 1),))], avoids=[Avoid(("F",))]),
                "",
                (2, 1),
            ),
            Entrant(
                "E2",
                "B",
                foe,
                Listed(turns=[Move(((5, 1),))], avoids=[Avoid(())]),
                "",
                (4, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 8, 8, 4, 4], "attack:F": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(isinstance(e, HoldSet) and e.target == "*" and e.tokens == 3 for e in res.log)
    avoid_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "avoid"]
    assert avoid_spends == [4]  # E1 paid 1 + 3 reach hold
    assert any(isinstance(e, OpportunityDeclared) and e.target == "E2" for e in res.log)
    # 1-step spear OA costs 2 -> spent from reach_hold (3 -> 1 remaining!)
    assert res.state.get("F").reach_hold == 1


def test_hold_the_line_oa_preserves_reach_hold_with_ready_stamina() -> None:
    """Under v0.13.3, Fighter with Hold the Line can spend ready stamina up to base OA cap
    (use_held=0) so the reach hold stays intact at full strength for other enemies."""
    field = parse_map(".......\n.......\n.......")
    fighter = _profile(
        attrs=Attributes(STR=2, AGI=0, FIN=1),  # base OA cap = 2
        cores=("fighter",),
        abilities=("hard_to_shake", "hold_the_line"),
        loadouts=(("main", Loadout(weapon="spear", grip="two", armor="none")),),
    )
    foe = _profile(attrs=Attributes(STR=0, AGI=2, FIN=0))
    res = Battle(
        RULES,
        [
            Entrant(
                "F",
                "A",
                fighter,
                Listed(hold_answers=[Holds(reach=4)], oas=[OATake("main", 1, use_held=0)]),
                "",
                (3, 1),
            ),
            Entrant(
                "E1",
                "B",
                foe,
                Listed(turns=[Move(((1, 1),))], avoids=[Avoid(())]),
                "",
                (2, 1),
            ),
            Entrant(
                "E2",
                "B",
                foe,
                Listed(turns=[Move(((5, 1),))], avoids=[Avoid(("F",))]),
                "",
                (4, 1),
            ),
        ],
        Dice({"initiative": [12, 12, 8, 8, 4, 4], "attack:F": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(isinstance(e, OpportunityDeclared) and e.target == "E1" for e in res.log)
    # Fighter spent 2 ready stamina instead of held stamina -> reach_hold stays 4!
    assert res.state.get("F").reach_hold == 4
    # E2 still had to pay 1 + 4 = 5 to avoid Fighter's intact reach hold!
    avoid_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "avoid"]
    assert avoid_spends == [5]


def test_hold_the_line_in_opening_dash_phase_with_ready_poise() -> None:
    """Multiclass Ready Poise + Hold the Line can set a reach hold during the opening dash phase."""
    field = parse_map(".....\n.....\n.....")
    guard = _profile(
        attrs=Attributes(STR=1, AGI=0, FIN=1, WIL=2),  # Ready Poise cap = 1 + 2 = 3
        cores=("fighter", "monk"),
        abilities=("hard_to_shake", "hold_the_line", "ready_poise"),
        loadouts=(("main", Loadout(weapon="longsword", grip="one", armor="none")),),
    )
    foe = _profile()
    res = Battle(
        RULES,
        [
            Entrant("G", "A", guard, Listed(off_turn=[Holds(reach=3)]), "", (1, 1)),
            Entrant("F", "B", foe, Listed(), "", (2, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(
        isinstance(e, HoldSet) and e.who == "G" and e.target == "*" and e.tokens == 3
        for e in res.log
    )


def test_ready_poise_holds_in_opening_dash_phase_only() -> None:
    field = parse_map(".....\n.....\n.....")
    monk = _profile(
        attrs=Attributes(STR=0, AGI=0, FIN=0, WIL=2),  # 1 + WIL = 3 hold limit in opening phase
        cores=("monk",),
        abilities=("ready_poise",),
        loadouts=(("main", Loadout(armor="none")),),
    )
    foe = _profile()
    m_agent = Listed(off_turn=[Holds({"F": 3})])
    res = Battle(
        RULES,
        [
            Entrant("M", "A", monk, m_agent, "", (1, 1)),
            Entrant("F", "B", foe, Listed(), "", (2, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(isinstance(e, HoldSet) and e.who == "M" and e.tokens == 3 for e in res.log)
    # Ready Poise is non-action: Monk's escalation stayed 0, and holds returned at end of M's turn.
    assert any(isinstance(e, Spent) for e in res.log) is False
    # Over-budget (> 1 + WIL = 3) is rejected by broker!
    with pytest.raises(RulesError, match="dash-held 4"):
        Battle(
            RULES,
            [
                Entrant("M", "A", monk, Listed(off_turn=[Holds({"F": 4})]), "", (1, 1)),
                Entrant("F", "B", foe, Listed(), "", (2, 1)),
            ],
            Dice({"initiative": [12, 12, 1, 1]}),
            seed=0,
            round_cap=1,
            check=True,
            field=field,
        ).run()


def test_patient_opportunist_splits_across_dash_phases_and_sets_holds() -> None:
    field = parse_map(".....\n.....\n.....")
    # Rogue with CUN=2 -> 1 + 2 = 3 shared budget across dash phases!
    # In opening dash phase: holds 1 on F (budget 3 -> 2 remaining).
    # In dash phase after F's turn: makes 1-step dagger attack (cost 1 -> budget 2 -> 1 remaining)!
    rogue = _profile(
        attrs=Attributes(STR=1, AGI=0, FIN=0, CUN=2),
        cores=("rogue",),
        abilities=("quick_hands", "patient_opportunist"),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    foe = _profile(attrs=Attributes(STR=2))
    r_agent = Listed(
        off_turn=[
            Holds({"F": 1}),  # opening phase (1 of 3)
            Pass(),  # end opening bundle
            Attack("F"),  # dash phase after F's turn (1 of 3 -> 2 used)
            Pass(),  # end bundle
        ],
        commit=[1],
    )
    res = Battle(
        RULES,
        [
            Entrant("F", "B", foe, Listed(), "", (2, 1)),
            Entrant("R", "A", rogue, r_agent, "", (1, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:R": [1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(isinstance(e, HoldSet) and e.who == "R" and e.tokens == 1 for e in res.log)
    assert any(isinstance(e, AttackDeclared) and e.attacker == "R" for e in res.log)


def test_cornered_adds_free_final_step_with_escalation() -> None:
    field = parse_map(".....\n.....\n.....")
    holder = _profile(attrs=Attributes(STR=4))  # 14 HP
    barb = _profile(
        attrs=Attributes(STR=1),
        cores=("barbarian",),
        abilities=("tear_free", "cornered"),
        loadouts=(("main", Loadout(armor="none", weapon="dagger", grip="one")),),
    )
    # H holds 2 on B. On B's turn: B uses Cornered, commits 1 paid step (cost 1) -> rolls 2 steps!
    # Escalation becomes 2 (1 paid + 1 free Cornered action), so a follow-up 1-step attack costs 3!
    b_agent = Listed(
        turns=[Attack("H"), Attack("H")],
        uses=[UseAbility("cornered")],
        commit=[1, 1],
    )
    res = Battle(
        RULES,
        [
            Entrant("H", "A", holder, Listed(hold_answers=[Holds({"B": 2})]), "", (1, 1)),
            Entrant("B", "B", barb, b_agent, "", (2, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:B": [1, 1, 1], "dying": [10, 10]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    decls = [e for e in res.log if isinstance(e, AttackDeclared) and e.attacker == "B"]
    assert [d.steps for d in decls] == [2, 1]  # 1st attack got +1 free step
    atk_costs = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "attack"]
    # 1st attack paid 1 (esc 0 -> 1, Cornered esc 1 -> 2); 2nd attack paid 1 + 2 = 3!
    assert atk_costs == [1, 3]


def test_tear_free_pays_oa_avoidance_in_hp_and_breaks_holds() -> None:
    """Packet worked example: STR 2, orc holds 3 -> avoidance costs 1 + 3 = 4.
    Pay 1 HP (covers 2) + 2 stamina, and HP loss ends Barbarian's own active hold."""
    field = parse_map(".......\n.......\n.......")
    orc = _profile(attrs=Attributes(STR=2))
    barb = _profile(
        attrs=Attributes(STR=2, WIL=3),
        cores=("barbarian",),
        abilities=("tear_free", "unshaken"),  # Unshaken must NOT protect Tear Free HP loss!
    )
    from stamina_engine.agents.decisions import EndTurn

    # Round 1: B holds 2 on O, O holds 3 on B. Round 2: B moves away paying 1 HP + 2 stam.
    b_agent = Listed(
        turns=[EndTurn(), Move(((3, 1),))],
        hold_answers=[Holds({"O": 2}), Holds()],
        avoids=[Avoid(("O",), hp_pay=1)],
    )
    o_agent = Listed(hold_answers=[Holds({"B": 3}), Holds()])
    res = Battle(
        RULES,
        [
            Entrant("B", "A", barb, b_agent, "", (2, 1)),
            Entrant("O", "B", orc, o_agent, "", (1, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=2,
        check=True,
        field=field,
    ).run()
    avoid_spends = [e.amount for e in res.log if isinstance(e, Spent) and e.category == "avoid"]
    assert avoid_spends == [2]  # 4 owed - (1 HP * STR 2) = 2 stamina
    inj = [e for e in res.log if isinstance(e, Injured) and e.who == "B"]
    assert len(inj) == 1 and inj[0].damage == 1
    assert any(
        isinstance(e, HoldEnded) and e.who == "B" and e.reason == "injured" for e in res.log
    )
    assert res.state.get("B").holds == {}
