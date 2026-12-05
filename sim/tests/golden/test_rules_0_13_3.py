"""Golden tests for Packet 0.13.3:
- Held vs ready stamina spend choice on opportunity attacks (`opportunity.hold_spend_order`)
- Explicit OA outcome events: OpportunityDeclared, OpportunityDeclined, OpportunityUnavailable
"""

import pytest

from stamina_engine.agents.decisions import (
    Attack,
    Avoid,
    EndTurn,
    Holds,
    Move,
    OATake,
    Pass,
    Shoot,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    HoldSet,
    HoldSpent,
    OpportunityDeclared,
    OpportunityDeclined,
    OpportunityProvoked,
    OpportunityUnavailable,
    Spent,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout
from stamina_engine.model.derive import derive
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
