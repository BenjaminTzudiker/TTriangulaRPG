"""Golden tests for packet 0.12.3:
- Downed (incapacitated/dead) creatures don't block squares (`grid.bodies = "open"`):
  active creatures can move through, stop in, and be forced into a downed creature's square,
  while active creatures still cannot stop in or be forced into another active creature's square
  (even if a downed body shares it).
- Full stamina visibility stays public (`information.stamina = "public"`).
- Odd Intelligence core-ability multiclass discount shelved (`resources.core_discount = "none"`),
  while even Intelligence bonus AP remains active.
- Backward compatibility of `v0.12.2` (`grid.bodies = "passable"`,
  `resources.core_discount = "odd_intelligence"`).
"""

import pytest

from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import RulesError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.timeline import place_everyone
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.grid.pathing import Passage
from stamina_engine.grid.threat import Body, blocked_squares, can_pass
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.rules.ruleset import BASELINE, RuleSet, preset

RULES = preset("v0.12.3")
RULES_12_2 = preset("v0.12.2")
OPEN = parse_map("\n".join(["." * 8] * 8))


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([6] * 30))


def _battle(rules: RuleSet) -> Battle:
    p = derive(load_build("l1_sample"), rules)
    entrants = [
        Entrant("A", "red", p, Listed(), "main", (2, 2)),
        Entrant("B", "blue", p, Listed(), "main", (3, 2)),
        Entrant("C", "blue", p, Listed(), "main", (4, 2)),
    ]
    b = Battle(rules, entrants, Dice(), seed=0, round_cap=1, check=True, field=OPEN)
    place_everyone(b)
    for c in b.state.combatants:
        assert c.pos is not None
    return b


def test_v0_12_3_settings_and_visibility() -> None:
    assert BASELINE == "v0.13.4"
    assert equipment_for(RULES) == "v0_12_2"
    assert RULES.grid.body_mode() == "open"
    assert not RULES.grid.bodies_block_stop()
    assert RULES.information.stamina_visibility() == "public"
    assert RULES_12_2.grid.body_mode() == "passable"
    assert RULES_12_2.grid.bodies_block_stop()


def test_v0_12_3_odd_int_core_discount_shelved() -> None:
    # Under v0.12.3, core cost is always 1 + owned regardless of Intelligence.
    for intelligence in (0, 1, 2, 3, 5, 6):
        assert [RULES.resources.core_cost(owned, intelligence) for owned in range(4)] == [
            1,
            2,
            3,
            4,
        ]
    # Even Intelligence bonus AP (10/40/70, 20/50/80, 30/60/90) is preserved.
    assert RULES.resources.ability_budget(10, 0) == 4
    assert RULES.resources.ability_budget(10, 2) == 5
    assert RULES.resources.ability_budget(20, 4) == 9
    # Backward compatibility: v0.12.2 keeps the odd-INT core discount.
    assert [RULES_12_2.resources.core_cost(owned, 1) for owned in range(4)] == [1, 1, 2, 3]
    assert [RULES_12_2.resources.core_cost(owned, 3) for owned in range(4)] == [1, 1, 1, 2]
    assert [RULES_12_2.resources.core_cost(owned, 5) for owned in range(4)] == [1, 1, 1, 1]


def test_downed_square_open_in_pathing_and_stop_and_force_move() -> None:
    downed = Body("D", "blue", (3, 2), (), active=False)
    living = Body("L", "red", (4, 2), (1,), active=True)
    bodies = (Body("A", "red", (2, 2), (1,), active=True), downed, living)

    assert can_pass(RULES.grid, "red", downed)
    no_entry, no_stop = blocked_squares(RULES.grid, "A", "red", bodies)
    assert (3, 2) not in no_entry and (3, 2) not in no_stop
    assert (4, 2) not in no_entry and (4, 2) in no_stop
    passage = Passage.for_mover(RULES.grid, "A", "red", bodies)
    assert (3, 2) not in passage.no_stop

    # Under v0.12.2, downed squares remain no_stop.
    _, no_stop_122 = blocked_squares(RULES_12_2.grid, "A", "red", bodies)
    assert (3, 2) in no_stop_122

    # Active creature can stop on a downed creature's square in v0.12.3.
    b = _battle(RULES)
    a, down, c = b.state.get("A"), b.state.get("B"), b.state.get("C")
    b.ops.injure(down, down.hp)
    assert not down.active
    b.ops.start_turn(a)
    b.ops.move_to(a, (3, 2), "free")
    b.ops.end_move(a)
    assert a.pos == (3, 2) and down.pos == (3, 2)

    # Another active creature still cannot be forced onto (3, 2) while A is active there,
    # nor can an active ally stop on (3, 2) even though a downed body shares it.
    with pytest.raises(RulesError):
        b.ops.force_move(c, (3, 2), by="A")
    # Move A to (4, 1) (distance 1 to both (4, 2) and (3, 2)) so forcing C to (3, 2) isn't closer.
    b.ops.start_turn(a)
    b.ops.move_to(a, (4, 1), "free")
    b.ops.end_move(a)
    # An active creature CAN be forced into a downed square once no active creature is there.
    b.ops.force_move(c, (3, 2), by="A")
    assert c.pos == (3, 2) and down.pos == (3, 2)
    # Active ally passing through (3, 2) while A1 is active there: stopping raises RulesError.
    p = derive(load_build("l1_sample"), RULES)
    b_ally = Battle(
        RULES,
        [
            Entrant("A1", "red", p, Listed(), "main", (2, 2)),
            Entrant("A2", "red", p, Listed(), "main", (1, 2)),
            Entrant("D", "blue", p, Listed(), "main", (3, 2)),
        ],
        Dice(),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    place_everyone(b_ally)
    a1, a2, d = b_ally.state.get("A1"), b_ally.state.get("A2"), b_ally.state.get("D")
    b_ally.ops.injure(d, d.hp)
    b_ally.ops.start_turn(a1)
    b_ally.ops.move_to(a1, (3, 2), "free")
    b_ally.ops.end_move(a1)
    b_ally.ops.start_turn(a2)
    b_ally.ops.move_to(a2, (2, 2), "free")
    b_ally.ops.move_to(a2, (3, 2), "free")
    with pytest.raises(RulesError):
        b_ally.ops.end_move(a2)


def test_v0_12_2_still_blocks_stopping_and_forced_move_onto_downed() -> None:
    b = _battle(RULES_12_2)
    a, down = b.state.get("A"), b.state.get("B")
    b.ops.injure(down, down.hp)
    assert not down.active
    b.ops.start_turn(a)
    b.ops.move_to(a, (3, 2), "free")
    with pytest.raises(RulesError):
        b.ops.end_move(a)
    # Also cannot force another creature into downed square in v0.12.2.
    b2 = _battle(RULES_12_2)
    a2, down2, c2 = b2.state.get("A"), b2.state.get("B"), b2.state.get("C")
    b2.ops.injure(down2, down2.hp)
    b2.ops.start_turn(a2)
    b2.ops.move_to(a2, (3, 1), "free")
    b2.ops.move_to(a2, (4, 1), "free")
    b2.ops.end_move(a2)
    with pytest.raises(RulesError, match="occupied square"):
        b2.ops.force_move(c2, (3, 2), by="A")
    assert a2.pos == (4, 1)
