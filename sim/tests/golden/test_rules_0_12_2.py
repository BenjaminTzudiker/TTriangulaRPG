"""Golden tests for packet 0.12.2:
- Baseline promotion (`v0.12.2`, equipment table `v0_12_2`) and Sample Character
- Base Melee Defense raised from 1 to 2 (Ledger DF-1); Base Ranged Defense stays 1
- Melee weapon flat damage bonuses equal to weapon base cost (+1 dagger/shortsword,
  +2 longsword/spear, +3 greatsword/greataxe; bows and shields unchanged; Ledger EQ-2)
- Attack Procedure worked example (`Example: Melee Attack`) under v0.12.2
- Scaled armor dash costs: +1 stamina per dash (base 2) in medium armor and +2 stamina per
  dash (base 3) in heavy armor; light/unarmored stays base 1; free movement unchanged
  (Ledger EQ-1)
- Base maximum HP raised from 8 to 10 (10 + 2 per even STR: 10–16) paired with lowering
  maximum stamina base from 6 to 4 (4 + current HP + round(Level/5)), keeping full-HP and
  equal-injury stamina pools unchanged (Ledger CR-1, CR-2)
- Backward compatibility of `v0.12.1` (MD base 1, no melee flat bonus, dash extra 0/0/0/1,
  HP base 8, stamina base 6)
"""

from stamina_engine.agents.decisions import Attack, EndTurn, Move, Pass
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import AttackRolled, Injured, Spent
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import Attributes, Build, Loadout, load_build
from stamina_engine.model.derive import CombatProfile, derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import Pricing, Trackers
from stamina_engine.rules.ruleset import BASELINE, RuleSet, preset

RULES = preset("v0.12.2")
RULES_12_1 = preset("v0.12.1")
RULES_12_0 = preset("v0.12.0")
OPEN = parse_map("\n".join(["." * 12] * 12))


class Dice:
    def __init__(self, faces: dict[str, list[int]]) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in faces.items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([6] * 30))


def profile(build: str | Build, rules: RuleSet = RULES) -> CombatProfile:
    b = load_build(build) if isinstance(build, str) else build
    return derive(b, rules)


# --- Baseline, Equipment Table & Sample Character ------------------------------------


def test_baseline_equipment_and_sample_character_v0_12_2() -> None:
    """Matches Packet 0.12.2: Sample Character and automatic equipment selection."""
    assert BASELINE == "v0.13.5"
    assert equipment_for(RULES) == "v0_12_2"
    assert equipment_for(RULES_12_1) == "v0_12_1"
    assert equipment_for(RULES_12_0) == "v0_12"

    p = profile("l1_sample")
    lo = p.main
    assert (p.hp_max, p.stamina_max, p.recovery, p.strain_max) == (12, 16, 4, 0)
    assert (lo.melee_defense, lo.ranged_defense, lo.armor) == (4, 2, 2)
    assert (lo.movement, lo.squares_per_purchase) == (6, 2)
    assert (lo.armor_action_extra, lo.armor_dash_extra) == (0, 1)
    assert lo.initiative_bonus == 0
    assert lo.oa_cap == 2
    assert lo.weapon is not None
    assert (lo.weapon.name, lo.weapon.grip, lo.weapon.base, str(lo.weapon.damage)) == (
        "longsword",
        "one",
        2,
        "1d8 + 5",
    )
    assert [f for f in range(1, 9) if RULES.crit.is_crit(f, 8, lo.weapon.crit_widen)] == [7, 8]

    # v0.12.1 keeps HP 10, MD 3, longsword 1d8 + 3, and medium armor dash extra 0.
    p121 = profile("l1_sample", RULES_12_1)
    assert (p121.hp_max, p121.stamina_max) == (10, 16)
    assert (p121.main.melee_defense, p121.main.ranged_defense) == (3, 2)
    assert p121.main.armor_dash_extra == 0
    assert p121.main.weapon is not None and str(p121.main.weapon.damage) == "1d8 + 3"


def test_base_hp_10_and_constant_stamina_v0_12_2() -> None:
    """Base HP rises 8 -> 10 (10 + 2 per even STR: 10..16) and Max Stamina base drops 6 -> 4,
    so full-HP and equal-injury stamina pools match v0.12.1 at every level and 1 HP still stays
    strictly above recovery."""
    r122, r121 = RULES.resources, RULES_12_1.resources
    assert [r122.hp_max(s) for s in range(7)] == [10, 10, 12, 12, 14, 14, 16]
    assert [r121.hp_max(s) for s in range(7)] == [8, 8, 10, 10, 12, 12, 14]

    for level in (1, 5, 30, 99):
        for s in range(7):
            hp122, hp121 = r122.hp_max(s), r121.hp_max(s)
            assert r122.max_stamina(hp122, level) == r121.max_stamina(hp121, level)
            # Identical max stamina after any cumulative injury D < hp121.
            for injury in range(hp121):
                assert r122.max_stamina(hp122 - injury, level) == r121.max_stamina(
                    hp121 - injury, level
                )
        # Even at 1 HP, max stamina stays strictly above stamina recovery.
        assert r122.max_stamina(1, level) > r122.recovery(level)


# --- Base Melee Defense 2, Base Ranged Defense Stays 1 (Ledger DF-1) -----------------


def test_base_melee_defense_2_ranged_stays_1() -> None:
    """Base MD rises from 1 to 2 across unarmed, melee and ranged loadouts; Base RD stays 1."""
    unarmed = Build(
        "unarmed",
        1,
        Attributes(),
        (("main", Loadout(weapon=None, grip="one", armor="none")),),
    )
    p_u = profile(unarmed)
    p_u_121 = profile(unarmed, RULES_12_1)
    assert (p_u.main.melee_defense, p_u.main.ranged_defense) == (2, 1)
    assert (p_u_121.main.melee_defense, p_u_121.main.ranged_defense) == (1, 1)

    armed = Build(
        "armed",
        1,
        Attributes(STR=2, AGI=2, FIN=2),
        (("main", Loadout(weapon="longsword", grip="one", armor="medium", off_hand="shield")),),
        budget="ignore",
    )
    p_a = profile(armed)
    p_a_121 = profile(armed, RULES_12_1)
    # 2 base + 1 weapon + 1 even FIN + 1 even AGI (capped at even STR 1) + 1 shield = 6
    assert p_a.main.melee_defense == 6
    assert p_a_121.main.melee_defense == 5
    # 1 base + 1 even AGI + 1 shield = 3 (unchanged)
    assert p_a.main.ranged_defense == p_a_121.main.ranged_defense == 3

    archer = profile("l1_archer")
    archer_121 = profile("l1_archer", RULES_12_1)
    bow_lo = archer.loadout("bow")
    bow_lo_121 = archer_121.loadout("bow")
    assert bow_lo.melee_defense == bow_lo_121.melee_defense + 1
    assert bow_lo.ranged_defense == bow_lo_121.ranged_defense


# --- Melee Weapon Flat Damage Bonuses, Bows & Shields Unchanged (Ledger EQ-2) --------


def test_melee_weapon_flat_damage_bonuses_and_unchanged_bows_shields() -> None:
    """Every melee weapon gains +base flat damage in v0_12_2; bows and shields stay identical
    to v0_12_1, and weapon properties / spear two-handed reach are preserved."""
    t122 = load_table("v0_12_2")
    t121 = load_table("v0_12_1")

    melee_specs = [
        ("dagger", "one", 1, "1d4 + 2", frozenset({"quick-draw", "light"}), 1),
        ("shortsword", "one", 1, "1d6 + 2", frozenset({"quick-draw", "light"}), 1),
        ("longsword", "one", 2, "1d8 + 5", frozenset(), 1),
        ("longsword", "two", 2, "1d10 + 5", frozenset(), 1),
        ("spear", "one", 2, "1d8 + 5", frozenset(), 1),
        ("spear", "two", 2, "1d8 + 5", frozenset(), 2),
        ("greatsword", "two", 3, "1d12 + 8", frozenset(), 1),
        ("greataxe", "two", 3, "2d6 + 9", frozenset(), 1),
    ]
    attrs = Attributes(STR=2, AGI=1, FIN=1)
    for wname, grip, base, expected_dmg, expected_props, expected_reach in melee_specs:
        w122 = t122.weapon(wname)
        w121 = t121.weapon(wname)
        assert w122.base == base
        assert w122.properties == expected_props
        assert w122.reach_for(grip) == expected_reach
        assert w122.damage(grip).flat == w121.damage(grip).flat + base

        b = Build(
            f"test_{wname}_{grip}",
            1,
            attrs,
            (("main", Loadout(weapon=wname, grip=grip, armor="light")),),
        )
        p122 = profile(b, RULES)
        p121 = profile(b, RULES_12_1)
        assert p122.main.weapon is not None and p121.main.weapon is not None
        assert str(p122.main.weapon.damage) == expected_dmg
        assert p122.main.weapon.damage.flat == p121.main.weapon.damage.flat + base

    # Bows are unchanged from v0_12_1.
    for bow_name in ("shortbow", "longbow", "warbow", "superheavy_warbow"):
        assert t122.weapon(bow_name) == t121.weapon(bow_name)

    # Shield tiered Strength requirements are unchanged from v0_12_1.
    assert t122.shield("shield") == t121.shield("shield")
    assert (t122.shield("shield").ranged_strength, t122.shield("shield").melee_strength) == (1, 2)


# --- Packet 0.12.2 Worked Example: Melee Attack --------------------------------------


def test_melee_attack_worked_example_v0_12_2() -> None:
    """Reproduces Packet 0.12.2: Attack Procedure -> Example: Melee Attack verbatim."""
    pricing = Pricing(RULES)
    q1 = pricing.melee_attack(base=2, steps=2)
    assert q1.parts == (2, 3) and q1.total == 5

    # Attacking again on the same turn: steps cost 2 + 2 = 4, then 2 + 3 = 5.
    t2 = Trackers(actions_this_turn=q1.advances)
    q2 = pricing.melee_attack(base=2, steps=2, trackers=t2)
    assert q2.parts == (4, 5) and q2.total == 9

    # Rolls 6 and 3 with 1d8 + 5 -> 19 damage, 0 crits, vs orc MD 5, armor 1.
    assert (6 + 5) + (3 + 5) == 19
    for perfect, grazing, cost, injury in [
        (4, 0, 10, 0),
        (3, 1, 7, 0),
        (2, 2, 5, 1),
        (2, 1, 4, 4),
    ]:
        assert pricing.blocks(perfect, grazing).total == cost
        out = resolve(
            damage=19,
            crit_dice=0,
            defense=5,
            armor=1,
            blocks=Blocks(perfect, grazing),
            rules=RULES,
        )
        assert out.injury == injury

    # With a critical die: rolls 7 and 3 -> 20 damage, 1 crit (ignores 1 armor -> 0).
    assert (7 + 5) + (3 + 5) == 20
    c0 = resolve(damage=20, crit_dice=1, defense=5, armor=1, blocks=Blocks(4, 0), rules=RULES)
    c3 = resolve(damage=20, crit_dice=1, defense=5, armor=1, blocks=Blocks(2, 2), rules=RULES)
    assert c0.injury == 0 and c3.injury == 3

    # End-to-end Battle check for the critical-die line (2 perfect + 2 grazing -> 3 HP).
    orc = Build(
        "orc",
        1,
        Attributes(STR=2, AGI=2, FIN=2),
        (("main", Loadout(weapon="longsword", grip="one", armor="light")),),
        budget="ignore",
    )
    # Orc MD = 2 base + 1 weapon + 1 even FIN + 1 even AGI = 5; light armor = 1.
    p_orc = profile(orc)
    assert (p_orc.main.melee_defense, p_orc.main.armor) == (5, 1)

    fighter_agent = Listed(turns=[Attack("O"), EndTurn()], commit=[2])
    orc_agent = Listed(block_answers=[Blocks(2, 2)])
    dice = Dice({"init:F": [12, 12], "init:O": [1, 1], "attack:F": [7, 3]})
    result = Battle(
        RULES,
        [
            Entrant("F", "red", profile("l1_sample"), fighter_agent),
            Entrant("O", "blue", p_orc, orc_agent),
        ],
        dice,
        seed=1,
        round_cap=1,
        check=True,
    ).run()
    rolls = [e for e in result.log if isinstance(e, AttackRolled)]
    injuries = [e for e in result.log if isinstance(e, Injured)]
    assert len(rolls) == 1 and (rolls[0].total, rolls[0].crit_dice) == (20, 1)
    assert len(injuries) == 1 and (injuries[0].who, injuries[0].damage) == ("O", 3)


# --- Scaled Armor Dash Costs 1 / 2 / 3 (Ledger EQ-1) ---------------------------------


def test_armor_dash_costs_1_2_3_and_stacking() -> None:
    """Light/unarmored dash base 1, medium base 2 (+1), heavy base 3 (+2); free movement is
    unchanged, and dash extra stacks with Strength-shortfall action tax and escalation."""
    for armor, req, expected_122, expected_121 in [
        ("none", 0, 0, 0),
        ("light", 0, 0, 0),
        ("medium", 1, 1, 0),
        ("heavy", 3, 2, 1),
    ]:
        b = Build(
            f"a_{armor}",
            1,
            Attributes(STR=req, AGI=1),
            (("main", Loadout(weapon="longsword", grip="one", armor=armor)),),
            budget="ignore",
        )
        p122 = profile(b, RULES)
        p121 = profile(b, RULES_12_1)
        assert p122.main.armor_dash_extra == expected_122
        assert p121.main.armor_dash_extra == expected_121
        assert p122.main.armor_action_extra == 0
        # Free movement is unchanged across all armor tiers (5 + odd AGI 1 = 6).
        assert p122.main.movement == p121.main.movement == 6

    # On-turn dash pricing in Battle: AGI 1 => free move 6, 2 squares per dash.
    # Moving 10 squares uses 6 free + 2 dashes (4 squares).
    path_2_dashes = tuple((x, 5) for x in range(1, 11))
    dummy = Build("dummy", 1, Attributes(), (("main", Loadout(weapon=None, armor="none")),))

    cases = [
        # (armor, str_val, expected_1st_dash, expected_2nd_dash)
        ("light", 0, 1, 2),  # base 1, then 1+1
        ("medium", 1, 2, 3),  # base 2, then 2+1
        ("medium", 0, 3, 4),  # base 2 + 1 STR short, then +1 esc
        ("heavy", 3, 3, 4),  # base 3, then 3+1
        ("heavy", 1, 5, 6),  # base 3 + 2 STR short, then +1 esc
    ]
    for armor, str_val, first_cost, second_cost in cases:
        mover = Build(
            f"m_{armor}_{str_val}",
            1,
            Attributes(STR=str_val, AGI=1),
            (("main", Loadout(weapon="dagger", grip="one", armor=armor)),),
            budget="ignore",
        )
        res = Battle(
            RULES,
            [
                Entrant(
                    "M",
                    "red",
                    profile(mover),
                    Listed(turns=[Move(path_2_dashes), EndTurn()]),
                    pos=(0, 5),
                ),
                Entrant("D", "blue", profile(dummy), Listed(), pos=(11, 11)),
            ],
            Dice({"init:M": [12, 12], "init:D": [1, 1]}),
            seed=1,
            field=OPEN,
            round_cap=1,
            check=True,
        ).run()
        spends = [
            e
            for e in res.log
            if isinstance(e, Spent) and e.who == "M" and e.category == "extra_move"
        ]
        assert [s.amount for s in spends] == [first_cost, second_cost]

    # Off-turn dash in a dash phase uses the same armor dash base (2 in medium, 3 in heavy)
    # and does NOT add dash extra to a melee attack action.
    for armor, str_val, dash_cost, attack_cost in [
        ("medium", 1, 2, 2),  # medium dash 2, dagger (base 1) + 1 esc = 2
        ("medium", 0, 3, 3),  # medium short 1: dash 3, dagger (base 1) + 1 short + 1 esc = 3
        ("heavy", 3, 3, 2),  # heavy dash 3, dagger (base 1) + 1 esc = 2
    ]:
        runner = Build(
            f"r_{armor}_{str_val}",
            1,
            Attributes(STR=str_val, AGI=1),
            (("main", Loadout(weapon="dagger", grip="one", armor=armor)),),
            budget="ignore",
        )
        # Opening dash phase before D's turn: R dashes 1 square into reach of D, then on R's
        # turn attacks D with dagger (escalation is 1 from the off-turn dash).
        res = Battle(
            RULES,
            [
                Entrant(
                    "R",
                    "red",
                    profile(runner),
                    Listed(
                        off_turn=[Move(((1, 5),)), Pass()],
                        turns=[Attack("D"), EndTurn()],
                        commit=[1],
                    ),
                    pos=(0, 5),
                ),
                Entrant("D", "blue", profile(dummy), Listed(turns=[EndTurn()]), pos=(2, 5)),
            ],
            Dice({"init:D": [12, 12], "init:R": [1, 1], "attack:R": [1]}),
            seed=1,
            field=OPEN,
            round_cap=1,
            check=True,
        ).run()
        move_spends = [
            e
            for e in res.log
            if isinstance(e, Spent) and e.who == "R" and e.category == "off_turn_move"
        ]
        atk_spends = [
            e for e in res.log if isinstance(e, Spent) and e.who == "R" and e.category == "attack"
        ]
        assert len(move_spends) == 1 and move_spends[0].amount == dash_cost
        assert len(atk_spends) == 1 and atk_spends[0].amount == attack_cost
