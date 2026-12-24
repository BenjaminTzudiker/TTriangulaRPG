"""Class trees, AP/prerequisite validation, build_to_toml, and derivation candidate abilities
(Packet: Class Trees, Candidate Abilities, Costs)."""

from __future__ import annotations

import pytest

from stamina_engine.abilities.tree import CORE_TREES, TIER_UNLOCKS, TREE_ABILITIES, tree_schema
from stamina_engine.agents.decisions import Avoid, Move, OATake
from stamina_engine.agents.listed import Listed
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.engine.events import OpportunityAvoided, OpportunityDeclared
from stamina_engine.grid.battlefield import parse_map
from stamina_engine.model.build import (
    Attributes,
    Build,
    Loadout,
    ability_cost,
    build_to_toml,
    validate,
)
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import load_table
from stamina_engine.rules.ruleset import BASELINE, preset

RULES = preset(BASELINE)
TABLE = load_table(equipment_for(RULES))


class Dice:
    def __init__(self, faces: dict[str, list[int]]) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in faces.items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources[name]


def _make_build(
    *,
    level: int = 10,
    attrs: Attributes | None = None,
    cores: tuple[str, ...] = ("fighter",),
    abilities: tuple[str, ...] = (),
    loadout: Loadout | None = None,
    budget: str = "check",
) -> Build:
    return Build(
        name="test",
        level=level,
        attributes=attrs or Attributes(STR=2, AGI=1, FIN=1),
        loadouts=(("main", loadout or Loadout(armor="none", weapon="longsword", grip="one")),),
        cores=cores,
        abilities=abilities,
        budget=budget,
    )


def test_tree_catalog_covers_all_packet_abilities() -> None:
    assert len(TREE_ABILITIES) == 99
    assert "quick_throw" in TREE_ABILITIES
    assert {"duelist", "off_balance", "slip_away", "clean_escape", "trained_guard"} <= set(
        TREE_ABILITIES
    )
    assert {
        "heavy_impact",
        "lock_down",
        "shield_wall",
        "bind_the_blade",
        "measured_tempo",
        "sand_in_the_eyes",
        "hit_and_run",
        "pinpoint_aim",
        "merciless",
        "circle_the_guard",
        "swift_step",
        "fluid_reserve",
        "disrupting_strike",
        "closing_charge",
    } <= set(TREE_ABILITIES)
    assert set(CORE_TREES) == {"fighter", "rogue", "barbarian", "monk"}
    for t in CORE_TREES:
        assert (t, 2) in TIER_UNLOCKS
        assert (t, 3) in TIER_UNLOCKS
    schema_135 = tree_schema("v0_13_5")
    assert len(schema_135["abilities"]) == 46  # type: ignore[arg-type]
    assert "patient_opportunist" not in {
        a["id"] for a in schema_135["abilities"]  # type: ignore[attr-defined]
    }
    schema_134 = tree_schema("v0_13_4")
    assert len(schema_134["abilities"]) == 32  # type: ignore[arg-type]
    assert "patient_opportunist" not in {
        a["id"] for a in schema_134["abilities"]  # type: ignore[attr-defined]
    }
    schema_133 = tree_schema("v0_13_3")
    assert len(schema_133["abilities"]) == 28  # type: ignore[arg-type]
    assert "patient_opportunist" in {
        a["id"] for a in schema_133["abilities"]  # type: ignore[attr-defined]
    }


def test_tree_prerequisites_and_ap_costs() -> None:
    # Level 4 has 2 AP (levels 1 and 4): fighter core (1) + Tier 1 feature (1) = 2 AP.
    b = _make_build(level=4, cores=("fighter",), abilities=("great_weapon_training",))
    assert ability_cost(b.cores, RULES, b.attributes.INT, b.abilities) == 2
    validate(b, RULES, TABLE)

    # Level 2 only has 1 AP under v0.14.0 (digits 1/4/7): core + feature is over budget.
    with pytest.raises(BudgetError):
        validate(
            _make_build(level=2, cores=("fighter",), abilities=("great_weapon_training",)),
            RULES,
            TABLE,
        )

    # Tier 1 feature without its tree core is rejected.
    with pytest.raises(ConfigError, match="Fighter core"):
        validate(
            _make_build(level=10, cores=("rogue",), abilities=("great_weapon_training",)),
            RULES,
            TABLE,
        )

    # Tier 2 feature needs Tier 2 unlock ability.
    with pytest.raises(ConfigError, match="Battle-Ready"):
        validate(
            _make_build(level=10, cores=("fighter",), abilities=("hard_to_shake",)),
            RULES,
            TABLE,
        )
    validate(
        _make_build(level=10, cores=("fighter",), abilities=("battle_ready", "hard_to_shake")),
        RULES,
        TABLE,
    )

    # Explicit prereq (Intercept requires Interpose; Hold the Line requires Hard to Shake).
    with pytest.raises(ConfigError, match="Interpose"):
        validate(
            _make_build(level=10, cores=("fighter",), abilities=("battle_ready", "intercept")),
            RULES,
            TABLE,
        )
    validate(
        _make_build(
            level=11,
            cores=("fighter",),
            abilities=("interpose", "battle_ready", "intercept"),
        ),
        RULES,
        TABLE,
    )

    # Multi-tree feature (Sweep: Fighter T2 OR Barbarian T1) works via Barbarian core alone.
    validate(_make_build(level=10, cores=("barbarian",), abilities=("sweep",)), RULES, TABLE)

    # Tier 4 feature (Hold the Line in v0.14.0) needs T2 + T3 + T4 unlocks + explicit prereq.
    with pytest.raises(ConfigError, match="Fighter Tier 4"):
        validate(
            _make_build(
                level=20,
                cores=("fighter",),
                abilities=("battle_ready", "hard_to_shake", "hold_the_line"),
            ),
            RULES,
            TABLE,
        )
    with pytest.raises(ConfigError, match="Stand Your Ground"):
        validate(
            _make_build(
                level=20,
                cores=("fighter",),
                abilities=(
                    "battle_ready",
                    "hard_to_shake",
                    "last_stand",
                    "hold_the_line",
                ),
            ),
            RULES,
            TABLE,
        )
    validate(
        _make_build(
            level=20,
            cores=("fighter",),
            abilities=(
                "battle_ready",
                "hard_to_shake",
                "stand_your_ground",
                "last_stand",
                "hold_the_line",
            ),
        ),
        RULES,
        TABLE,
    )

    # Sandbox / ignore budget skips EP/AP & tree prerequisite checks.
    validate(
        _make_build(
            level=1,
            cores=(),
            abilities=("hold_the_line", "sweep"),
            budget="ignore",
        ),
        RULES,
        TABLE,
    )


def test_build_to_toml_roundtrip() -> None:
    original = Build(
        name="hero",
        level=7,
        attributes=Attributes(STR=2, AGI=2, FIN=1, WIL=1),
        loadouts=(
            ("main", Loadout(armor="light", weapon="longsword", grip="one", off_hand="shield")),
            ("unarmed", Loadout(armor="light")),
        ),
        cores=("fighter",),
        abilities=("interpose", "battle_ready"),
        budget="check",
    )
    text = build_to_toml(original)
    parsed = Build.from_toml("hero", text)
    assert parsed == original


def test_great_weapon_training_adds_reach_only_to_base_3_melee() -> None:
    gs = derive(
        _make_build(
            cores=("fighter",),
            abilities=("great_weapon_training",),
            loadout=Loadout(armor="none", weapon="greatsword", grip="two"),
        ),
        RULES,
        TABLE,
    )
    assert gs.main.weapon is not None and gs.main.weapon.reach == 2

    # Base-2 weapon (longsword 2H) does NOT get +1 reach.
    ls = derive(
        _make_build(
            cores=("fighter",),
            abilities=("great_weapon_training",),
            loadout=Loadout(armor="none", weapon="longsword", grip="two"),
        ),
        RULES,
        TABLE,
    )
    assert ls.main.weapon is not None and ls.main.weapon.reach == 1


def test_long_stride_increases_movement_even_past_8() -> None:
    fast = derive(
        _make_build(
            level=50,
            attrs=Attributes(AGI=6),
            cores=("monk",),
            abilities=("long_stride",),
            loadout=Loadout(armor="none"),
        ),
        RULES,
        TABLE,
    )
    # Base 5 + 3 (odd AGI 1,3,5) + 1 (Long Stride) = 9
    assert fast.main.movement == 9


def test_martial_artist_unarmed_stats_and_oa_without_hold() -> None:
    # Pre-0.14.0 Martial Artist (1d4 + 1 + max(STR, AGI, FIN), OA cap 1 + FIN); v0.14.0's
    # T2-unlock Martial Artist (1d4 + 1 + max(STR, FIN), standard cap) is in v0.14.0 tests.
    rules_135 = preset("v0.13.5")
    # Both hands free: 1d4 + 1 + max(STR, AGI, FIN) = 1d4 + 5; MD gets weapon + even FIN.
    ma = derive(
        _make_build(
            level=30,
            attrs=Attributes(STR=1, AGI=2, FIN=4),
            cores=("monk",),
            abilities=("martial_artist",),
            loadout=Loadout(armor="none"),
        ),
        rules_135,
        TABLE,
    )
    assert ma.main.unarmed is not None
    assert str(ma.main.unarmed.damage) == "1d4 + 5"
    # Base 2 + even AGI(2)=1 + melee weapon(+1) + even FIN(4)=2 => 6
    assert ma.main.melee_defense == 6
    assert ma.main.unarmed_oa_free is True
    # 1 + FIN(4) = 5 (instead of 1 + odd_count(4) = 3)
    assert ma.main.unarmed_oa_cap == 5
    assert ma.main.oa_cap == 5

    # Holding a shield disables Martial Artist (both hands are no longer free).
    with_shield = derive(
        _make_build(
            level=30,
            attrs=Attributes(STR=2, AGI=2, FIN=4),
            cores=("monk",),
            abilities=("martial_artist",),
            loadout=Loadout(armor="none", off_hand="shield"),
        ),
        rules_135,
        TABLE,
    )
    assert with_shield.main.unarmed is not None
    assert str(with_shield.main.unarmed.damage) == "3"  # plain 1 + STR(2)
    assert with_shield.main.unarmed_oa_free is False
    assert with_shield.main.unarmed_oa_cap is None

    # In battle: Martial Artist makes a 2-step unarmed OA without any held stamina (cap = 1+FIN = 5;
    # costs 1 + 2 = 3 <= 5, whereas standard odd-FIN cap would be 1 + 2 = 3? With FIN=2: standard
    # cap is 1 + 1 = 2, Martial Artist cap is 1 + 2 = 3, allowing a 2-step unarmed OA!).
    ma_fin2 = derive(
        _make_build(
            level=10,
            attrs=Attributes(STR=0, AGI=0, FIN=2),
            cores=("monk",),
            abilities=("martial_artist",),
            loadout=Loadout(armor="none"),
        ),
        rules_135,
        TABLE,
    )
    assert ma_fin2.main.unarmed_oa_cap == 3  # 1 + 2 = 3, fits 2 steps (1 + 2 = 3)
    field = parse_map(".....\n.....\n.....")
    mover = derive(_make_build(level=1, attrs=Attributes(STR=2, AGI=1, FIN=1)), rules_135, TABLE)
    a = Listed(turns=[Move(((3, 1),))], avoids=[Avoid(())])
    m = Listed(oas=[OATake("unarmed", 2)])
    res = Battle(
        rules_135,
        [
            Entrant("A", "A", mover, a, "", (2, 1)),
            Entrant("M", "B", ma_fin2, m, "", (1, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1], "attack:M": [2, 2]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    oas = [e for e in res.log if isinstance(e, OpportunityDeclared)]
    assert len(oas) == 1
    assert (oas[0].attacker, oas[0].weapon, oas[0].steps) == ("M", "unarmed", 2)


def test_brawler_unarmed_stats_and_oa_without_hold() -> None:
    br = derive(
        _make_build(
            level=15,
            attrs=Attributes(STR=3, AGI=0, FIN=2),
            cores=("barbarian",),
            abilities=("brawler",),
            loadout=Loadout(armor="none"),
        ),
        RULES,
        TABLE,
    )
    assert br.main.unarmed is not None
    assert str(br.main.unarmed.damage) == "1d6 + 4"
    # Base 2 + melee weapon(+1) + even FIN(2)=1 => 4
    assert br.main.melee_defense == 4
    assert br.main.unarmed_oa_free is True
    assert br.main.unarmed_oa_cap is None  # Brawler uses normal 1 + odd FIN cap (2)
    assert br.main.oa_cap == 2

    # Mover leaving Brawler's reach must pay to avoid (unarmed OA requires 0 hold).
    field = parse_map(".....\n.....\n.....")
    mover = derive(_make_build(level=1, attrs=Attributes(STR=2, AGI=1, FIN=1)), RULES, TABLE)
    a = Listed(turns=[Move(((3, 1),))], avoids=[Avoid(("B",))])
    res = Battle(
        RULES,
        [
            Entrant("A", "A", mover, a, "", (2, 1)),
            Entrant("B", "B", br, Listed(), "", (1, 1)),
        ],
        Dice({"initiative": [12, 12, 1, 1]}),
        seed=0,
        round_cap=1,
        check=True,
        field=field,
    ).run()
    assert any(isinstance(e, OpportunityAvoided) and e.enemies == ("B",) for e in res.log)
