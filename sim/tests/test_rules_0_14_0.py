"""Comprehensive deterministic tests for Packet v0.14.0 rules, builds, spells, and mechanics."""

from dataclasses import replace

import pytest

from stamina_engine.abilities.tree import tree_schema
from stamina_engine.agents.decisions import (
    Attack,
    AttackBarrier,
    Avoid,
    CastSpell,
    DropSustain,
    EndTurn,
    ForceMove,
    Holds,
    Move,
    OATake,
    Pass,
    SustainKeep,
    UnshakenKeep,
    UseAbility,
)
from stamina_engine.agents.listed import Listed as ListedAgent
from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.core.rng import Streams
from stamina_engine.engine.battle import Battle, BattleResult, Entrant
from stamina_engine.engine.events import (
    AttackResolved,
    AttackRolled,
    BarrierCreated,
    BarrierDamaged,
    BarrierDestroyed,
    Collapsed,
    Drew,
    DyingRolled,
    EscalationAdded,
    ForcedMoved,
    Injured,
    MentalResolved,
    OpportunityDeclared,
    SpellDeclared,
    SpellSustainEnded,
    SpellSustainSuppressed,
    UnshakenPreserved,
)
from stamina_engine.grid.battlefield import Battlefield, parse_map
from stamina_engine.model.build import (
    Attributes,
    Build,
    Loadout,
    ability_cost,
    skill_point_cost,
    validate,
)
from stamina_engine.model.derive import CombatProfile, derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.model.state import Status, incap_hp_threshold, min_active_hp
from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import Quote, Track
from stamina_engine.rules.ruleset import RuleSet, preset
from stamina_engine.spells.catalog import (
    ACTIVE_SPELLS_V0_14_0,
    COMBAT_SPELLS,
    SHELVED_CATEGORIES_V0_14_0,
    SHELVED_SPELLS_V0_14_0,
)

RULES = preset("v0.14.0")
RULES_ALL = RULES.with_(resources=replace(RULES.resources, spell_catalog="all"))
TABLE = load_table(equipment_for(RULES))

OPEN_MAP = parse_map(
    "\n".join(
        [
            "#############",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#############",
        ]
    ),
    "test_open",
)


def _profile(
    name: str,
    *,
    level: int = 20,
    attrs: Attributes | None = None,
    cores: tuple[str, ...] = ("wizard",),
    abilities: tuple[str, ...] = (),
    spells: tuple[str, ...] = (),
    utility_spells: tuple[str, ...] = (),
    sp_attrs: Attributes | None = None,
    loadout: Loadout | None = None,
    budget: str = "ignore",
    rules: RuleSet = RULES,
) -> CombatProfile:
    b = Build(
        name=name,
        level=level,
        attributes=attrs or Attributes(INT=4),
        loadouts=(("main", loadout or Loadout(armor="none")),),
        cores=cores,
        abilities=abilities,
        budget=budget,
        spells=spells,
        utility_spells=utility_spells,
        sp_attributes=sp_attrs or Attributes(),
    )
    if budget == "check":
        validate(b, rules, TABLE)
    return derive(b, rules, TABLE)


def _run_battle(
    entrants: list[Entrant],
    *,
    field: Battlefield | None = OPEN_MAP,
    round_cap: int = 4,
    seed: int = 7,
    rules: RuleSet = RULES,
) -> BattleResult:
    b = Battle(
        rules, entrants, Streams(seed), seed=seed, round_cap=round_cap, check=True, field=field
    )
    return b.run()


# --- 1. Progression, Keystones, SP, 6-Tier Trees, Martial Artist ---------------------


def test_v0_14_0_progression_keystones_and_sp() -> None:
    res = RULES.resources
    # v0.14.0 digit table: AP on 1/4/7 (gaps 3,3,4), EP on 0/2/6/9; L0 = 5 EP / 0 AP,
    # L1 = 5 EP / 1 AP, L99 = 44 EP / 30 AP.
    assert [res.expertise_budget(lv) for lv in (0, 1, 2, 6, 9, 10, 20, 99)] == [
        5,
        5,
        6,
        7,
        8,
        9,
        13,
        44,
    ]
    assert [res.ability_budget(lv, intelligence=0) for lv in (0, 1, 2, 4, 7, 10, 11, 20, 99)] == [
        0,
        1,
        1,
        2,
        3,
        3,
        4,
        6,
        30,
    ]
    # Even INT bonus AP: 0/30/60/90 (INT 2+), 10/40/70 (INT 4+), 20/50/80 (INT 6).
    assert res.ability_budget(1, intelligence=2) == 2  # level 0 INT + level 1 base
    assert res.ability_budget(10, intelligence=4) == 3 + 2  # base(1,4,7)=3 + (0,10)=2
    assert res.ability_budget(20, intelligence=6) == 6 + 3  # base 6 + (0,10,20)=3

    # Odd INT non-core Keystone exemption: cores never exempt; first odd(INT) non-core
    # Keystones cost 1 AP and don't escalate.
    assert res.total_keystone_cost(cores=1, non_core_keystones=1, intelligence=0) == 3
    assert res.total_keystone_cost(cores=1, non_core_keystones=1, intelligence=1) == 2
    assert res.total_keystone_cost(cores=2, non_core_keystones=0, intelligence=5) == 3
    assert res.total_keystone_cost(cores=1, non_core_keystones=2, intelligence=3) == 3

    # SP budget (25 + digits 3/5/8) and 1/2/4/8 curve.
    assert res.skill_point_budget(1) == 25
    assert res.skill_point_budget(10) == 28
    assert [res.sp_attribute_cost(r) for r in range(5)] == [0, 1, 3, 7, 15]

    # Caster Core grants 2 free Tier-1 spell categories (+ 1 SP per extra combat/utility spell).
    b = Build(
        "wiz",
        level=1,
        attributes=Attributes(INT=2, AGI=1, FIN=1),
        loadouts=(("main", Loadout(armor="none")),),
        cores=("wizard",),
        abilities=("basic_blasts", "sustained_wards"),
        spells=("fire_bolt", "mage_ward"),
        utility_spells=("light",),
        sp_attributes=Attributes(INT=2, WIL=1),  # 3 + 1 = 4 SP
    )
    validate(b, RULES, TABLE)
    assert ability_cost(b.cores, RULES, b.attributes.INT, b.abilities) == 1
    assert skill_point_cost(b, RULES) == 4 + 0 + 1  # attrs(4) + extra spells(0) + utility(1)

    # A 3rd Tier-1 category still costs 1 AP (2 AP total with Wizard Core).
    b3 = replace(b, abilities=("basic_blasts", "sustained_wards", "close_aoe"))
    validate(b3, RULES, TABLE)
    assert ability_cost(b3.cores, RULES, b3.attributes.INT, b3.abilities) == 2

    # Cleric is shelved in v0.14.0 preset, but still validates under spell_catalog="all".
    cl1 = Build(
        "cl1",
        level=1,
        attributes=Attributes(STR=1, WIL=2, AGI=1),
        loadouts=(("main", Loadout(armor="light")),),
        cores=("cleric",),
        abilities=("basic_blessings", "words_of_command"),
        spells=("bless", "compel_step"),
    )
    with pytest.raises(ConfigError, match="shelved"):
        validate(cl1, RULES, TABLE)
    validate(cl1, RULES_ALL, TABLE)
    assert ability_cost(cl1.cores, RULES_ALL, cl1.attributes.INT, cl1.abilities) == 1

    # Tier-2 Wizard unlocks cost 1 AP each (no free T2 grants); T3+ unlock placeholders under "all".
    w_t2_one = (
        "basic_blasts",
        "sustained_wards",
        "area_blasts",
    )
    w_t2_two = (*w_t2_one, "aegis")
    assert ability_cost(("wizard",), RULES, 2, w_t2_one) == 2  # Core(1)+Area Blasts(1)
    assert ability_cost(("wizard",), RULES, 2, w_t2_two) == 3  # +1 AP for Aegis
    w_t3 = (
        "basic_blasts",
        "basic_wards",
        "wizard_tier2_unlock",
        "focused_rays",
        "wizard_tier3_unlock",
        "area_blasts",
    )
    assert ability_cost(("wizard",), RULES_ALL, 2, w_t3) == 5

    # Reject over-budget SP.
    over_sp = replace(b, sp_attributes=Attributes(STR=4, AGI=4))  # 30 SP > 25
    with pytest.raises(BudgetError):
        validate(over_sp, RULES, TABLE)


def test_six_tier_shifts_and_martial_artist_v0_14_0() -> None:
    # Monk: Martial Artist is T2 unlock; Ready Poise is T3 unlock; Release the Breath is T4.
    monk_bad = Build(
        "m_bad",
        level=20,
        attributes=Attributes(FIN=3, AGI=2),
        loadouts=(("main", Loadout(armor="none")),),
        cores=("monk",),
        abilities=("ready_poise",),  # missing T2 unlock (martial_artist)
    )
    with pytest.raises(ConfigError):
        validate(monk_bad, RULES, TABLE)

    monk_ok = Build(
        "m_ok",
        level=20,
        attributes=Attributes(FIN=3, AGI=2, STR=1),
        loadouts=(("main", Loadout(armor="none")),),
        cores=("monk",),
        abilities=("martial_artist", "ready_poise", "release_the_breath"),
    )
    validate(monk_ok, RULES, TABLE)
    p = derive(monk_ok, RULES, TABLE)
    # v0.14.0 Martial Artist: 1d4 + 1 + max(STR, FIN), unarmed_oa_free=True (no AGI bonus).
    assert p.main.unarmed is not None
    assert p.main.unarmed.damage.flat == 4  # 1 base + max(STR=1, FIN=3)
    assert p.main.unarmed_oa_free is True

    # Barbarian: Brawler at T2 unlock, Tear Free at T3, Unbroken at T4, Cornered at T5.
    barb_bad = Build(
        "b_bad",
        level=20,
        attributes=Attributes(STR=3, AGI=2),
        loadouts=(("main", Loadout(armor="light")),),
        cores=("barbarian",),
        abilities=("brawler", "tear_free", "cornered"),  # missing T4 unlock (unbroken)
    )
    with pytest.raises(ConfigError, match="Unbroken"):
        validate(barb_bad, RULES, TABLE)

    barb_ok = Build(
        "b_ok",
        level=20,
        attributes=Attributes(STR=3, AGI=2),
        loadouts=(("main", Loadout(armor="light")),),
        cores=("barbarian",),
        abilities=("brawler", "tear_free", "unbroken", "cornered"),
    )
    validate(barb_ok, RULES, TABLE)


# --- 2. Mental Defense, Mental Armor, Armor Spell Tax, War Caster --------------------


def test_mental_defense_mental_armor_and_casting_gear() -> None:
    # Mental Defense = 3 + even(WIL), Mental Armor stacks Iron/Clear/Guarded Mind to 3.
    b = Build(
        "mind",
        level=40,
        attributes=Attributes(WIL=4, INT=3, CUN=3),
        loadouts=(("main", Loadout(armor="none")),),
        cores=("wizard",),
        abilities=("iron_mind", "clear_mind", "guarded_mind"),
        budget="ignore",
    )
    p = derive(b, RULES, TABLE)
    assert p.main.mental_defense == 5  # 3 + even(4)
    assert p.main.mental_armor == 3  # Iron + Clear + Guarded Mind
    assert p.main.hold_resilience == 2  # odd(4)

    # Armor spell tax: light=+1, medium=+2, heavy=+3; Armored + Frontline Casting stack.
    gish_heavy = Build(
        "gish",
        level=30,
        attributes=Attributes(STR=3, FIN=3, INT=2, WIL=1),
        loadouts=(
            ("twoh", Loadout(weapon="greatsword", grip="two", armor="heavy")),
            ("board", Loadout(weapon="longsword", grip="one", off_hand="shield", armor="medium")),
        ),
        cores=("fighter", "cleric"),
        abilities=(
            "battle_ready",
            "war_caster",
            "armored_casting",
            "cleric_tier2_unlock",
            "frontline_casting",
        ),
        budget="ignore",
    )
    pg = derive(gish_heavy, RULES_ALL, TABLE)
    assert pg.loadout("twoh").spell_armor_tax == 1  # heavy(3) - 2 = 1
    assert pg.loadout("twoh").casting_free_hands == 2  # War Caster FIN 3 2H rider
    assert pg.loadout("board").spell_armor_tax == 0  # medium(2) - 2 = 0
    assert pg.loadout("board").casting_free_hands == 1  # weapon freed, shield occupies off-hand


# --- 3. Odd-WIL Hold Resilience & Reworked Unshaken ----------------------------------


def test_will_hold_resilience_and_reworked_unshaken() -> None:
    # Monk with WIL 3 -> hold_resilience=2; reworked Unshaken keeps up to 3 held stamina.
    monk_p = _profile(
        "monk",
        level=20,
        attrs=Attributes(WIL=3, AGI=6, INT=2),
        cores=("monk", "wizard"),
        abilities=("martial_artist", "ready_poise", "unshaken", "sustained_wards"),
        spells=("mage_ward",),
        loadout=Loadout(armor="none"),
    )
    atk_p = _profile(
        "atk",
        level=20,
        attrs=Attributes(STR=3, FIN=2),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
    )
    # 1) Blocks(1, 0) leaves >2 HP injury (> WIL 3 resilience 2, < 10 HP down),
    # triggering reworked UnshakenKeep to keep Mage Ward (3) while dropping the 2 hold.
    monk_agent = ListedAgent(
        turns=[CastSpell("mage_ward", targets=("M",)), EndTurn(), EndTurn()],
        hold_answers=[Holds({"A": 2}), Holds()],
        block_answers=[Blocks(1, 0), Blocks(1, 0)],
        unshaken_keeps=[UnshakenKeep(sustains=("M:mage_ward:1",))],
    )
    atk_agent = ListedAgent(turns=[Attack("M"), EndTurn()], commit=[1])
    res = _run_battle(
        [
            Entrant("M", "M", monk_p, monk_agent, pos=(5, 4)),
            Entrant("A", "A", atk_p, atk_agent, pos=(6, 4)),
        ],
        round_cap=2,
        seed=11,
    )
    unshaken_evts = [e for e in res.log if isinstance(e, UnshakenPreserved)]
    assert unshaken_evts, "Expected UnshakenPreserved event when Monk took >2 HP damage"
    assert unshaken_evts[0].kept == 3
    assert unshaken_evts[0].dropped == 2

    # 2) Blocking down to <=2 HP: odd-WIL resilience keeps all holds without Unshaken.
    monk_res_agent = ListedAgent(
        turns=[CastSpell("mage_ward", targets=("M",)), EndTurn()],
        hold_answers=[Holds({"A": 2})],
        block_answers=[Blocks(2, 0)],
    )
    atk_res_agent = ListedAgent(turns=[Attack("M"), EndTurn()], commit=[1])
    res_kept = _run_battle(
        [
            Entrant("M", "M", monk_p, monk_res_agent, pos=(5, 4)),
            Entrant("A", "A", atk_p, atk_res_agent, pos=(6, 4)),
        ],
        round_cap=1,
        seed=11,
    )
    assert not any(isinstance(e, SpellSustainEnded) for e in res_kept.log)
    assert not any(isinstance(e, UnshakenPreserved) for e in res_kept.log)


# --- 4. Sustain Lifecycle & Precast --------------------------------------------------


def test_sustain_precast_midturn_drop_and_eot_drop() -> None:
    wiz_p = _profile(
        "wiz",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=("basic_wards",),
        spells=("mage_ward", "warding_shell"),
        rules=RULES_ALL,
    )
    foe_p = _profile("foe", attrs=Attributes(STR=1), cores=("fighter",), rules=RULES_ALL)
    # Precast Mage Ward (3 sustain), cast Warding Shell (4 sustain), drop Mage Ward mid-turn
    # (returns to parked), then drop Warding Shell at EOT Step 1 (returns to ready).
    wiz_agent = ListedAgent(
        turns=[
            CastSpell("warding_shell", targets=("W",)),
            DropSustain("W:mage_ward:1"),
            EndTurn(),
            EndTurn(),
        ],
        sustain_keeps=[SustainKeep(drop=("W:warding_shell:2",)), SustainKeep()],
    )
    foe_agent = ListedAgent(turns=[EndTurn(), EndTurn()])
    res = _run_battle(
        [
            Entrant("W", "W", wiz_p, wiz_agent, pos=(3, 4), precast_spells=("mage_ward",)),
            Entrant("F", "F", foe_p, foe_agent, pos=(10, 4)),
        ],
        round_cap=1,
        seed=5,
        rules=RULES_ALL,
    )
    ended = [e for e in res.log if isinstance(e, SpellSustainEnded)]
    by_id = {e.sustain_id: e for e in ended}
    assert by_id["W:mage_ward:1"].returned_to_ready is False
    assert by_id["W:warding_shell:2"].returned_to_ready is True


# --- 5. Variable-Step Bolts & Scorching Ray (Concentrated + Split) -------------------


def test_bolts_and_scorching_ray_split() -> None:
    wiz_p = _profile(
        "wiz",
        attrs=Attributes(INT=4, FIN=2),
        cores=("wizard",),
        abilities=("basic_blasts", "wizard_tier2_unlock", "focused_rays"),
        spells=("fire_bolt", "acid_bolt", "scorching_ray"),
        rules=RULES_ALL,
    )
    f1_p = _profile(
        "f1",
        attrs=Attributes(STR=6, AGI=4),
        cores=("fighter",),
        loadout=Loadout(armor="medium"),
        rules=RULES_ALL,
    )
    f2_p = _profile(
        "f2",
        attrs=Attributes(STR=6, AGI=4),
        cores=("fighter",),
        loadout=Loadout(armor="medium"),
        rules=RULES_ALL,
    )
    wiz_agent = ListedAgent(
        turns=[
            CastSpell("fire_bolt", targets=("F1",), aims=1),
            EndTurn(),
            CastSpell("acid_bolt", targets=("F1",), steps=1),
            EndTurn(),
            CastSpell("scorching_ray", split_targets=("F1", "F2", "F1"), stat_ray=1),
            EndTurn(),
        ]
    )
    f1_agent = ListedAgent(turns=[EndTurn()] * 4, block_answers=[Blocks(2, 0)] * 8)
    f2_agent = ListedAgent(turns=[EndTurn()] * 4, block_answers=[Blocks(2, 0)] * 8)
    res = _run_battle(
        [
            Entrant("W", "W", wiz_p, wiz_agent, pos=(2, 4)),
            Entrant("F1", "F", f1_p, f1_agent, pos=(6, 4)),
            Entrant("F2", "F", f2_p, f2_agent, pos=(6, 5)),
        ],
        round_cap=3,
        seed=13,
        rules=RULES_ALL,
    )
    decls = [e.spell for e in res.log if isinstance(e, SpellDeclared)]
    assert "fire_bolt" in decls
    assert "acid_bolt" in decls
    assert "scorching_ray" in decls
    resolved = [e for e in res.log if isinstance(e, AttackResolved)]
    assert len(resolved) >= 4


# --- 6. AoE Evocation, Evocation Specialist, Push & Flashfire ------------------------


def test_aoe_evoker_specialist_push_and_flashfire() -> None:
    wiz_p = _profile(
        "evoker",
        level=60,
        attrs=Attributes(INT=4, FIN=2),
        cores=("wizard",),
        abilities=(
            "evocation_specialist",
            "basic_blasts",
            "close_aoe",
            "wizard_tier2_unlock",
            "focused_rays",
            "wizard_tier3_unlock",
            "area_blasts",
            "wizard_tier4_unlock",
            "quickened_blasts",
        ),
        spells=(
            "burning_hands",
            "thunderwave",
            "lightning_line",
            "fireball",
            "shatterburst",
            "flashfire",
        ),
        rules=RULES_ALL,
    )
    ally_p = _profile(
        "ally",
        level=60,
        attrs=Attributes(STR=6, AGI=2),
        cores=("fighter",),
        loadout=Loadout(armor="medium"),
        rules=RULES_ALL,
    )
    foe_p = _profile(
        "foe",
        level=60,
        attrs=Attributes(STR=6, AGI=2),
        cores=("fighter",),
        loadout=Loadout(armor="medium"),
        rules=RULES_ALL,
    )
    wiz_agent = ListedAgent(
        turns=[
            CastSpell("fireball", center=(6, 4), evoker_protect=("AL",)),
            EndTurn(),
            CastSpell("flashfire", center=(6, 4), evoker_protect=("AL",)),
            EndTurn(),
            CastSpell("shatterburst", center=(6, 4), evoker_protect=("AL",)),
            EndTurn(),
        ],
        force_moves=[ForceMove((7, 4)), ForceMove((8, 4))],
    )
    ally_agent = ListedAgent(turns=[EndTurn()] * 4, block_answers=[Blocks(2, 0)] * 4)
    foe_agent = ListedAgent(turns=[EndTurn()] * 4, block_answers=[Blocks(3, 0)] * 4)
    res = _run_battle(
        [
            Entrant("W", "A", wiz_p, wiz_agent, pos=(2, 4)),
            Entrant("AL", "A", ally_p, ally_agent, pos=(5, 4)),
            Entrant("F", "F", foe_p, foe_agent, pos=(6, 4)),
        ],
        round_cap=3,
        seed=17,
        rules=RULES_ALL,
    )
    decls = [e.spell for e in res.log if isinstance(e, SpellDeclared)]
    assert decls[:2] == ["fireball", "flashfire"]
    # Ally blocked with Evoker +INT (4) RD bonus, taking less injury than F.
    ally_res = [e for e in res.log if isinstance(e, AttackResolved) and e.target == "AL"]
    foe_res = [e for e in res.log if isinstance(e, AttackResolved) and e.target == "F"]
    assert ally_res and foe_res
    assert ally_res[0].injury < foe_res[0].injury


# --- 7. Abjuration Specialist, Spellbreak, and Force Wall ----------------------------


def test_abjurer_ally_ward_suppression_arcane_shield_spellbreak_and_force_wall() -> None:
    abj_p = _profile(
        "abj",
        attrs=Attributes(INT=3),
        cores=("wizard",),
        abilities=(
            "abjuration_specialist",
            "basic_wards",
            "wizard_tier2_unlock",
            "aegis",
            "wizard_tier3_unlock",
            "barriers",
        ),
        spells=("mage_ward", "arcane_shield", "spellbreak", "force_wall"),
        rules=RULES_ALL,
    )
    ally_p = _profile("ally", attrs=Attributes(STR=2, AGI=2), cores=("fighter",), rules=RULES_ALL)
    evk_p = _profile(
        "evk",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=("basic_blasts",),
        spells=("fire_bolt",),
        rules=RULES_ALL,
    )
    # R1: EV is at dist 8 (> Range 6) from AB, but target AL is at dist 1 (<= Range 6) from AB:
    # revised Spellbreak triggers because the target is within Range 6 (and EV is visible)!
    # R2: Ally leaves INT=3 leash -> Mage Ward is suppressed without ending Sustain.
    abj_agent = ListedAgent(
        turns=[CastSpell("mage_ward", targets=("AL",)), EndTurn(), EndTurn()],
        uses=[UseAbility("spellbreak"), UseAbility("arcane_shield:AL")],
    )
    ally_agent = ListedAgent(
        turns=[
            EndTurn(),
            Move(((4, 4), (5, 4), (6, 4), (7, 4))),  # dist 5 from Abjurer (2,4) > INT 3
            EndTurn(),
        ],
        block_answers=[Blocks(0, 0)] * 4,
    )
    evk_agent = ListedAgent(
        turns=[CastSpell("fire_bolt", targets=("AL",)), EndTurn(), EndTurn()]
    )
    res = _run_battle(
        [
            Entrant("AB", "A", abj_p, abj_agent, pos=(2, 4)),
            Entrant("AL", "A", ally_p, ally_agent, pos=(3, 4)),
            Entrant("EV", "B", evk_p, evk_agent, pos=(10, 4)),
        ],
        round_cap=2,
        seed=23,
        rules=RULES_ALL,
    )
    decls = [e.spell for e in res.log if isinstance(e, SpellDeclared)]
    assert "mage_ward" in decls
    assert "spellbreak" in decls
    assert "arcane_shield" in decls
    assert any(isinstance(e, SpellSustainSuppressed) for e in res.log)


def test_force_wall_attack_and_shatter() -> None:
    abj_p = _profile(
        "abj",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=(
            "basic_wards",
            "wizard_tier2_unlock",
            "aegis",
            "wizard_tier3_unlock",
            "barriers",
        ),
        spells=("force_wall",),
        rules=RULES_ALL,
    )
    # High FIN 6 gives guaranteed/frequent crits on Greatsword (1d10+3+2*STR = 1d10+11):
    # Force Wall (24 HP, Armor 3, Sustain 4) is immune to crits, so a 1-step swing deals at most
    # 10 + 11 - 3 = 18 HP (cannot 1-shot!) and two 2-step swings cleanly shatter it.
    brute_p = _profile(
        "brute",
        attrs=Attributes(STR=4, FIN=6),
        cores=("fighter",),
        loadout=Loadout(weapon="greatsword", grip="two", armor="none"),
        rules=RULES_ALL,
    )
    abj_agent = ListedAgent(
        turns=[
            CastSpell("force_wall", wall_cells=((5, 3), (5, 4), (5, 5))),
            EndTurn(),
            EndTurn(),
        ]
    )
    brute_agent = ListedAgent(
        turns=[
            AttackBarrier("wall:1", steps=1),
            EndTurn(),
            AttackBarrier("wall:1", steps=2),
            EndTurn(),
        ]
    )
    res = _run_battle(
        [
            Entrant("AB", "A", abj_p, abj_agent, pos=(2, 4)),
            Entrant("BR", "B", brute_p, brute_agent, pos=(6, 4)),
        ],
        round_cap=2,
        seed=19,
        rules=RULES_ALL,
    )
    created = [e for e in res.log if isinstance(e, BarrierCreated)]
    damaged = [e for e in res.log if isinstance(e, BarrierDamaged)]
    assert created and created[0].hp == 24
    # First 1-step swing (even with FIN 6 crits) cannot exceed non-crit max (10 + 11 - 3 = 18).
    assert damaged and 0 < damaged[0].damage <= 18
    assert damaged[0].hp_after >= 6
    assert any(isinstance(e, BarrierDestroyed) for e in res.log)
    assert any(isinstance(e, SpellSustainEnded) and e.reason == "shattered" for e in res.log)


def test_revised_v0_14_0_spells_thunderwave_shatterburst_bless_and_spellbreak_aoe() -> None:
    """Verify the 5 revised spells active in v0.14.0: Thunderwave (No OA + 1d8+2+STAT),
    Shatterburst (2d8+2+STAT, Piercing 2), Bless (+STAT min +2), and Spellbreak on AoE center."""
    # 1) Thunderwave: adjacent to a melee fighter, provokes NO OA, deals 1d8+2+STAT, pushes 1 sq.
    evk_p = _profile(
        "evk",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=(
            "close_aoe",
            "wizard_tier2_unlock",
            "focused_rays",
            "wizard_tier3_unlock",
            "area_blasts",
        ),
        spells=("thunderwave", "shatterburst"),
        rules=RULES_ALL,
    )
    guard_p = _profile(
        "guard",
        attrs=Attributes(STR=6, FIN=2),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="heavy"),
        rules=RULES_ALL,
    )
    evk_tw = ListedAgent(
        turns=[CastSpell("thunderwave"), EndTurn()],
        force_moves=[ForceMove((7, 4))],
    )
    guard_tw = ListedAgent(
        turns=[EndTurn()],
        oas=[OATake("main", 1)],
        block_answers=[Blocks(0, 0)],
    )
    res_tw = _run_battle(
        [
            Entrant("EV", "A", evk_p, evk_tw, pos=(5, 4)),
            Entrant("GD", "B", guard_p, guard_tw, pos=(6, 4)),
        ],
        round_cap=1,
        seed=7,
        rules=RULES_ALL,
    )
    assert not any(isinstance(e, OpportunityDeclared) for e in res_tw.log)
    tw_roll = next(e for e in res_tw.log if isinstance(e, AttackRolled) and e.attacker == "EV")
    assert 7 <= tw_roll.total <= 14  # 1d8 + 2 + INT(4)
    assert any(isinstance(e, ForcedMoved) and e.who == "GD" for e in res_tw.log)

    # 2) Shatterburst (2d8+2+STAT, Piercing 2) against Heavy Armor (Armor 3 -> effective Armor 1).
    evk_sb = ListedAgent(
        turns=[CastSpell("shatterburst", center=(6, 4)), EndTurn()],
        force_moves=[ForceMove((7, 4))],
    )
    guard_sb = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    res_sb = _run_battle(
        [
            Entrant("EV", "A", evk_p, evk_sb, pos=(4, 4)),
            Entrant("GD", "B", guard_p, guard_sb, pos=(6, 4)),
        ],
        round_cap=1,
        seed=7,
        rules=RULES_ALL,
    )
    sb_roll = next(e for e in res_sb.log if isinstance(e, AttackRolled) and e.attacker == "EV")
    sb_res = next(e for e in res_sb.log if isinstance(e, AttackResolved) and e.target == "GD")
    assert sb_res.armor_applied <= 1  # Armor 3 - Piercing 2 = 1 (0 if crit)
    assert sb_roll.total >= 8  # min 2 + 2 + 4

    # 3) Bless: +STAT (min +2) damage once per attack — +2 at WIL 1, +4 at WIL 4.
    for wil_val, expected_add in ((1, 2), (4, 4)):
        cl_p = _profile(
            f"cl_{wil_val}",
            attrs=Attributes(WIL=wil_val, STR=2),
            cores=("cleric",),
            abilities=("basic_blessings",),
            spells=("bless",),
            loadout=Loadout(weapon="shortsword", grip="one", armor="none"),
            rules=RULES_ALL,
        )
        foe_p = _profile("foe", attrs=Attributes(STR=1), cores=("fighter",), rules=RULES_ALL)
        res_plain = _run_battle(
            [
                Entrant(
                    "CL",
                    "A",
                    cl_p,
                    ListedAgent(turns=[Attack("F"), EndTurn()], commit=[1]),
                    pos=(5, 4),
                ),
                Entrant(
                    "F",
                    "B",
                    foe_p,
                    ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)]),
                    pos=(6, 4),
                ),
            ],
            round_cap=1,
            seed=11,
            rules=RULES_ALL,
        )
        res_blessed = _run_battle(
            [
                Entrant(
                    "CL",
                    "A",
                    cl_p,
                    ListedAgent(turns=[Attack("F"), EndTurn()], commit=[1]),
                    pos=(5, 4),
                    precast_spells=("bless",),
                ),
                Entrant(
                    "F",
                    "B",
                    foe_p,
                    ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)]),
                    pos=(6, 4),
                ),
            ],
            round_cap=1,
            seed=11,
            rules=RULES_ALL,
        )
        r_plain = next(
            e for e in res_plain.log if isinstance(e, AttackResolved) and e.attacker == "CL"
        )
        r_bless = next(
            e for e in res_blessed.log if isinstance(e, AttackResolved) and e.attacker == "CL"
        )
        assert r_bless.damage - r_plain.damage == expected_add

    # 4) Spellbreak on AoE center: enemy EV at dist 9 (> 6) casts Fireball centered at (7, 4)
    # (dist 5 <= 6 from AB at (2, 4)) -> Spellbreak triggers and protects ally AL!
    abj_p = _profile(
        "abj",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=("basic_wards", "wizard_tier2_unlock", "aegis"),
        spells=("spellbreak",),
        rules=RULES_ALL,
    )
    evk_fb_p = _profile(
        "evk_fb",
        attrs=Attributes(INT=4),
        cores=("wizard",),
        abilities=(
            "basic_blasts",
            "wizard_tier2_unlock",
            "focused_rays",
            "wizard_tier3_unlock",
            "area_blasts",
        ),
        spells=("fireball",),
        rules=RULES_ALL,
    )
    ally_p = _profile("ally", attrs=Attributes(STR=2, AGI=2), cores=("fighter",), rules=RULES_ALL)
    res_aoe_sb = _run_battle(
        [
            Entrant(
                "AB",
                "A",
                abj_p,
                ListedAgent(turns=[EndTurn()], uses=[UseAbility("spellbreak")]),
                pos=(2, 4),
            ),
            Entrant(
                "AL",
                "A",
                ally_p,
                ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)]),
                pos=(7, 4),
            ),
            Entrant(
                "EV",
                "B",
                evk_fb_p,
                ListedAgent(turns=[CastSpell("fireball", center=(7, 4)), EndTurn()]),
                pos=(11, 4),
            ),
        ],
        round_cap=1,
        seed=31,
        rules=RULES_ALL,
    )
    sb_decls = [
        e for e in res_aoe_sb.log if isinstance(e, SpellDeclared) and e.spell == "spellbreak"
    ]
    assert sb_decls and "AL" in sb_decls[0].targets


# --- 8. Cleric Buffs, Auras, Spirit Guardians & Mental Defense Spells ----------------


def test_cleric_bless_aura_spirit_guardians_and_guiding_bolt() -> None:
    cleric_p = _profile(
        "cleric",
        attrs=Attributes(WIL=4),
        cores=("cleric",),
        abilities=(
            "basic_blessings",
            "radiant_strikes",
            "cleric_tier2_unlock",
            "radiant_judgment",
            "aegis_prayers",
            "cleric_tier3_unlock",
            "wrath",
            "consecration",
        ),
        spells=(
            "bless",
            "guiding_ward",
            "sacred_flame",
            "radiant_smite",
            "guiding_bolt",
            "bolster_resolve",
            "spirit_guardians",
            "aura_of_protection",
        ),
        rules=RULES_ALL,
    )
    foe_p = _profile("foe", attrs=Attributes(STR=2), cores=("fighter",), rules=RULES_ALL)
    cleric_agent = ListedAgent(
        turns=[
            CastSpell("spirit_guardians"),
            EndTurn(),
            CastSpell("guiding_bolt", targets=("F",)),
            EndTurn(),
        ]
    )
    # Foe enters Aura 2 at (6,4) on R1 (entry trigger) and starts inside Aura 2 on R2.
    foe_agent = ListedAgent(
        turns=[Move(((7, 4), (6, 4))), EndTurn(), EndTurn()],
        block_answers=[Blocks(0, 0)] * 6,
    )
    res = _run_battle(
        [
            Entrant("CL", "A", cleric_p, cleric_agent, pos=(4, 4)),
            Entrant("F", "B", foe_p, foe_agent, pos=(8, 4)),
        ],
        round_cap=2,
        seed=3,
        rules=RULES_ALL,
    )
    hits_on_f = [e for e in res.log if isinstance(e, AttackResolved) and e.target == "F"]
    assert len(hits_on_f) >= 2


def test_mental_defense_rebuke_dazzling_rebuke_and_compel_step() -> None:
    cleric_p = _profile(
        "cleric",
        attrs=Attributes(WIL=6),
        cores=("cleric",),
        abilities=("words_of_command", "cleric_tier2_unlock", "radiant_judgment"),
        spells=("rebuke", "compel_step", "dazzling_rebuke"),
        rules=RULES_ALL,
    )
    ally_p = _profile(
        "ally",
        attrs=Attributes(STR=2, FIN=2),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
        rules=RULES_ALL,
    )
    foe_p = _profile("foe", attrs=Attributes(STR=2, WIL=0), cores=("fighter",), rules=RULES_ALL)
    # Cleric WIL 6 casts Rebuke (+2 esc, no Free Move), Compel Step (5+ OA step), Dazzling Rebuke.
    cleric_agent = ListedAgent(
        turns=[
            CastSpell("rebuke", targets=("F",)),
            EndTurn(),
            CastSpell("compel_step", targets=("F",)),
            EndTurn(),
            CastSpell("dazzling_rebuke", targets=("F",)),
            EndTurn(),
        ],
        force_moves=[ForceMove((7, 4))],
    )
    ally_agent = ListedAgent(turns=[EndTurn()] * 4, oas=[OATake("main", 1)])
    foe_agent = ListedAgent(turns=[EndTurn()] * 4, block_answers=[Blocks(0, 0)] * 6)
    res = _run_battle(
        [
            Entrant("CL", "A", cleric_p, cleric_agent, pos=(4, 4)),
            Entrant("AL", "A", ally_p, ally_agent, pos=(6, 3)),  # adjacent to F for OA
            Entrant("F", "B", foe_p, foe_agent, pos=(6, 4)),
        ],
        round_cap=3,
        seed=29,
        rules=RULES_ALL,
    )
    m_res = [e for e in res.log if isinstance(e, MentalResolved)]
    assert {e.spell for e in m_res} == {"rebuke", "compel_step", "dazzling_rebuke"}
    assert any(isinstance(e, EscalationAdded) and e.source == "rebuke" for e in res.log)
    assert any(isinstance(e, ForcedMoved) and e.who == "F" for e in res.log)
    assert any(isinstance(e, OpportunityDeclared) and e.attacker == "AL" for e in res.log)


def test_mental_armor_reduces_mental_spell_unblocked() -> None:
    cleric_p = _profile(
        "cleric",
        attrs=Attributes(WIL=2),
        cores=("cleric",),
        abilities=("words_of_command",),
        spells=("compel_step",),
    )
    no_arm = _profile("f0", attrs=Attributes(WIL=0), cores=("fighter",))
    with_arm = _profile(
        "f1",
        attrs=Attributes(WIL=0),
        cores=("fighter",),
        abilities=("iron_mind", "clear_mind", "guarded_mind"),
    )
    c0 = ListedAgent(
        turns=[CastSpell("compel_step", targets=("F",)), EndTurn()],
        force_moves=[ForceMove((7, 4)), ForceMove((8, 4))],
    )
    f0 = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    r0 = _run_battle(
        [Entrant("CL", "A", cleric_p, c0, pos=(4, 4)), Entrant("F", "B", no_arm, f0, pos=(6, 4))],
        round_cap=1,
        seed=42,
    )
    c1 = ListedAgent(
        turns=[CastSpell("compel_step", targets=("F",)), EndTurn()],
        force_moves=[ForceMove((7, 4)), ForceMove((8, 4))],
    )
    f1 = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    r1 = _run_battle(
        [Entrant("CL", "A", cleric_p, c1, pos=(4, 4)), Entrant("F", "B", with_arm, f1, pos=(6, 4))],
        round_cap=1,
        seed=42,
    )
    m0 = next(e for e in r0.log if isinstance(e, MentalResolved))
    m1 = next(e for e in r1.log if isinstance(e, MentalResolved))
    assert m1.unblocked == max(0, m0.unblocked - 3)


def test_caster_dagger_free_sheathe_and_emergency_quick_draw() -> None:
    """A caster with a Quick-Draw dagger loadout (`main`, MD 3) and `hands` (MD 2) free-sheathes
    to cast a 2H spell, then emergency Quick-Draws the dagger in Step-4 Reactions when attacked
    in melee to raise MD from 2 -> 3 before blocking."""
    from stamina_engine.agents.scripted import make_agent
    from stamina_engine.model.build import load_build

    evk_p = derive(load_build("l20_evoker"), RULES, TABLE)
    ftr_p = derive(load_build("l20_fighter"), RULES, TABLE)
    assert evk_p.loadout("main").melee_defense == 3
    assert evk_p.loadout("hands").melee_defense == 2

    # Start Evoker empty-handed ("hands", MD 2) next to a Fighter who swings with a 2-step attack.
    # TacticalAgent must perform the Step-4 Quick-Draw to "main" (dagger, MD 3) before blocking!
    evk_agent = make_agent("tactical_v2", RULES)
    ftr_agent = ListedAgent(turns=[Attack("EV"), EndTurn()], commit=[2])
    res = _run_battle(
        [
            Entrant("EV", "A", evk_p, evk_agent, loadout="hands", pos=(5, 4)),
            Entrant("FT", "B", ftr_p, ftr_agent, pos=(6, 4)),
        ],
        round_cap=1,
        seed=9,
    )
    draws = [e for e in res.log if isinstance(e, Drew) and e.who == "EV" and e.loadout == "main"]
    assert draws, "Expected Tactical caster to Step-4 Quick-Draw dagger (MD 2 -> 3)"


def test_all_25_combat_spells_cataloged() -> None:
    assert len(COMBAT_SPELLS) == 30
    assert len(ACTIVE_SPELLS_V0_14_0) == 12
    assert len(SHELVED_SPELLS_V0_14_0) == 18
    assert len(SHELVED_CATEGORIES_V0_14_0) == 16
    assert "projected_shield" in ACTIVE_SPELLS_V0_14_0
    assert "warding_shell" in SHELVED_SPELLS_V0_14_0


def test_v0_14_0_spell_catalog_shelving_and_wrath_prereq() -> None:
    """Preset v0.14.0 gates out the 18 shelved spells & 16 shelved categories (keeping only the
    12 Wizard T1-T2 combat spells), while all 30 spell implementations remain usable under
    `spell_catalog = "all"`."""
    assert RULES.resources.spell_catalog_version() == "v0_14_0"
    assert RULES_ALL.resources.spell_catalog_version() == "all"

    # Every shelved combat spell is rejected under v0.14.0 preset.
    for sid in sorted(SHELVED_SPELLS_V0_14_0):
        b = Build(
            f"bad_{sid}",
            level=40,
            attributes=Attributes(INT=4, WIL=4),
            loadouts=(("main", Loadout(armor="none")),),
            cores=("wizard", "cleric"),
            spells=(sid,),
            budget="ignore",
        )
        with pytest.raises(ConfigError, match="shelved"):
            validate(b, RULES, TABLE)

    # Every shelved spell category is rejected under v0.14.0 preset.
    for cid in sorted(SHELVED_CATEGORIES_V0_14_0):
        b = Build(
            f"bad_cat_{cid}",
            level=40,
            attributes=Attributes(INT=4, WIL=4),
            loadouts=(("main", Loadout(armor="none")),),
            cores=("wizard", "cleric"),
            abilities=(cid,),
            budget="ignore",
        )
        with pytest.raises(ConfigError, match="shelved"):
            validate(b, RULES, TABLE)

    # Cleric is shelved in v0.14.0; under "all", Benediction utilities require Basic Blessings.
    cleric_no_ben = Build(
        "cleric_no_ben",
        level=20,
        attributes=Attributes(WIL=3, STR=2, AGI=2),
        loadouts=(("main", Loadout(off_hand="shield", armor="light")),),
        cores=("cleric",),
        abilities=("words_of_command",),
        spells=("compel_step",),
        utility_spells=("comfort_the_dying",),
    )
    with pytest.raises(ConfigError, match="shelved"):
        validate(cleric_no_ben, RULES, TABLE)
    with pytest.raises(ConfigError, match="Benediction"):
        validate(cleric_no_ben, RULES_ALL, TABLE)

    # Cleric gets both Basic Blessings + Words of Command free under "all" and takes Wrath.
    cleric_ok = Build(
        "cleric_active",
        level=20,
        attributes=Attributes(WIL=3, STR=2, AGI=2),
        loadouts=(("main", Loadout(off_hand="shield", armor="light")),),
        cores=("cleric",),
        abilities=(
            "basic_blessings",
            "words_of_command",
            "cleric_tier2_unlock",
            "radiant_judgment",
            "cleric_tier3_unlock",
            "wrath",
        ),
        spells=("bless", "compel_step", "spirit_guardians"),
        utility_spells=("comfort_the_dying", "oath_sense"),
    )
    validate(cleric_ok, RULES_ALL, TABLE)

    # tree_schema hides shelved categories in v0_14_0 and exposes them under "all".
    schema_14 = tree_schema("v0_14_0", spell_catalog="v0_14_0")
    schema_all = tree_schema("v0_14_0", spell_catalog="all")
    ids_14 = {a["id"] for a in schema_14["abilities"]}  # type: ignore[index]
    ids_all = {a["id"] for a in schema_all["abilities"]}  # type: ignore[index]
    assert ids_14.isdisjoint(SHELVED_CATEGORIES_V0_14_0)
    assert SHELVED_CATEGORIES_V0_14_0.issubset(ids_all)


# --- 6. Unfloored Negative-HP Max Stamina, Last Stand & Unbroken ---------------------


def test_unfloored_negative_hp_max_stamina_and_thresholds() -> None:
    """In v0.14.0, Max Stamina drops 1 per HP lost even below 0 HP (floored at 0);
    pre-0.14.0 presets keep floor_hp_term=True for parity."""
    v13 = preset("v0.13.5")
    assert v13.resources.floors_hp_term() is True
    assert RULES.resources.floors_hp_term() is False

    # Level 1 (lvl_bonus=0): 4 + hp
    assert RULES.resources.max_stamina(hp=0, level=1) == 4
    assert RULES.resources.max_stamina(hp=-1, level=1) == 3
    assert RULES.resources.max_stamina(hp=-3, level=1) == 1
    assert RULES.resources.max_stamina(hp=-4, level=1) == 0
    assert RULES.resources.max_stamina(hp=-9, level=1) == 0
    # Level 20 (lvl_bonus=4): 4 + hp + 4 = 8 + hp
    assert RULES.resources.max_stamina(hp=-5, level=20) == 3
    assert RULES.resources.max_stamina(hp=-8, level=20) == 0
    # Pre-0.14.0 floored hp at 0:
    assert v13.resources.max_stamina(hp=-3, level=1) == 4

    # Incapacitation threshold & min_active_hp math (including WIL 0, stacking, max stam 0):
    assert incap_hp_threshold((), wil=4) == 0
    assert incap_hp_threshold(("last_stand",), wil=0) == 0
    assert incap_hp_threshold(("last_stand",), wil=3) == -3
    assert incap_hp_threshold(("unbroken",), wil=3) == -3
    assert incap_hp_threshold(("last_stand", "unbroken"), wil=3) == -6

    # Level 1 (max_stam=0 at -4 HP) with WIL 5 Unbroken -> still incapacitated at -4 HP!
    assert min_active_hp(("unbroken",), wil=5, level=1, hp_max=10, rules=RULES) == -3
    # Level 20 (max_stam=0 at -8 HP) with WIL 3 stacked (-6 thresh) -> min_active = -5 HP!
    assert (
        min_active_hp(("last_stand", "unbroken"), wil=3, level=20, hp_max=12, rules=RULES) == -5
    )


def test_last_stand_stay_active_dying_stabilize_and_voluntary_collapse() -> None:
    """A Fighter with Last Stand & WIL 3 injured to <= 0 HP may stay active, keep taking
    turns with reduced Max Stamina while rolling Dying/stabilization, or voluntarily collapse."""
    ftr_p = _profile(
        "ftr",
        level=20,  # level_bonus = 4, base HP = 10 -> Max Stamina = 8 + hp
        attrs=Attributes(STR=0, AGI=0, FIN=0, WIL=3),
        cores=("fighter",),
        abilities=("battle_ready", "stand_your_ground", "last_stand"),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
    )
    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=0, AGI=6, FIN=2, CUN=6),  # wins initiative reliably
        cores=("fighter",),
        loadout=Loadout(weapon="dagger", grip="one", armor="none"),  # 1d4+1 -> 2..5 dmg
    )

    class _CollapseWhenDown(ListedAgent):
        def turn_command(self, request):  # type: ignore[no-untyped-def]
            if any(o.name == "fall_incapacitated" for o in request.abilities):
                return UseAbility("fall_incapacitated")
            return EndTurn()

    found_stay = False
    for seed in range(1, 40):
        ftr_agent = _CollapseWhenDown(
            block_answers=[Blocks(0, 0)],
            uses=[UseAbility("last_stand")],
        )
        foe_agent = ListedAgent(turns=[Attack("FT"), EndTurn()], commit=[1])
        b = Battle(
            RULES,
            [
                Entrant("FO", "B", foe_p, foe_agent, pos=(5, 4)),
                Entrant("FT", "A", ftr_p, ftr_agent, pos=(6, 4)),
            ],
            Streams(seed),
            seed=seed,
            round_cap=2,
            check=True,
            field=OPEN_MAP,
        )
        ft = b.state.get("FT")
        b.ops.injure(ft, ft.hp - 8)  # start at 8 HP so 8..10 dagger damage lands in [-2, 0] HP
        res = b.run()
        inj = [e for e in res.log if isinstance(e, Injured) and e.who == "FT"]
        if (
            len(inj) >= 2
            and -2 <= inj[1].hp_after <= 0
            and inj[1].status_after == Status.ACTIVE.value
        ):
            found_stay = True
            # Verify Max Stamina dropped by 1 per HP lost even below 0:
            expected_cap = RULES.resources.max_stamina(inj[1].hp_after, 20)
            assert inj[1].stamina_after <= expected_cap
            # Verify FT stayed active and voluntarily collapsed on turn via fall_incapacitated
            cols = [e for e in res.log if isinstance(e, Collapsed) and e.who == "FT"]
            assert len(cols) == 1
            assert cols[0].reason == "voluntary"
            assert res.winner == "B"
            # Verify Passing stay_up on the exact same seed collapses immediately on the hit!
            ftr_pass = ListedAgent(
                turns=[EndTurn(), EndTurn()],
                block_answers=[Blocks(0, 0)],
                uses=[Pass()],
            )
            foe_pass = ListedAgent(turns=[Attack("FT"), EndTurn()], commit=[1])
            b_pass = Battle(
                RULES,
                [
                    Entrant("FO", "B", foe_p, foe_pass, pos=(5, 4)),
                    Entrant("FT", "A", ftr_p, ftr_pass, pos=(6, 4)),
                ],
                Streams(seed),
                seed=seed,
                round_cap=2,
                check=True,
                field=OPEN_MAP,
            )
            ft_p = b_pass.state.get("FT")
            b_pass.ops.injure(ft_p, ft_p.hp - 8)
            res_pass = b_pass.run()
            cols_pass = [e for e in res_pass.log if isinstance(e, Collapsed) and e.who == "FT"]
            assert len(cols_pass) == 1
            assert res_pass.winner == "B"
            # No turn taken after collapsing on the hit:
            assert not any(isinstance(e, DyingRolled) for e in res_pass.log)
            break
    assert found_stay, "Expected a seed where dagger hit drops FT from 2 HP into [-2, 0] HP"


def test_last_stand_and_unbroken_stack_dying_roll_stabilize_and_max_stamina_zero() -> None:
    """Verify stacking (-2*WIL), dying rolls + stabilization while active below 0 HP,
    and automatic incapacitation when Max Stamina hits 0 even above -WIL."""
    # 1) Stacking Last Stand + Unbroken (WIL 3 -> -6 threshold, min active -5 HP at L20).
    # Also test active dying roll stabilization at -4 HP!
    tank_p = _profile(
        "tank",
        level=20,
        attrs=Attributes(STR=6, WIL=3),  # STR 6 -> +6 dying roll, high stabilize odds
        cores=("fighter", "barbarian"),
        abilities=(
            "battle_ready",
            "stand_your_ground",
            "last_stand",
            "brawler",
            "tear_free",
            "unbroken",
        ),
        loadout=Loadout(armor="none"),
    )
    dummy_p = _profile("dum", level=20, attrs=Attributes(STR=0), cores=("fighter",))

    stabilized_active = False
    for seed in range(1, 50):
        tank_agent = ListedAgent(
            turns=[EndTurn(), EndTurn()],
            uses=[UseAbility("last_stand"), UseAbility("last_stand")],
        )
        dummy_agent = ListedAgent(turns=[EndTurn(), EndTurn()])
        b = Battle(
            RULES,
            [
                Entrant("TK", "A", tank_p, tank_agent, pos=(5, 4)),
                Entrant("DU", "B", dummy_p, dummy_agent, pos=(8, 4)),
            ],
            Streams(seed),
            seed=seed,
            round_cap=2,
            check=True,
            field=OPEN_MAP,
        )
        # Put TK at -4 HP (only active because Last Stand + Unbroken stacked to -6!)
        tk = b.state.get("TK")
        assert tk.incap_threshold == -6
        b.ops.injure(tk, tk.hp + 4)  # brings hp to -4, sets in_shock=True, stays ACTIVE!
        assert tk.hp == -4
        assert tk.status == Status.ACTIVE
        assert tk.dying.in_shock is True
        assert tk.stamina == RULES.resources.max_stamina(-4, 20)  # 4 + (-4) + 4 = 4
        res = b.run()
        rolls = [e for e in res.log if isinstance(e, DyingRolled) and e.who == "TK"]
        if rolls and rolls[0].total >= 17 + 4:
            # Stabilized while remaining ACTIVE!
            assert tk.dying.in_shock is False
            assert tk.status == Status.ACTIVE
            stabilized_active = True
            break
    assert stabilized_active, "Expected TK to roll >= 21 and stabilize while remaining ACTIVE"

    # 2) Max Stamina == 0 forces incapacitation even when HP > incap_threshold!
    low_lvl_p = _profile(
        "low",
        level=1,  # Max Stamina = max(0, 4 + hp) -> hits 0 at -4 HP
        attrs=Attributes(WIL=6),  # Unbroken threshold = -6 HP
        cores=("barbarian",),
        abilities=("brawler", "tear_free", "unbroken"),
        loadout=Loadout(armor="none"),
    )
    b2 = Battle(
        RULES,
        [
            Entrant("LO", "A", low_lvl_p, ListedAgent(), pos=(5, 4)),
            Entrant("DU", "B", dummy_p, ListedAgent(), pos=(8, 4)),
        ],
        Streams(1),
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    lo = b2.state.get("LO")
    assert lo.incap_threshold == -6
    b2.ops.injure(lo, lo.hp + 3)  # HP = -3 -> Max Stamina = 1 -> still ACTIVE
    assert lo.hp == -3
    assert lo.status == Status.ACTIVE
    b2.ops.injure(lo, 1)  # HP = -4 -> Max Stamina = 0 -> forced INCAPACITATED despite -4 > -6!
    assert lo.hp == -4
    assert lo.stamina == 0
    assert lo.status == Status.INCAPACITATED


def test_tear_free_into_negative_hp_with_unbroken_and_unshaken_with_last_stand() -> None:
    """Tear Free may spend HP down to min_active_hp (below 0 HP with Unbroken), triggers Dying,
    and rejects spending HP that would incapacitate; Unshaken preserves holds when Last Stand
    keeps a Fighter active at <= 0 HP."""
    # 1) Tear Free into negative HP with Unbroken (L20, STR 3, WIL 3 -> threshold -3, min_active -2)
    barb_p = _profile(
        "barb",
        level=20,
        attrs=Attributes(STR=3, AGI=2, WIL=3),
        cores=("barbarian",),
        abilities=("brawler", "tear_free", "unbroken"),
        loadout=Loadout(armor="none"),
    )
    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=2),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
    )
    # Paying 1 HP covers up to STR=3 stamina -> drops Barb to -1 HP (legal with Unbroken WIL 3,
    # entering Dying while remaining active!). Paying 3 HP would drop to -3 HP (incap, illegal).
    barb_agent = ListedAgent(
        turns=[Move(((7, 4),)), EndTurn()],
        avoids=[Avoid(enemies=("FO",), hp_pay=1)],
        uses=[UseAbility("unbroken")],
    )
    foe_agent = ListedAgent(turns=[EndTurn()], hold_answers=[Holds({"BA": 2})])
    b = Battle(
        RULES,
        [
            Entrant("BA", "A", barb_p, barb_agent, pos=(6, 4)),
            Entrant("FO", "B", foe_p, foe_agent, pos=(5, 4)),
        ],
        Streams(11),
        seed=11,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    ba = b.state.get("BA")
    fo = b.state.get("FO")
    b.ops.place(ba, (6, 4))
    b.ops.place(fo, (5, 4))
    # Bring BA to 0 HP (still active via Unbroken), 0 stamina, and give FO a 2-stam hold on BA.
    b.ops.injure(ba, ba.hp)  # HP = 0, still ACTIVE
    assert ba.hp == 0 and ba.status == Status.ACTIVE
    b.ops.spend(ba, Quote((ba.stamina,), Track.NONE), "test")
    b.ops.set_hold(fo, "BA", 2)
    # Run BA's turn directly (move away, Tear Free paying 1 HP -> HP = -1, Dying, ACTIVE!):
    from stamina_engine.engine.timeline import take_turn

    take_turn(b, ba)
    assert ba.pos == (7, 4)
    assert ba.hp == -1
    assert ba.status == Status.ACTIVE
    assert ba.dying.in_shock is True

    # Paying HP that would incapacitate (from -2 HP paying 1 HP -> -3 HP == threshold) is rejected!
    from stamina_engine.core.errors import RulesError

    bad_agent = ListedAgent(
        turns=[Move(((7, 4),)), EndTurn()],
        avoids=[Avoid(enemies=("FO",), hp_pay=1)],
    )
    b_bad = Battle(
        RULES,
        [
            Entrant("BA", "A", barb_p, bad_agent, pos=(6, 4)),
            Entrant("FO", "B", foe_p, ListedAgent(), pos=(5, 4)),
        ],
        Streams(12),
        seed=12,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    ba_bad = b_bad.state.get("BA")
    fo_bad = b_bad.state.get("FO")
    b_bad.ops.place(ba_bad, (6, 4))
    b_bad.ops.place(fo_bad, (5, 4))
    b_bad.ops.injure(ba_bad, ba_bad.hp + 2)  # HP = -2 == min_active_hp -> max_hp_pay == 0
    b_bad.ops.dying_roll(ba_bad, 30)  # stabilize so start-of-turn dying roll doesn't collapse first
    b_bad.ops.set_hold(fo_bad, "BA", 2)  # 6 ready stam -> AvoidOA prompted, but hp_pay=1 illegal
    with pytest.raises(RulesError):
        take_turn(b_bad, ba_bad)

    # 2) Unshaken preserves held stamina when Last Stand keeps Fighter upright at 0 HP!
    ftr_p = _profile(
        "ftr_unsh",
        level=20,
        attrs=Attributes(STR=0, WIL=3),
        cores=("fighter",),
        abilities=("battle_ready", "stand_your_ground", "unshaken", "last_stand"),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
    )
    ftr_agent = ListedAgent(
        turns=[EndTurn()],
        block_answers=[Blocks(0, 0)],
        unshaken_keeps=[UnshakenKeep(holds={"FO": 3})],
        uses=[UseAbility("last_stand")],
    )
    b3 = Battle(
        RULES,
        [
            Entrant("FT", "A", ftr_p, ftr_agent, pos=(6, 4)),
            Entrant("FO", "B", foe_p, ListedAgent(), pos=(5, 4)),
        ],
        Streams(5),
        seed=5,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    ft = b3.state.get("FT")
    fo3 = b3.state.get("FO")
    b3.ops.place(ft, (6, 4))
    b3.ops.place(fo3, (5, 4))
    # Set FT to 3 HP (Max Stamina = 11), spend 3 stam, and hold 3 on FO (5 ready + 3 held = 8).
    # Then deal 3 HP injury -> 0 HP (Max Stamina = 8, so no cap overflow).
    # 3 > odd(WIL=3)=2 resilience, so reworked Unshaken triggers; since Last Stand keeps FT active
    # at 0 HP (min_active_hp = -2), Unshaken MUST keep the 3-stamina hold!
    b3.ops.injure(ft, ft.hp - 3)
    b3.ops.spend(ft, Quote((3,), Track.NONE), "test")
    b3.ops.set_hold(ft, "FO", 3)
    from stamina_engine.engine.procedures.melee import lose_hp

    lose_hp(b3, ft, resolve(3, 0, 3, 0, Blocks(0, 0), RULES))
    assert ft.hp == 0
    assert ft.status == Status.ACTIVE
    assert ft.holds.get("FO", 0) == 3
    assert any(isinstance(e, UnshakenPreserved) and e.who == "FT" and e.kept == 3 for e in b3.log)


def test_mental_crits_widen_on_odd_cunning_not_finesse() -> None:
    """Packet 0.14.0: mental attacks crit on odd CUN (not FIN); damage spells use odd FIN."""
    import dataclasses
    # High FIN (5 -> +3) with CUN 0: mental spell gets 0 widen, damage spell gets +3 widen.
    fin_heavy = _profile(
        "fin_heavy",
        level=20,
        attrs=Attributes(FIN=5, INT=2, WIL=2, CUN=0),
        cores=("wizard", "cleric"),
        abilities=("basic_blasts", "words_of_command"),
        spells=("fire_bolt", "compel_step"),
    )
    assert fin_heavy.spell("fire_bolt") is not None
    assert fin_heavy.spell("compel_step") is not None
    assert fin_heavy.spell("fire_bolt").crit_widen == 3  # odd FIN (1, 3, 5)
    assert fin_heavy.spell("compel_step").crit_widen == 0  # FIN never widens mental crits

    # High CUN (3 -> +2, d8 crits on 6-8) with FIN 0: mental spell gets +2 widen, damage gets 0.
    cun_heavy = _profile(
        "cun_heavy",
        level=20,
        attrs=Attributes(FIN=0, INT=2, WIL=2, CUN=3),
        cores=("wizard", "cleric"),
        abilities=("basic_blasts", "words_of_command"),
        spells=("fire_bolt", "compel_step"),
    )
    assert cun_heavy.spell("fire_bolt") is not None
    assert cun_heavy.spell("compel_step") is not None
    assert cun_heavy.spell("fire_bolt").crit_widen == 0
    assert cun_heavy.spell("compel_step").crit_widen == 2  # odd CUN (1, 3)

    # Disabling crit.mental_can_crit keeps mental crit_widen at 0.
    no_mcrit = RULES.with_(crit=dataclasses.replace(RULES.crit, mental_can_crit=False))
    disabled = _profile(
        "cun_disabled",
        level=20,
        attrs=Attributes(WIL=2, CUN=5),
        cores=("cleric",),
        abilities=("words_of_command",),
        spells=("compel_step",),
        rules=no_mcrit,
    )
    assert disabled.spell("compel_step") is not None
    assert disabled.spell("compel_step").crit_widen == 0


def test_mental_crit_ignores_mental_armor_and_adds_bonus_when_through() -> None:
    """Packet 0.14.0: a critical mental die ignores 1 Mental Armor and adds +1 unblocked force
    only if >= 1 gets past blocks and armor; stops at 0 when fully blocked."""
    from stamina_engine.core.dice import ScriptedDice
    from stamina_engine.engine.events import MentalRolled
    from stamina_engine.engine.timeline import take_turn
    from stamina_engine.rules.block_solver import best_mental_block

    # Cleric WIL 2, CUN 3 (odd CUN -> widen +2, so d8 crits on 6-8), Compel Step = 1d8 + 2 + 2.
    cleric_p = _profile(
        "cleric_cun",
        level=10,
        attrs=Attributes(WIL=2, CUN=3),
        cores=("cleric",),
        abilities=("words_of_command",),
        spells=("compel_step",),
    )
    # Defender: WIL 2 (MDef 4), Iron Mind (Mental Armor 1).
    def_p = _profile(
        "def_ma1",
        level=20,
        attrs=Attributes(WIL=2),
        cores=("fighter",),
        abilities=("iron_mind",),
    )

    class _FixedStreams:
        def __init__(self, face: int) -> None:
            self._src = ScriptedDice([face])

        def dice(self, name: str) -> ScriptedDice:
            return self._src

    def _cast_with_face(face: int, blocks: Blocks) -> tuple[MentalRolled, MentalResolved]:
        ca = ListedAgent(
            turns=[CastSpell("compel_step", targets=("D",)), EndTurn()],
            force_moves=[ForceMove((7, 4)), ForceMove((8, 4))],
        )
        da = ListedAgent(turns=[EndTurn()], block_answers=[blocks])
        b = Battle(
            RULES,
            [
                Entrant("C", "A", cleric_p, ca, pos=(4, 4)),
                Entrant("D", "B", def_p, da, pos=(6, 4)),
            ],
            _FixedStreams(face),  # type: ignore[arg-type]
            seed=1,
            round_cap=1,
            check=True,
            field=OPEN_MAP,
        )
        b.ops.place(b.state.get("C"), (4, 4))
        b.ops.place(b.state.get("D"), (6, 4))
        take_turn(b, b.state.get("C"))
        mroll = next(e for e in b.log if isinstance(e, MentalRolled))
        mres = next(e for e in b.log if isinstance(e, MentalResolved))
        return mroll, mres

    # Roll 6 (CRIT at CUN 3!): total = 6 + 4 = 10, 1 crit die.
    # Against MDef 4, Mental Armor 1: crit ignores the 1 Mental Armor -> effective armor 0.
    # 2P + 1G (4 stam): stops 12, 1 leak gets through (eff armor 0) -> 1 + 1 crit = 2 unblocked
    # (threshold 2 under v0.14.0's 1 / 2-3 / 4+ thresholds!).
    r_leak, res_leak = _cast_with_face(6, Blocks(2, 1))
    assert (r_leak.total, r_leak.crit_dice) == (10, 1)
    assert (res_leak.unblocked, res_leak.threshold) == (2, 2)

    # 3P (6 stam): stops 12, 0 leaks -> nothing gets through, crit adds nothing -> 0 (resisted)!
    r_stop, res_stop = _cast_with_face(6, Blocks(3, 0))
    assert (r_stop.total, r_stop.crit_dice) == (10, 1)
    assert (res_stop.unblocked, res_stop.threshold) == (0, 0)

    # Roll 5 (NOT a crit at CUN 3): total = 5 + 4 = 9, 0 crits.
    # 2P + 1G stops 12, 1 leak soaked by Mental Armor 1 -> 0 unblocked (resisted)!
    r_norm, res_norm = _cast_with_face(5, Blocks(2, 1))
    assert (r_norm.total, r_norm.crit_dice) == (9, 0)
    assert (res_norm.unblocked, res_norm.threshold) == (0, 0)

    # Verify best_mental_block respects crit_dice: at total=12, MDef=4, MArm=1,
    # without a crit 2P+1G (4 stam) resists completely (1 leak soaked by MArm 1 -> 0);
    # with 1 crit, eff MArm=0 so 2P+1G leaves 2 unblocked (score 6 vs 4).
    no_c = best_mental_block(12, 4, 1, 10, RULES, "compel_step", crit_dice=0)
    with_c = best_mental_block(12, 4, 1, 10, RULES, "compel_step", crit_dice=1)
    assert no_c.blocks == Blocks(2, 1) and no_c.injury == 0 and no_c.cost == 4
    assert with_c.score > no_c.score and (with_c.cost > no_c.cost or with_c.injury > 0)


# --- 10. Wizard T1-T2 Refactor Mechanics (Multi-Sustain, Teleport, Pillar, Ward, Bind, Echo) ---


def test_multi_sustain_surcharge_and_refunds() -> None:
    """Extra sustained spells escalate by +2 per extra spell (+0/+2/+6/+12), with mid-round
    drops sending freed surcharge delta to returning stamina and EOT drops to ready stamina."""
    from stamina_engine.rules.pricing import sustain_surcharge_for_count

    assert [sustain_surcharge_for_count(k, 2) for k in range(5)] == [0, 0, 2, 6, 12]
    assert RULES.resources.sustain_escalation_step() == 2

    wiz_p = _profile(
        "multi_wiz",
        level=20,
        attrs=Attributes(INT=4, STR=4),
        cores=("wizard",),
        abilities=("sustained_wards", "aegis", "conjured_terrain"),
        spells=("mage_ward", "warding_shell", "stone_pillar"),
        rules=RULES_ALL,
    )
    foe_p = _profile("foe", attrs=Attributes(STR=1), cores=("fighter",), rules=RULES_ALL)
    # Cast Mage Ward (S3, total 3, sur 0), Stone Pillar (S3, total 8, sur 2),
    # then Warding Shell (S3, total 15, sur 6). Mid-turn drop Stone Pillar -> sur drops 6->2
    # (returned_to_ready=False). EOT drop Warding Shell -> sur drops 2->0 (returned_to_ready=True).
    wiz_agent = ListedAgent(
        turns=[
            CastSpell("mage_ward", targets=("W",)),
            CastSpell("stone_pillar", center=(5, 4)),
            EndTurn(),
            CastSpell("warding_shell", targets=("W",)),
            DropSustain("W:stone_pillar:2"),
            EndTurn(),
            EndTurn(),
        ],
        sustain_keeps=[SustainKeep(), SustainKeep(drop=("W:warding_shell:3",)), SustainKeep()],
    )
    foe_agent = ListedAgent(turns=[EndTurn()] * 3)
    res = _run_battle(
        [
            Entrant("W", "A", wiz_p, wiz_agent, pos=(2, 4)),
            Entrant("F", "B", foe_p, foe_agent, pos=(10, 4)),
        ],
        round_cap=2,
        seed=5,
        rules=RULES_ALL,
    )
    ended = {e.sustain_id: e for e in res.log if isinstance(e, SpellSustainEnded)}
    assert ended["W:stone_pillar:2"].returned_to_ready is False
    assert ended["W:warding_shell:3"].returned_to_ready is True


def test_aoe_damage_natural_max_crit_and_evocation_specialist() -> None:
    """AoE damage spells crit only on natural max (FIN doesn't widen crit range), and
    Evocation Specialist ignores critical dice on protected allies while granting +INT RD."""
    from stamina_engine.core.dice import ScriptedDice
    from stamina_engine.engine.timeline import take_turn

    assert RULES.crit.allows_aoe_damage_widen() is False
    evk_p = _profile(
        "evk",
        level=40,
        attrs=Attributes(INT=4, FIN=6),
        cores=("wizard",),
        abilities=("evocation_specialist", "basic_blasts", "area_blasts"),
        spells=("fireball",),
        rules=RULES,
    )
    ally_p = _profile("ally", level=40, attrs=Attributes(STR=2, AGI=2), cores=("fighter",))
    foe_p = _profile("foe", level=40, attrs=Attributes(STR=2, AGI=2), cores=("fighter",))

    class _RollStreams:
        def __init__(self, faces: list[int]) -> None:
            self._src = ScriptedDice(faces)

        def dice(self, name: str) -> ScriptedDice:
            return self._src

    # Fireball rolls 3d6: faces [5, 5, 5] -> NOT crits despite FIN 6!
    ev_a = ListedAgent(turns=[CastSpell("fireball", center=(6, 4), evoker_protect=("AL",))])
    al_a = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    fo_a = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    b1 = Battle(
        RULES,
        [
            Entrant("W", "A", evk_p, ev_a, pos=(2, 4)),
            Entrant("AL", "A", ally_p, al_a, pos=(5, 4)),
            Entrant("F", "B", foe_p, fo_a, pos=(6, 4)),
        ],
        _RollStreams([5, 5, 5]),  # type: ignore[arg-type]
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    for cid, pos in (("W", (2, 4)), ("AL", (5, 4)), ("F", (6, 4))):
        b1.ops.place(b1.state.get(cid), pos)
    take_turn(b1, b1.state.get("W"))
    rolls1 = [e for e in b1.log if isinstance(e, AttackRolled) and e.attacker == "W"]
    assert len(rolls1) >= 1 and all(r.crit_dice == 0 for r in rolls1)

    # Faces [6, 6, 6] -> 3 crits on F, 0 crits on protected AL (+INT 4 RD).
    ev_a2 = ListedAgent(turns=[CastSpell("fireball", center=(6, 4), evoker_protect=("AL",))])
    al_a2 = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    fo_a2 = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    b2 = Battle(
        RULES,
        [
            Entrant("W", "A", evk_p, ev_a2, pos=(2, 4)),
            Entrant("AL", "A", ally_p, al_a2, pos=(5, 4)),
            Entrant("F", "B", foe_p, fo_a2, pos=(6, 4)),
        ],
        _RollStreams([6, 6, 6]),  # type: ignore[arg-type]
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    for cid, pos in (("W", (2, 4)), ("AL", (5, 4)), ("F", (6, 4))):
        b2.ops.place(b2.state.get(cid), pos)
    take_turn(b2, b2.state.get("W"))
    by_t = {e.target: e for e in b2.log if isinstance(e, AttackResolved) and e.attacker == "W"}
    assert by_t["F"].crit_dice == 3
    assert by_t["AL"].crit_dice == 0


def test_flicker_misty_step_and_stone_pillar() -> None:
    """Flicker ignores standard OAs, Misty Step grants +0 escalation once on your turn, and
    Stone Pillar creates a crit-immune 12 HP / Armor 2 barrier."""
    from stamina_engine.engine.events import Moved

    conj_p = _profile(
        "conj",
        level=20,
        attrs=Attributes(INT=4, STR=2),
        cores=("wizard",),
        abilities=("phase_steps", "conjured_terrain", "dimensional_step"),
        spells=("flicker", "stone_pillar", "misty_step"),
        rules=RULES,
    )
    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=4, FIN=6),
        cores=("fighter",),
        loadout=Loadout(weapon="greatsword", grip="two", armor="none"),
        rules=RULES,
    )
    conj_a = ListedAgent(
        turns=[
            CastSpell("misty_step", center=(2, 4)),
            CastSpell("flicker", center=(4, 4)),
            CastSpell("stone_pillar", center=(5, 4)),
            EndTurn(),
        ]
    )
    foe_a = ListedAgent(turns=[AttackBarrier("wall:1", steps=1), EndTurn()])
    res = _run_battle(
        [
            Entrant("C", "A", conj_p, conj_a, pos=(5, 4)),
            Entrant("F", "B", foe_p, foe_a, pos=(6, 4)),
        ],
        round_cap=1,
        seed=9,
        rules=RULES,
    )
    # Misty Step did not emit EscalationAdded for its first on-turn cast!
    decls = [e for e in res.log if isinstance(e, SpellDeclared)]
    assert [d.spell for d in decls] == ["misty_step", "flicker", "stone_pillar"]
    assert not any(isinstance(e, OpportunityDeclared) for e in res.log)
    moved_t = [e for e in res.log if isinstance(e, Moved) and e.who == "C"]
    assert len(moved_t) == 2 and all(m.how == "teleport" for m in moved_t)
    # Stone Pillar: 12 HP, Armor 2, crit-immune.
    created = next(e for e in res.log if isinstance(e, BarrierCreated))
    assert created.hp == 12
    assert created.cells == ((5, 4),)
    # Verify Misty Step's cast added no escalation before Flicker (Flicker cost 2 at esc 0).
    assert decls[0].cost == 4
    assert decls[1].cost == 2


def test_abjuration_specialist_escalation_waiver_and_enchantment_bind_echo() -> None:
    """Abjuration Specialist waives escalation on the first odd INT Abjuration spell actions
    per escalation cycle (resetting at end of turn alongside escalation), Arcane Shield applies
    at most once per attack, and Enchantment Specialist echoes Bind Person (+2 stamina, single
    roll, twin sustains) with progressive Slowed/Restrained/Paralyzed tiers and EOT 0 expiry."""
    from stamina_engine.core.dice import ScriptedDice
    from stamina_engine.engine.events import MentalRolled, RecoverySkipped
    from stamina_engine.engine.timeline import take_turn
    from stamina_engine.rules.pricing import Pricing, Trackers

    # 1a) Pricing.spell_cast waived_escalation arithmetic (1-action, multi-action, armor tax).
    pr = Pricing(RULES)
    t1 = Trackers(actions_this_turn=1)
    q_no_waive = pr.spell_cast(2, 3, t1)
    assert q_no_waive.parts == (4, 5) and q_no_waive.advances == 2
    q_one_of_one = pr.spell_cast(1, 2, t1, armor_spell_tax=1, waived_escalation=1)
    assert q_one_of_one.parts == (4,) and q_one_of_one.advances == 0
    q_one_of_two = pr.spell_cast(2, 3, t1, waived_escalation=1)
    assert q_one_of_two.parts == (4, 4) and q_one_of_two.advances == 1
    q_two_of_two = pr.spell_cast(2, 3, t1, waived_escalation=2)
    assert q_two_of_two.parts == (4, 4) and q_two_of_two.advances == 0

    # 1b) INT 0 Abjuration Specialist waives 0 actions: Mage Ward escalates 0 -> 1.
    abj0_p = _profile(
        "abj0",
        level=20,
        attrs=Attributes(INT=0, STR=2),
        cores=("wizard",),
        abilities=("abjuration_specialist", "sustained_wards", "basic_blasts"),
        spells=("mage_ward", "fire_bolt"),
        rules=RULES,
    )
    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=3),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
        rules=RULES,
    )
    abj0_a = ListedAgent(
        turns=[
            CastSpell("mage_ward", targets=("AB",)),
            CastSpell("fire_bolt", targets=("AT",)),
            EndTurn(),
        ],
        sustain_keeps=[SustainKeep()],
    )
    b0 = Battle(
        RULES,
        [
            Entrant("AB", "A", abj0_p, abj0_a, pos=(2, 4)),
            Entrant("AT", "B", foe_p, ListedAgent(turns=[EndTurn()]), pos=(4, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    b0.ops.place(b0.state.get("AB"), (2, 4))
    b0.ops.place(b0.state.get("AT"), (4, 4))
    b0.state.order = ("AB", "AT")
    take_turn(b0, b0.state.get("AB"))
    d0 = [e for e in b0.log if isinstance(e, SpellDeclared)]
    assert [e.spell for e in d0] == ["mage_ward", "fire_bolt"]
    assert d0[0].cost == 1
    assert d0[1].cost == 5  # esc 1: (1+1) + (1+2) = 5 (no waiver at INT 0)

    # 1c) INT 2 (odd=1) Abjuration Specialist: off-turn Arcane Shield is waived (esc stays 0,
    # applied at most once on that attack), on-turn Mage Ward then escalates 0 -> 1, Fire Bolt
    # pays esc 1 (5 stam); at end of turn abj_free_esc_used resets to 0 so Round 2 Mage Ward
    # (recast after dropping at EOT 1) is waived again and Fire Bolt pays esc 0 (3 stam)!
    abj2_p = _profile(
        "abj2",
        level=20,
        attrs=Attributes(INT=2, STR=2),
        cores=("wizard",),
        abilities=(
            "abjuration_specialist",
            "reactive_wards",
            "sustained_wards",
            "basic_blasts",
        ),
        spells=("arcane_shield", "mage_ward", "fire_bolt"),
        rules=RULES,
    )
    abj2_a = ListedAgent(
        turns=[
            CastSpell("mage_ward", targets=("AB",)),
            CastSpell("fire_bolt", targets=("AT",)),
            EndTurn(),
            CastSpell("mage_ward", targets=("AB",)),
            CastSpell("fire_bolt", targets=("AT",)),
            EndTurn(),
        ],
        block_answers=[Blocks(2, 0), Blocks(2, 0)],
        uses=[UseAbility("arcane_shield"), UseAbility("arcane_shield")],
        sustain_keeps=[SustainKeep(drop=("AB:mage_ward:1",)), SustainKeep()],
    )
    atk_a = ListedAgent(turns=[Attack("AB"), EndTurn(), EndTurn()], commit=[1])
    b2 = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, atk_a, pos=(5, 4)),
            Entrant("AB", "A", abj2_p, abj2_a, pos=(6, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    b2.ops.place(b2.state.get("AT"), (5, 4))
    b2.ops.place(b2.state.get("AB"), (6, 4))
    b2.state.order = ("AT", "AB")
    take_turn(b2, b2.state.get("AT"))
    ab2 = b2.state.get("AB")
    # Arcane Shield triggered once (at most once/attack), waived escalation -> esc 0, used 1.
    assert ab2.trackers.actions_this_turn == 0
    assert ab2.abj_free_esc_used == 1
    take_turn(b2, ab2)
    # After turn ends, escalation and abj_free_esc_used both reset to 0.
    assert ab2.trackers.actions_this_turn == 0
    assert ab2.abj_free_esc_used == 0
    take_turn(b2, b2.state.get("AT"))
    take_turn(b2, ab2)
    d2 = [e for e in b2.log if isinstance(e, SpellDeclared)]
    assert [(e.spell, e.cost) for e in d2] == [
        ("arcane_shield", 2),  # waived (1/1): esc stays 0
        ("mage_ward", 1),      # not waived: esc 0 -> 1
        ("fire_bolt", 5),      # esc 1 -> 3: (1+1) + (1+2) = 5
        ("mage_ward", 1),      # fresh cycle (1/1 waived): esc stays 0
        ("fire_bolt", 3),      # esc 0 -> 2: 1 + 2 = 3
    ]

    # 1d) INT 4 (odd=2) Abjuration Specialist waives both off-turn Arcane Shield and on-turn
    # Mage Ward in the same cycle, so Fire Bolt still starts at escalation 0 (3 stam).
    abj4_p = _profile(
        "abj4",
        level=20,
        attrs=Attributes(INT=4, STR=2),
        cores=("wizard",),
        abilities=("abjuration_specialist", "reactive_wards", "sustained_wards", "basic_blasts"),
        spells=("arcane_shield", "mage_ward", "fire_bolt"),
        rules=RULES,
    )
    abj4_a = ListedAgent(
        turns=[
            CastSpell("mage_ward", targets=("AB",)),
            CastSpell("fire_bolt", targets=("AT",)),
            EndTurn(),
        ],
        block_answers=[Blocks(2, 0)],
        uses=[UseAbility("arcane_shield")],
        sustain_keeps=[SustainKeep()],
    )
    b4 = Battle(
        RULES,
        [
            Entrant(
                "AT", "B", foe_p, ListedAgent(turns=[Attack("AB"), EndTurn()], commit=[1]),
                pos=(5, 4),
            ),
            Entrant("AB", "A", abj4_p, abj4_a, pos=(6, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    b4.ops.place(b4.state.get("AT"), (5, 4))
    b4.ops.place(b4.state.get("AB"), (6, 4))
    b4.state.order = ("AT", "AB")
    take_turn(b4, b4.state.get("AT"))
    take_turn(b4, b4.state.get("AB"))
    d4 = [e for e in b4.log if isinstance(e, SpellDeclared)]
    assert [(e.spell, e.cost) for e in d4] == [
        ("arcane_shield", 2),  # waived (1/2)
        ("mage_ward", 1),      # waived (2/2)
        ("fire_bolt", 3),      # esc still 0 -> 1 + 2 = 3!
    ]

    # 2) Bind Person Range 4 + odd WIL(3)=2 -> Range 6, echoed onto 2nd target at INT(2).
    enc_p = _profile(
        "enc",
        level=20,
        attrs=Attributes(INT=2, WIL=3, CUN=0),
        cores=("wizard",),
        abilities=("enchantment_specialist", "words_of_command", "bindings"),
        spells=("compel_step", "bind_person"),
        rules=RULES,
    )
    t1_p = _profile("t1", level=20, attrs=Attributes(WIL=0), cores=("fighter",))
    t2_p = _profile("t2", level=20, attrs=Attributes(WIL=0), cores=("fighter",))

    class _RollStreams:
        def __init__(self, faces: list[int]) -> None:
            self._src = ScriptedDice(faces)

        def dice(self, name: str) -> ScriptedDice:
            return self._src

    # 2d6 + 2 + INT(2) with faces [6, 6] => 16 vs MDef 3, 0 blocks => 13 -> capped 12 Paralyzed!
    enc_a = ListedAgent(
        turns=[CastSpell("bind_person", targets=("T1",), echo_target="T2"), EndTurn()],
        sustain_keeps=[SustainKeep()],
    )
    t1_a = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    t2_a = ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)])
    b = Battle(
        RULES,
        [
            Entrant("E", "A", enc_p, enc_a, pos=(2, 4)),
            Entrant("T1", "B", t1_p, t1_a, pos=(8, 4)),  # dist 6 (4 + odd WIL 2!)
            Entrant("T2", "B", t2_p, t2_a, pos=(8, 5)),  # dist 1 from T1 (<= INT 2)
        ],
        _RollStreams([6, 6]),  # type: ignore[arg-type]
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    for cid, pos in (("E", (2, 4)), ("T1", (8, 4)), ("T2", (8, 5))):
        b.ops.place(b.state.get(cid), pos)
    take_turn(b, b.state.get("E"))
    # Single roll (only 2 faces scripted!), emitted per target:
    mrolls = [e for e in b.log if isinstance(e, MentalRolled)]
    mres = [e for e in b.log if isinstance(e, MentalResolved)]
    assert len(mrolls) == 2 and mrolls[0].faces == mrolls[1].faces == (6, 6)
    assert {e.target for e in mres} == {"T1", "T2"}
    assert b.state.get("T1").bind_score == 12
    assert b.state.get("T2").bind_score == 12
    assert b.state.get("T1").is_paralyzed and b.state.get("T2").is_paralyzed
    # Two sustains held + +2 multi-sustain surcharge = 3 + 3 + 2 = 8.
    assert len(b.state.get("E").sustained) == 2
    assert b.state.get("E").sustain_surcharge == 2
    # Paralyzed target skips recovery!
    take_turn(b, b.state.get("T1"))
    assert any(
        isinstance(e, RecoverySkipped) and e.who == "T1" and e.reason == "paralyzed"
        for e in b.log
    )


def test_utility_spell_prerequisites_v0_14_0() -> None:
    """Core-only (Prestidigitation, Detect Magic), OR-school (Light), Abjuration-only (Alarm),
    Conjuration (Mage Hand), Enchantment (Minor Illusion)."""
    # Core-only works with zero school categories.
    core_only = Build(
        "wiz_u",
        level=1,
        attributes=Attributes(INT=2, AGI=1, FIN=1),
        loadouts=(("main", Loadout(armor="none")),),
        cores=("wizard",),
        abilities=("basic_blasts", "sustained_wards"),
        spells=("fire_bolt", "mage_ward"),
        utility_spells=("prestidigitation", "detect_magic", "light", "alarm"),
    )
    validate(core_only, RULES, TABLE)

    # Alarm fails without Abjuration T1.
    no_abj = replace(
        core_only,
        abilities=("basic_blasts", "phase_steps"),
        spells=("fire_bolt", "flicker"),
        utility_spells=("alarm",),
    )
    with pytest.raises(ConfigError, match="Abjuration"):
        validate(no_abj, RULES, TABLE)

    # Light works with Conjuration T1 (no Evocation needed).
    conj_light = replace(
        core_only,
        abilities=("phase_steps", "conjured_terrain"),
        spells=("flicker", "stone_pillar"),
        utility_spells=("light", "mage_hand"),
    )
    validate(conj_light, RULES, TABLE)

    # Minor Illusion requires Enchantment T1.
    with pytest.raises(ConfigError, match="Enchantment"):
        validate(replace(conj_light, utility_spells=("minor_illusion",)), RULES, TABLE)

    # Mage Ward is Self-only in v0.14.0 (rejects ally target), allowed under "all".
    assert RULES.resources.spell_catalog_version() == "v0_14_0"
    from stamina_engine.spells.catalog import COMBAT_SPELLS

    assert COMBAT_SPELLS["fire_bolt"].actions == 2
    assert COMBAT_SPELLS["fire_bolt"].base_per_action == 1
    assert COMBAT_SPELLS["fire_bolt"].uses_aim is True
    assert COMBAT_SPELLS["fire_bolt"].range_value == 2


def test_fire_bolt_aim_pricing_limit_pinpoint_and_melee_dive() -> None:
    """Fire Bolt (2 actions, 1 base/act + Aim, 1d8 + STAT, band 2, 1H):
    1) Unarmored and light-armor spell-action pricing (aim steps pay armor casting surcharge).
    2) Aim limit caps unblocked damage at 1d8 + STAT before +1 crit bonuses; aim dice do not
       crit normally, and Pinpoint Aim allows up to 1 aim die crit on targeted Aim spells.
    3) At 2 sq, a melee-armed target who dives 1 sq into melee reach blocks with Melee Defense.
    """
    from stamina_engine.core.dice import ScriptedDice
    from stamina_engine.engine.timeline import take_turn
    from stamina_engine.rules.pricing import FRESH, Pricing

    pricing = Pricing(RULES)
    # Unarmored: (1, 2)=3, (1, 2, 3)=6, (1, 2, 3, 4)=10, (1, 2, 3, 4, 5)=15.
    assert pricing.spell_cast(2, 1, FRESH, aims=0).parts == (1, 2)
    assert pricing.spell_cast(2, 1, FRESH, aims=1).parts == (1, 2, 3)
    assert pricing.spell_cast(2, 1, FRESH, aims=2).parts == (1, 2, 3, 4)
    assert pricing.spell_cast(2, 1, FRESH, aims=3).parts == (1, 2, 3, 4, 5)
    # Light armor (+1 per spell action) taxes both cast actions and aim steps.
    assert pricing.spell_cast(2, 1, FRESH, armor_spell_tax=1, aims=0).parts == (2, 3)
    assert pricing.spell_cast(2, 1, FRESH, armor_spell_tax=1, aims=1).parts == (2, 3, 4)

    class _RollStreams:
        def __init__(self, faces: list[int]) -> None:
            self._src = ScriptedDice(faces)

        def dice(self, name: str) -> ScriptedDice:
            return self._src

    # Aim limit without Pinpoint Aim: FIN 6 -> d8 crits on 5-8, aim d6s never crit.
    # Roll d8=8 (crit!), free d6=6, bought d6=6. With INT 2, damage roll = 8 + 2 = 10;
    # total = 10 + 6 + 6 = 22. Unblocked on Armor 0 target -> limit 10 + 1 crit = 11 HP.
    wiz_plain = _profile(
        "wiz_plain",
        level=20,
        attrs=Attributes(INT=2, FIN=6),
        cores=("wizard",),
        abilities=("basic_blasts",),
        spells=("fire_bolt",),
    )
    foe_p = _profile("foe", level=20, attrs=Attributes(STR=2, AGI=2), cores=("fighter",))
    b0 = Battle(
        RULES,
        [
            Entrant(
                "W",
                "A",
                wiz_plain,
                ListedAgent(turns=[CastSpell("fire_bolt", targets=("F",), aims=1)]),
                pos=(2, 4),
            ),
            Entrant(
                "F",
                "B",
                foe_p,
                ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)]),
                pos=(4, 4),
            ),
        ],
        _RollStreams([8, 6, 6]),  # type: ignore[arg-type]
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    b0.ops.place(b0.state.get("W"), (2, 4))
    b0.ops.place(b0.state.get("F"), (4, 4))
    take_turn(b0, b0.state.get("W"))
    rolled0 = [e for e in b0.log if isinstance(e, AttackRolled) and e.attacker == "W"]
    resolved0 = [e for e in b0.log if isinstance(e, AttackResolved) and e.attacker == "W"]
    assert len(rolled0) == 1 and rolled0[0].crit_dice == 1
    assert len(resolved0) == 1 and resolved0[0].injury == 11

    # With Pinpoint Aim on a targeted Aim spell: at most 1 aim d6 crits (+ d8 crit = 2 crits)
    # -> limit 10 + 2 crits = 12 HP (not 3 crits).
    wiz_p = _profile(
        "wiz_pinpoint",
        level=20,
        attrs=Attributes(INT=2, FIN=6),
        cores=("wizard", "rogue"),
        abilities=("basic_blasts", "quick_hands", "duck_and_roll", "pinpoint_aim"),
        spells=("fire_bolt",),
    )
    b1 = Battle(
        RULES,
        [
            Entrant(
                "W",
                "A",
                wiz_p,
                ListedAgent(turns=[CastSpell("fire_bolt", targets=("F",), aims=1)]),
                pos=(2, 4),
            ),
            Entrant(
                "F",
                "B",
                foe_p,
                ListedAgent(turns=[EndTurn()], block_answers=[Blocks(0, 0)]),
                pos=(4, 4),
            ),
        ],
        _RollStreams([8, 6, 6]),  # type: ignore[arg-type]
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    b1.ops.place(b1.state.get("W"), (2, 4))
    b1.ops.place(b1.state.get("F"), (4, 4))  # dist 2 (within band 2)
    take_turn(b1, b1.state.get("W"))
    rolled = [e for e in b1.log if isinstance(e, AttackRolled) and e.attacker == "W"]
    resolved = [e for e in b1.log if isinstance(e, AttackResolved) and e.attacker == "W"]
    assert len(rolled) == 1 and rolled[0].crit_dice == 2
    assert len(resolved) == 1 and resolved[0].injury == 12

    # Melee-dive check: W casts Fire Bolt from (2,4) at sword-armed F at (4,4) (dist 2).
    # F dives 1 sq to (3,4) (adjacent to W) and should block with Melee Defense (3 vs RD 1).
    armed_p = _profile(
        "armed",
        level=1,
        attrs=Attributes(STR=2, AGI=0),
        loadout=Loadout(weapon="longsword"),
        cores=("fighter",),
    )
    assert armed_p.main.melee_defense == 3
    assert armed_p.main.ranged_defense == 1
    fb_p = _profile(
        "fb_wiz",
        level=1,
        attrs=Attributes(INT=2),
        cores=("wizard",),
        abilities=("basic_blasts",),
        spells=("fire_bolt",),
    )
    b2 = Battle(
        RULES,
        [
            Entrant(
                "W",
                "A",
                fb_p,
                ListedAgent(turns=[CastSpell("fire_bolt", targets=("F",), aims=0)]),
                pos=(2, 4),
            ),
            Entrant(
                "F",
                "B",
                armed_p,
                ListedAgent(
                    turns=[EndTurn()],
                    dives=[Move(((3, 4),))],
                    block_answers=[Blocks(2, 0)],
                ),
                pos=(4, 4),
            ),
        ],
        _RollStreams([4, 2]),  # type: ignore[arg-type]  # d8=4+2=6, free d6=2 -> total 8
        seed=2,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    b2.ops.place(b2.state.get("W"), (2, 4))
    b2.ops.place(b2.state.get("F"), (4, 4))
    take_turn(b2, b2.state.get("W"))
    res2 = [e for e in b2.log if isinstance(e, AttackResolved) and e.attacker == "W"]
    assert len(res2) == 1
    # 2 perfect blocks at Melee Defense 3 = 6 stopped -> 2 HP left (at RD 1 it would be 6 HP left).
    # Note: dive into melee gets NO +1 dive RD bonus; armed 1H longsword MD = 2 + 1 = 3.
    assert b2.state.get("F").pos == (3, 4)
    assert res2[0].injury == 2


def test_precast_spells_ally_targeting_and_multi_sustain_surcharge() -> None:
    """`precast_spells` supports `"spell_id:target_id"` for ally wards and checks multi-sustain
    surcharge (`+2` for a 2nd sustained spell) cleanly before Round 1."""
    from stamina_engine.engine.procedures.magic import apply_precast_spells
    from stamina_engine.engine.timeline import place_everyone
    from stamina_engine.spells.catalog import precast_mode_for
    from stamina_engine.spells.effects import effective_armor, effective_defense_bonuses

    assert precast_mode_for("mage_ward", "v0_14_0") == "self"
    assert precast_mode_for("projected_shield", "v0_14_0") == "none"
    assert precast_mode_for("warding_shell", "v0_14_0") == "none"
    assert precast_mode_for("warding_shell", "all") == "ally"

    abj_p = _profile(
        "abj_pre",
        level=20,
        attrs=Attributes(INT=4, WIL=2),
        cores=("wizard",),
        abilities=("sustained_wards", "wizard_tier2_unlock", "aegis"),
        spells=("mage_ward", "warding_shell"),
        rules=RULES_ALL,
    )
    ally_p = _profile(
        "ally_pre", level=1, attrs=Attributes(STR=2, AGI=2), cores=("fighter",), rules=RULES_ALL
    )
    foe_p = _profile(
        "foe_pre", level=1, attrs=Attributes(STR=2, AGI=2), cores=("fighter",), rules=RULES_ALL
    )
    b = Battle(
        RULES_ALL,
        [
            Entrant(
                "W",
                "A",
                abj_p,
                ListedAgent(turns=[EndTurn()]),
                pos=(2, 4),
                precast_spells=("mage_ward", "warding_shell:F"),
            ),
            Entrant("F", "A", ally_p, ListedAgent(turns=[EndTurn()]), pos=(3, 4)),
            Entrant("E", "B", foe_p, ListedAgent(turns=[EndTurn()]), pos=(6, 4)),
        ],
        Streams(1),
        seed=1,
        round_cap=1,
        check=True,
        field=OPEN_MAP,
    )
    place_everyone(b)
    apply_precast_spells(b)
    w = b.state.get("W")
    f = b.state.get("F")
    assert len(w.sustained) == 2
    assert w.sustain_surcharge == 2
    # 3 (Mage Ward) + 3 (Warding Shell) + 2 (multi-sustain) = 8 held stamina deducted.
    assert w.stamina == abj_p.stamina_max - 8
    assert effective_armor(b.state, w) == 1
    assert effective_defense_bonuses(b.state, b.field, RULES_ALL.grid, f) == (1, 1, 1)
    assert effective_defense_bonuses(b.state, b.field, RULES_ALL.grid, w) == (0, 0, 0)


def test_projected_shield_range_waiver_and_no_stack() -> None:
    """Projected Shield (Abjuration T2 Aegis): 2 actions (2 base/act; 5 at esc 0), Range 2 + WIL
    (Self or visible ally), +2 Melee/Ranged Def, pairs with Abjuration Specialist odd-INT waivers,
    and never stacks with Arcane Shield or another Projected Shield on the same attack."""
    from stamina_engine.engine.timeline import place_everyone, take_turn

    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=3),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
        rules=RULES,
    )
    ally_p = _profile(
        "ally",
        level=20,
        attrs=Attributes(STR=2, AGI=2),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
        rules=RULES,
    )
    # 1) Range 2 + WIL(1) = 3: out of range at dist 4 -> not offered; in range at dist 3 -> fires!
    #    Non-specialist pays 2 + 3 = 5 stam and advances escalation 0 -> 2.
    wiz_ns = _profile(
        "wiz_ns",
        level=20,
        attrs=Attributes(INT=2, WIL=1),
        cores=("wizard",),
        abilities=("sustained_wards", "wizard_tier2_unlock", "aegis"),
        spells=("mage_ward", "projected_shield"),
        rules=RULES,
    )
    b_far = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, ListedAgent(turns=[Attack("AL"), EndTurn()], commit=[1]),
                    pos=(6, 4)),
            Entrant("AL", "A", ally_p, ListedAgent(turns=[EndTurn()], block_answers=[Blocks(1, 0)]),
                    pos=(5, 4)),
            Entrant("W", "A", wiz_ns, ListedAgent(turns=[EndTurn()],
                    uses=[UseAbility("projected_shield:AL")]), pos=(1, 4)),  # dist 4 > 2+WIL(1)=3
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_far)
    b_far.state.order = ("AT", "AL", "W")
    take_turn(b_far, b_far.state.get("AT"))
    assert not [e for e in b_far.log if isinstance(e, SpellDeclared)]

    b_in = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, ListedAgent(turns=[Attack("AL"), EndTurn()], commit=[1]),
                    pos=(6, 4)),
            Entrant("AL", "A", ally_p, ListedAgent(turns=[EndTurn()], block_answers=[Blocks(1, 0)]),
                    pos=(5, 4)),
            Entrant("W", "A", wiz_ns, ListedAgent(turns=[EndTurn()],
                    uses=[UseAbility("projected_shield:AL")]), pos=(2, 4)),  # dist 3 == 2+WIL(1)
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_in)
    b_in.state.order = ("AT", "AL", "W")
    take_turn(b_in, b_in.state.get("AT"))
    decls_in = [e for e in b_in.log if isinstance(e, SpellDeclared)]
    assert len(decls_in) == 1
    assert decls_in[0].spell == "projected_shield"
    assert decls_in[0].actions == 2 and decls_in[0].cost == 5
    assert b_in.state.get("W").trackers.actions_this_turn == 2

    # 2) Abjuration Specialist INT 2 (1 waiver -> 4 stam, esc 0->1) & INT 4 (2 waivers -> 4 stam,
    #    esc 0->0) + no-stacking: when W1 projects shield on AL, W2 is NOT offered a second shield!
    wiz_sp2 = _profile(
        "wiz_sp2",
        level=20,
        attrs=Attributes(INT=2, WIL=1),
        cores=("wizard",),
        abilities=("abjuration_specialist", "sustained_wards", "wizard_tier2_unlock", "aegis"),
        spells=("mage_ward", "projected_shield"),
        rules=RULES,
    )
    wiz_sp4 = _profile(
        "wiz_sp4",
        level=20,
        attrs=Attributes(INT=4, WIL=1),
        cores=("wizard",),
        abilities=("abjuration_specialist", "sustained_wards", "wizard_tier2_unlock", "aegis"),
        spells=("mage_ward", "projected_shield"),
        rules=RULES,
    )
    b_sp = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, ListedAgent(turns=[Attack("AL"), EndTurn()], commit=[1]),
                    pos=(6, 4)),
            Entrant("AL", "A", ally_p, ListedAgent(turns=[EndTurn()], block_answers=[Blocks(1, 0)]),
                    pos=(5, 4)),
            Entrant("W1", "A", wiz_sp2, ListedAgent(turns=[EndTurn()],
                    uses=[UseAbility("projected_shield:AL")]), pos=(3, 4)),
            Entrant("W2", "A", wiz_sp4, ListedAgent(turns=[EndTurn()],
                    uses=[UseAbility("projected_shield:AL")]), pos=(4, 5)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_sp)
    b_sp.state.order = ("AT", "AL", "W1", "W2")
    take_turn(b_sp, b_sp.state.get("AT"))
    decls_sp = [e for e in b_sp.log if isinstance(e, SpellDeclared)]
    assert len(decls_sp) == 1 and decls_sp[0].caster == "W1" and decls_sp[0].cost == 4
    assert b_sp.state.get("W1").trackers.actions_this_turn == 1
    assert b_sp.state.get("W1").abj_free_esc_used == 1
    assert b_sp.state.get("W2").trackers.actions_this_turn == 0

    # 3) Self-cast fallback (no Arcane Shield known, only Projected Shield) with INT 4 Specialist:
    #    both actions waived -> 4 stam, esc stays 0!
    b_self = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, ListedAgent(turns=[Attack("W4"), EndTurn()], commit=[1]),
                    pos=(5, 4)),
            Entrant("W4", "A", wiz_sp4, ListedAgent(turns=[EndTurn()],
                    block_answers=[Blocks(1, 0)], uses=[UseAbility("projected_shield")]),
                    pos=(6, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_self)
    b_self.state.order = ("AT", "W4")
    take_turn(b_self, b_self.state.get("AT"))
    decls_self = [e for e in b_self.log if isinstance(e, SpellDeclared)]
    assert len(decls_self) == 1
    assert decls_self[0].spell == "projected_shield" and decls_self[0].cost == 4
    assert b_self.state.get("W4").trackers.actions_this_turn == 0
    assert b_self.state.get("W4").abj_free_esc_used == 2

    # 4) Cross-spell no-stack: target uses Arcane Shield -> ally with Projected Shield not offered.
    arc_p = _profile(
        "arc",
        level=20,
        attrs=Attributes(INT=2, WIL=1),
        cores=("wizard",),
        abilities=("reactive_wards",),
        spells=("arcane_shield",),
        rules=RULES,
    )
    b_xs = Battle(
        RULES,
        [
            Entrant("AT", "B", foe_p, ListedAgent(turns=[Attack("AR"), EndTurn()], commit=[1]),
                    pos=(5, 4)),
            Entrant("AR", "A", arc_p, ListedAgent(turns=[EndTurn()],
                    block_answers=[Blocks(1, 0)], uses=[UseAbility("arcane_shield")]),
                    pos=(6, 4)),
            Entrant("W4", "A", wiz_sp4, ListedAgent(turns=[EndTurn()],
                    uses=[UseAbility("projected_shield:AR")]), pos=(7, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_xs)
    b_xs.state.order = ("AT", "AR", "W4")
    take_turn(b_xs, b_xs.state.get("AT"))
    decls_xs = [e for e in b_xs.log if isinstance(e, SpellDeclared)]
    assert [(e.caster, e.spell) for e in decls_xs] == [("AR", "arcane_shield")]
    assert b_xs.state.get("W4").trackers.actions_this_turn == 0


def test_universal_slowed_restrained_paralyzed_and_bind_recast_solver() -> None:
    """Universal conditions (Slowed, Restrained, Paralyzed) via Bind Person:
    - Slowed (1-4): halves Free Movement (round half up); keeps holds/OAs/blocks normal.
    - Restrained (5-9): 0 Free Move, full Dash distance at +1 stam, +1 on actions/Melee+Ranged
      blocks/Poised Guard/OA steps (counting toward OA cap), NO Mental block penalty, holds intact.
    - Paralyzed (10-12): breaks active holds/sustains and disables actions/OAs/physical blocks.
    - best_mental_block accounts for existing_bind on recasts (same vs different caster)."""
    from stamina_engine.engine.events import HoldEnded, OpportunityDeclared, Spent
    from stamina_engine.engine.procedures.movement import move_options
    from stamina_engine.engine.procedures.opportunity import OAContext, can_make_oa
    from stamina_engine.engine.timeline import place_everyone, take_turn
    from stamina_engine.rules.block_solver import best_mental_block

    # 1) Slowed (Bind 3): Movement 7 (AGI 3) halves half-up -> 4; Movement 5 (AGI 0) -> 3;
    #    holds are NOT broken and setting holds remains legal.
    monk_p = _profile(
        "m_agi3",
        level=20,
        attrs=Attributes(AGI=3, FIN=2, WIL=0),
        cores=("monk",),
        loadout=Loadout(weapon="dagger", grip="one", armor="none"),
        rules=RULES,
    )
    slow_p = _profile(
        "f_agi0",
        level=20,
        attrs=Attributes(STR=2, AGI=0, FIN=0, WIL=0),
        cores=("fighter",),
        loadout=Loadout(weapon="dagger", grip="one", armor="none"),
        rules=RULES,
    )
    foe_p = _profile(
        "foe",
        level=20,
        attrs=Attributes(STR=2, AGI=1),
        cores=("fighter",),
        loadout=Loadout(weapon="longsword", grip="one", armor="none"),
        rules=RULES,
    )
    b = Battle(
        RULES,
        [
            Entrant(
                "M",
                "A",
                monk_p,
                ListedAgent(turns=[EndTurn(), EndTurn()], block_answers=[Blocks(1, 0)]),
                pos=(4, 4),
            ),
            Entrant("S", "A", slow_p, ListedAgent(turns=[EndTurn()]), pos=(2, 4)),
            Entrant(
                "E",
                "B",
                foe_p,
                ListedAgent(
                    turns=[Move(((5, 3),)), Attack("M"), EndTurn()],
                    commit=[1],
                    avoids=[Avoid()],
                ),
                pos=(5, 4),
            ),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b)
    m = b.state.get("M")
    s = b.state.get("S")
    e = b.state.get("E")
    b.ops.set_hold(m, "E", 2)
    b.ops.apply_bind("E", "E:bind_person:1", m, 3)
    b.ops.apply_bind("E", "E:bind_person:2", s, 3)
    assert m.holds.get("E") == 2  # Slowed does NOT break holds!
    b.ops.start_turn(m)
    assert m.free_move_left == 4  # Movement 7 -> round_half_up(7/2) = 4
    b.ops.end_turn(m)
    b.ops.start_turn(s)
    assert s.free_move_left == 3  # Movement 5 -> round_half_up(5/2) = 3
    b.ops.end_turn(s)

    # 2) Restrained (Bind 6): 0 Free Move, full 3-sq Dash (AGI 3) at +1 stam, OAs allowed at
    #    +1/step counting toward OA cap (FIN 0 dagger needs hold; FIN 2 dagger works at cost 2!),
    #    Melee/Ranged blocks cost +1 (1P = 2 stam), Mental blocks stay +0!
    b.ops.apply_bind("E", "E:bind_person:1", m, 6)
    b.ops.apply_bind("E", "E:bind_person:2", s, 6)
    assert m.holds.get("E") == 2  # Restrained does NOT break holds!
    b.ops.start_turn(m)
    assert m.free_move_left == 0
    mv_m = move_options(b, m, on_turn=True)
    assert mv_m is not None
    # AGI 3 dashes 3 squares (no 1-sq cap!), costing 1 base + 1 restrained = 2 stam.
    assert mv_m.price_by_length[3] == 2
    b.ops.end_turn(m)

    # OA cap test: S (FIN 0, cap 1, dagger base 1, no hold) cannot OA while Restrained (1+1=2 > 1);
    # M (FIN 2, cap 2, dagger base 1) CAN OA while Restrained (1+1=2 <= 2)!
    assert can_make_oa(b, s, e, (3, 4), OAContext()) is False
    assert can_make_oa(b, m, e, (5, 4), OAContext()) is True

    # Melee block while Restrained pays +1 (1P costs 2 instead of 1); Poised Guard costs +1 held!
    from stamina_engine.abilities.cores import POISED_GUARD_1

    # Unarmored Monk normally pays 1 held/block; Restrained pays 1 + 1 = 2 held/block.
    assert POISED_GUARD_1.usable(b, m, "before_blocks", {"attacker": "E", "damage": 8}) is True
    b.ops.spend_hold(m, "E", 1)  # down to 1 held -> not enough for Restrained Poised Guard (2)!
    assert POISED_GUARD_1.usable(b, m, "before_blocks", {"attacker": "E", "damage": 8}) is False

    # Verify actual Melee block spend = 2 for Blocks(1, 0) while Restrained, and Mental block = 1.
    from stamina_engine.engine.procedures.melee import declare_blocks
    from stamina_engine.rules.exchange import AttackRoll, StepRoll

    b_blk = Battle(
        RULES,
        [
            Entrant(
                "M",
                "A",
                monk_p,
                ListedAgent(
                    turns=[EndTurn()],
                    block_answers=[Blocks(1, 0), Blocks(1, 0)],
                    oas=[OATake("main", 1)],
                ),
                pos=(4, 4),
            ),
            Entrant("E", "B", foe_p, ListedAgent(turns=[EndTurn()]), pos=(5, 4)),
        ],
        Streams(7),
        seed=7,
        field=OPEN_MAP,
    )
    place_everyone(b_blk)
    bm = b_blk.state.get("M")
    be = b_blk.state.get("E")
    b_blk.ops.apply_bind("E", "E:bind_person:1", bm, 6)
    roll8 = AttackRoll((StepRoll((6,), 8, 0),))
    declare_blocks(b_blk, be, bm, roll8, defense=3, ranged=False, armor=0, defense_kind="melee")
    declare_blocks(b_blk, be, bm, roll8, defense=3, ranged=False, armor=0, defense_kind="mental")
    blk_spends = [ev.amount for ev in b_blk.log if isinstance(ev, Spent) and ev.category == "block"]
    assert blk_spends == [2, 1]  # Melee 1P = 2 (+1 Restrained), Mental 1P = 1 (+0!)

    # Verify actual OA step spend while Restrained = base 1 + 1 = 2 stam (not banned!).
    from stamina_engine.engine.procedures.opportunity import opportunity_attack

    opportunity_attack(b_blk, bm, be, (5, 4), OAContext())
    assert any(isinstance(ev, OpportunityDeclared) and ev.attacker == "M" for ev in b_blk.log)
    oa_spends = [
        ev.amount for ev in b_blk.log if isinstance(ev, Spent) and ev.category == "opportunity"
    ]
    assert oa_spends == [2]

    # 3) Paralyzed (Bind 10) via Bind Person DOES break active holds into returning stamina.
    from stamina_engine.core.dice import ScriptedDice

    enc_p = _profile(
        "enc",
        level=20,
        attrs=Attributes(INT=2, WIL=1),
        cores=("wizard",),
        abilities=("bindings",),
        spells=("bind_person",),
        rules=RULES,
    )

    class _RollStreams:
        def __init__(self, faces: list[int]) -> None:
            self._src = ScriptedDice(faces)

        def dice(self, name: str) -> ScriptedDice:
            return self._src

    b_par = Battle(
        RULES,
        [
            Entrant("W", "A", enc_p, ListedAgent(turns=[CastSpell("bind_person", targets=("T",)),
                    EndTurn()], sustain_keeps=[SustainKeep()]), pos=(2, 4)),
            Entrant("T", "B", monk_p, ListedAgent(turns=[EndTurn()],
                    block_answers=[Blocks(0, 0)]), pos=(4, 4)),
        ],
        _RollStreams([6, 6]),  # type: ignore[arg-type]
        seed=1,
        field=OPEN_MAP,
    )
    place_everyone(b_par)
    bt = b_par.state.get("T")
    b_par.ops.set_hold(bt, "W", 2)
    take_turn(b_par, b_par.state.get("W"))
    assert bt.is_paralyzed and not bt.holds
    assert any(isinstance(ev, HoldEnded) and ev.who == "T" for ev in b_par.log)

    # 4) best_mental_block recast fix: at existing_bind=6 (same caster), against total=10 (MDef 3,
    #    10 stam), 2 blocks leaves unblocked=4 -> 6+4=10 (Paralyzed!); solver must block >=3 steps
    #    to stay under 10, whereas against a DIFFERENT caster unblocked<=6 has 0 effect -> 0 blocks!
    same_c = best_mental_block(
        10, 3, 0, 10, RULES, "bind_person", existing_bind=6, same_bind_caster=True
    )
    assert same_c.injury < 4  # blocks enough to avoid 6 + 4 = 10 Paralyzed!
    other_c = best_mental_block(
        10, 3, 0, 10, RULES, "bind_person", existing_bind=6, same_bind_caster=False
    )
    assert other_c.injury < 10 and other_c.cost < same_c.cost  # only needs 1 blk vs non-stacking!
    other_lo = best_mental_block(
        6, 3, 0, 10, RULES, "bind_person", existing_bind=6, same_bind_caster=False
    )
    assert other_lo.blocks == Blocks(0, 0)  # unblocked 6 <= existing 6 -> 0 effect, don't block!


