"""Golden tests for packet 0.12.4:
- Monk Poised Guard allowed in armor and with shields (`resources.poised_guard_mode = "armor_tax"`),
  costing `1 + armor tier + 2 for a shield` held stamina per perfect block (stacking, max 2 blocks).
- Universal free-hand unarmed strikes (`defenses.unarmed_free_hand = true`): base 1, `1 + STR`
  damage, reach 1, no damage die, usable for melee attacks and opportunity attacks (the latter
  paid only from held stamina, `defenses.unarmed_oa_held_only = true`) whenever at least one
  hand is free (empty-handed, shield-only, or 1H weapon with empty off-hand),
  without granting melee-weapon Melee Defense (+1 weapon or even Finesse). Two-handed bows,
  two-handed melee weapons, and weapon+shield loadouts have no free hand.
- Backward compatibility of `v0.12.3` (`poised_guard_mode = "unarmored_only"`,
  `unarmed_free_hand = false`).
"""

from stamina_engine.agents.decisions import (
    Attack,
    Avoid,
    EndTurn,
    Holds,
    Move,
    OATake,
    Pass,
    UseAbility,
)
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import (
    AttackRolled,
    HoldSpent,
    OpportunityDeclared,
)
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.grid.threat import body, melee_weapons, threatened_by
from stamina_engine.model.build import Attributes, Build, Loadout, load_build
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, preset

RULES = preset("v0.12.4")
RULES_12_3 = preset("v0.12.3")
OPEN = parse_map("\n".join(["." * 8] * 8))


class Dice:
    def __init__(self, faces: dict[str, list[int]] | None = None) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in (faces or {}).items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([6] * 30))


def test_v0_12_4_settings_and_poised_guard_cost_table() -> None:
    assert BASELINE == "v0.13.3"
    assert equipment_for(RULES) == "v0_12_2"
    assert RULES.defenses.has_free_hand_unarmed()
    assert not RULES_12_3.defenses.has_free_hand_unarmed()

    # Packet 0.12.4 Poised Guard held-stamina cost table: 1 + armor tier + 2 for a shield.
    expected = {
        (0, False): 1,
        (1, False): 2,
        (2, False): 3,
        (3, False): 4,
        (0, True): 3,
        (1, True): 4,
        (2, True): 5,
        (3, True): 6,
    }
    for (armor, shield), cost in expected.items():
        assert RULES.resources.poised_guard_block_cost(armor, shield) == cost

    # Backward compatibility: v0.12.3 allows Poised Guard only when unarmored and shieldless.
    assert RULES_12_3.resources.poised_guard_block_cost(0, False) == 1
    for armor in (1, 2, 3):
        assert RULES_12_3.resources.poised_guard_block_cost(armor, False) is None
    for armor in (0, 1, 2, 3):
        assert RULES_12_3.resources.poised_guard_block_cost(armor, True) is None


def test_armored_and_shielded_poised_guard_in_battle() -> None:
    # Medium armor (tier 2) + shield = 1 + 2 + 2 = 5 held stamina per Poised Guard perfect block.
    monk_build = Build(
        name="armored_monk",
        level=1,
        attributes=Attributes(STR=2, AGI=1, FIN=1),
        loadouts=(
            ("main", Loadout(weapon="longsword", grip="one", off_hand="shield", armor="medium")),
        ),
        cores=("monk",),
    )
    monk_p = derive(monk_build, RULES)
    foe_p = derive(load_build("l1_sample"), RULES)

    # Monk goes first, ends turn holding 6 on Foe (enough for 1 block at cost 5, not 2 at cost 10).
    # Foe rolls 4 + 5 = 9 damage. Monk takes 1 Poised Guard perfect block (5 held) + 1 normal
    # perfect block (1 ready, non-escalating) -> blocks 8, armor 2 soaks 1 -> 0 HP lost, so the
    # remaining 1 held stamina stays active on Foe.
    monk_agent = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"F": 6})],
        uses=[UseAbility("poised_guard_1")],
        block_answers=[Blocks(perfect=2, grazing=0)],
    )
    foe_agent = Listed(
        turns=[Attack("M"), EndTurn()],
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
    # Exactly 5 held stamina was spent for 1 Poised Guard perfect block (leaving 1 held),
    # and poised_guard_2 (cost 10) was not offered with 6 held stamina.
    spent = [e for e in res.log if isinstance(e, HoldSpent) and e.who == "M"]
    assert len(spent) == 1 and spent[0].tokens == 5
    assert b.state.get("M").holds == {"F": 1}
    from stamina_engine.agents.decisions import AbilityRequest

    pg_reqs = [
        r
        for r in monk_agent.requests
        if isinstance(r, AbilityRequest) and r.window == "before_blocks"
    ]
    assert len(pg_reqs) == 1 and [o.name for o in pg_reqs[0].options] == ["poised_guard_1"]

    # Same build under v0.12.3: Poised Guard is not offered when wearing armor/shield.
    monk_p_123 = derive(monk_build, RULES_12_3)
    foe_p_123 = derive(load_build("l1_sample"), RULES_12_3)
    b_123 = Battle(
        RULES_12_3,
        [
            Entrant(
                "M",
                "red",
                monk_p_123,
                Listed(turns=[EndTurn()], hold_answers=[Holds({"F": 6})], block_answers=[Blocks()]),
            ),
            Entrant(
                "F",
                "blue",
                foe_p_123,
                Listed(turns=[Attack("M"), EndTurn()], commit=[1], off_turn=[Pass()]),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:F": [4]}),
        seed=0,
        round_cap=1,
        check=True,
    )
    res_123 = b_123.run()
    assert not any(isinstance(e, HoldSpent) and e.who == "M" for e in res_123.log)


def test_unarmed_free_hand_derivation_and_threat() -> None:
    # 1. Empty-handed caster: gets unarmed (base 1, 1 + STR = 1, reach 1, no dice, no weapon MD).
    caster = derive(load_build("l1_caster_unarmed"), RULES).main
    assert caster.unarmed is not None
    assert caster.unarmed.base == 1
    assert caster.unarmed.reach == 1
    assert caster.unarmed.damage.dice == ()
    assert caster.unarmed.damage.flat == 1
    assert str(caster.unarmed.damage) == "1"
    # Base MD 2 only (AGI 1 -> 0, FIN 1 -> 0, no weapon MD).
    assert caster.melee_defense == 2
    assert len(melee_weapons(caster)) == 1
    assert (3, 2) in threatened_by(OPEN, RULES.grid, body("C", "red", (2, 2), caster, True))

    # Even Finesse 4 with empty hands still gets NO melee-weapon MD (+1) or even-FIN MD (+2).
    unarmed_fin = derive(
        Build(
            name="unarmed_fin4",
            level=1,
            attributes=Attributes(STR=2, FIN=4),
            loadouts=(("main", Loadout(armor="none")),),
            budget="ignore",
        ),
        RULES,
    ).main
    assert unarmed_fin.melee_defense == 2  # base 2 only; unarmed doesn't grant weapon/FIN MD
    assert unarmed_fin.unarmed is not None
    assert unarmed_fin.unarmed.damage.flat == 3  # 1 + STR(2)

    # 2. Shield-only (1 free hand): gets unarmed AND shield MD (+1 at STR 2).
    shield_only = derive(
        Build(
            name="shield_only",
            level=1,
            attributes=Attributes(STR=2),
            loadouts=(("main", Loadout(off_hand="shield", armor="none")),),
        ),
        RULES,
    ).main
    assert shield_only.unarmed is not None
    assert shield_only.melee_defense == 3  # base 2 + shield 1

    # 3. 1H weapon with empty off-hand: gets main weapon AND unarmed.
    one_hand = derive(
        Build(
            name="one_hand_free",
            level=1,
            attributes=Attributes(STR=2, FIN=0),
            loadouts=(("main", Loadout(weapon="longsword", grip="one", armor="none")),),
        ),
        RULES,
    ).main
    assert one_hand.weapon is not None and one_hand.unarmed is not None
    assert len(melee_weapons(one_hand)) == 2

    # 4. 2H bow, 2H greatsword, and 1H weapon + shield: NO free hand -> unarmed is None.
    archer_bow = derive(load_build("l1_archer"), RULES).loadout("bow")
    assert archer_bow.unarmed is None
    assert melee_weapons(archer_bow) == ()
    bow_body = body("A", "red", (2, 2), archer_bow, True)
    assert threatened_by(OPEN, RULES.grid, bow_body) == frozenset()

    greatsword = derive(load_build("l1_greatsword"), RULES).main
    assert greatsword.unarmed is None
    sample = derive(load_build("l1_sample"), RULES).main
    assert sample.unarmed is None

    # 5. Backward compatibility: v0.12.3 empty-handed caster has no unarmed strike and no threat.
    caster_123 = derive(load_build("l1_caster_unarmed"), RULES_12_3).main
    assert caster_123.unarmed is None
    assert melee_weapons(caster_123) == ()


def test_unarmed_melee_attack_and_no_unarmed_oa_without_hold() -> None:
    # Unarmed combatant (STR 2 -> 3 flat damage per step, no damage die) attacks. The mover
    # leaves its reach first: with no stamina held on it, an unarmed OA can't be paid
    # (defenses.unarmed_oa_held_only), so there's no OA and nothing to avoid.
    brawler_p = derive(
        Build(
            name="brawler",
            level=1,
            attributes=Attributes(STR=2, FIN=0),
            loadouts=(("main", Loadout(armor="none")),),
        ),
        RULES,
    )
    mover_p = derive(load_build("l1_caster_unarmed"), RULES)
    mover = Listed(
        turns=[Move(((3, 2),)), Move(((2, 2),)), EndTurn()],
        block_answers=[Blocks(), Blocks()],
        off_turn=[Pass(), Pass()],
    )
    b = Battle(
        RULES,
        [
            Entrant("M", "blue", mover_p, mover, "main", (2, 2)),
            Entrant(
                "B",
                "red",
                brawler_p,
                Listed(
                    turns=[Attack("M"), EndTurn()],
                    commit=[2],
                    off_turn=[Pass(), Pass()],
                ),
                "main",
                (1, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res = b.run()
    assert not [e for e in res.log if isinstance(e, OpportunityDeclared)]
    assert not [r for r in mover.requests if type(r).__name__ == "AvoidOA"]
    rolls = [e for e in res.log if isinstance(e, AttackRolled) and e.attacker == "B"]
    assert len(rolls) == 1
    assert rolls[0].faces == () and rolls[0].total == 6 and rolls[0].crit_dice == 0


def test_unarmed_oa_paid_only_from_held_stamina() -> None:
    # B (unarmed) goes first and holds 1 on M. M then leaves B's reach without avoiding:
    # B's unarmed OA is paid entirely from the hold (1 step, base 1), not from ready stamina.
    brawler_p = derive(
        Build(
            name="brawler",
            level=1,
            attributes=Attributes(STR=2, FIN=1),
            loadouts=(("main", Loadout(armor="none")),),
        ),
        RULES,
    )
    mover_p = derive(load_build("l1_caster_unarmed"), RULES)
    brawler = Listed(
        turns=[EndTurn()],
        hold_answers=[Holds({"M": 1})],
        oas=[OATake("unarmed", 1)],
        off_turn=[Pass(), Pass()],
    )
    b = Battle(
        RULES,
        [
            Entrant("B", "red", brawler_p, brawler, "main", (1, 2)),
            Entrant(
                "M",
                "blue",
                mover_p,
                Listed(
                    turns=[Move(((3, 2),)), EndTurn()],
                    avoids=[Avoid()],
                    block_answers=[Blocks()],
                    off_turn=[Pass(), Pass()],
                ),
                "main",
                (2, 2),
            ),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=OPEN,
    )
    res = b.run()
    oa_requests = [r for r in brawler.requests if type(r).__name__ == "TakeOA"]
    assert len(oa_requests) == 1
    # Only one step fits: 1 held stamina, and neither ready stamina nor the 1 + odd FIN cap
    # (2 at FIN 1, which would otherwise allow 1 + 2 = 3 for two steps) applies unarmed.
    (option,) = oa_requests[0].options
    assert option.weapon == "unarmed" and len(option.quotes) == 1
    oas = [e for e in res.log if isinstance(e, OpportunityDeclared)]
    assert len(oas) == 1 and oas[0].weapon == "unarmed" and oas[0].steps == 1
    assert [e for e in res.log if isinstance(e, HoldSpent)]
