"""Builds: only what a player chooses. Every number is derived (see derive.py)."""

import json
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from stamina_engine.abilities.tree import (
    CASTER_TREES,
    TREE_ABILITIES,
    non_core_keystone_count,
    tree_ability_cost,
    validate_tree_abilities,
)
from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.core.mathx import tri
from stamina_engine.data import load_toml
from stamina_engine.model.equipment import ATTRIBUTES, EquipmentTable
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import (
    COMBAT_SPELLS,
    UTILITY_SPELLS,
    is_active_combat_spell,
    is_known_combat_spell,
    is_known_utility_spell,
)

cites = (
    "Packet: Character Creation",
    "Packet: Class Trees",
    "Packet: Abilities",
    "Packet: Costs",
    "Packet: Magic",
    "Packet: Spells",
    "Ledger CP-4",
    "Ledger CP-5",
)


@dataclass(frozen=True)
class Attributes:
    STR: int = 0
    AGI: int = 0
    FIN: int = 0
    INT: int = 0
    WIL: int = 0
    CUN: int = 0

    def get(self, name: str) -> int:
        if name not in ATTRIBUTES:
            raise ConfigError(f"no attribute {name!r}")
        value: int = getattr(self, name)
        return value

    def as_dict(self) -> dict[str, int]:
        return {a: self.get(a) for a in ATTRIBUTES}


@dataclass(frozen=True)
class Loadout:
    """What's in each hand and what's worn. off_hand is a shield or a weapon name."""

    armor: str = "none"
    weapon: str | None = None
    grip: str = "one"
    off_hand: str | None = None


@dataclass(frozen=True)
class Build:
    name: str
    level: int
    attributes: Attributes
    loadouts: tuple[tuple[str, Loadout], ...]
    cores: tuple[str, ...] = ()
    proficiencies: frozenset[str] = field(default_factory=frozenset)
    budget: str = "check"  # "ignore" only for parity builds the review called illustrative
    abilities: tuple[str, ...] = ()  # class-tree, classless, and legacy candidate abilities
    spells: tuple[str, ...] = ()  # known combat spells (Packet 0.14.0+)
    utility_spells: tuple[str, ...] = ()  # non-combat SP utility spells (Packet 0.14.0+)
    sp_attributes: Attributes = field(default_factory=Attributes)  # SP attr ranks 0..4 (0.14.0+)

    @staticmethod
    def from_dict(name: str, data: dict[str, Any]) -> "Build":
        try:
            loadouts = tuple((n, Loadout(**d)) for n, d in data["loadouts"].items())
            return Build(
                name=name,
                level=int(data["level"]),
                attributes=Attributes(**data.get("attributes", {})),
                loadouts=loadouts,
                cores=tuple(data.get("cores", ())),
                proficiencies=frozenset(data.get("proficiencies", ())),
                budget=str(data.get("budget", "check")),
                abilities=tuple(data.get("abilities", ())),
                spells=tuple(data.get("spells", ())),
                utility_spells=tuple(data.get("utility_spells", ())),
                sp_attributes=Attributes(**data.get("sp_attributes", {})),
            )
        except (KeyError, TypeError) as exc:
            raise ConfigError(f"build {name}: {exc}") from exc

    @staticmethod
    def from_toml(name: str, text: str) -> "Build":
        return Build.from_dict(name, tomllib.loads(text))

    def to_dict(self) -> dict[str, Any]:
        """Serialize build choices to a plain JSON/TOML-compatible dict."""
        loadouts: dict[str, dict[str, Any]] = {}
        for lo_name, lo in self.loadouts:
            entry: dict[str, Any] = {"armor": lo.armor}
            if lo.weapon is not None:
                entry["weapon"] = lo.weapon
                entry["grip"] = lo.grip
            if lo.off_hand is not None:
                entry["off_hand"] = lo.off_hand
            loadouts[lo_name] = entry
        out: dict[str, Any] = {
            "level": self.level,
            "attributes": self.attributes.as_dict(),
            "cores": list(self.cores),
            "loadouts": loadouts,
        }
        if self.abilities:
            out["abilities"] = list(self.abilities)
        if self.spells:
            out["spells"] = list(self.spells)
        if self.utility_spells:
            out["utility_spells"] = list(self.utility_spells)
        sp_non_zero = {k: v for k, v in self.sp_attributes.as_dict().items() if v != 0}
        if sp_non_zero:
            out["sp_attributes"] = self.sp_attributes.as_dict()
        if self.proficiencies:
            out["proficiencies"] = sorted(self.proficiencies)
        if self.budget != "check":
            out["budget"] = self.budget
        return out


def _toml_key(k: str) -> str:
    return k if k.replace("_", "").replace("-", "").isalnum() else json.dumps(k)


def _toml_val(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, dict):
        items = ", ".join(f"{_toml_key(str(k))} = {_toml_val(val)}" for k, val in v.items())
        return "{ " + items + " }"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_val(x) for x in v) + "]"
    raise ConfigError(f"can't serialize {v!r} to TOML")


def build_to_toml(build: Build) -> str:
    """Serialize a Build to canonical TOML loadable by Build.from_toml / load_build."""
    lines: list[str] = [f"level = {build.level}"]
    attrs = {k: v for k, v in build.attributes.as_dict().items() if v != 0}
    lines.append(f"attributes = {_toml_val(attrs)}")
    lines.append(f"cores = {_toml_val(list(build.cores))}")
    if build.abilities:
        lines.append(f"abilities = {_toml_val(list(build.abilities))}")
    if build.spells:
        lines.append(f"spells = {_toml_val(list(build.spells))}")
    if build.utility_spells:
        lines.append(f"utility_spells = {_toml_val(list(build.utility_spells))}")
    sp_attrs = {k: v for k, v in build.sp_attributes.as_dict().items() if v != 0}
    if sp_attrs:
        lines.append(f"sp_attributes = {_toml_val(sp_attrs)}")
    if build.proficiencies:
        lines.append(f"proficiencies = {_toml_val(sorted(build.proficiencies))}")
    if build.budget != "check":
        lines.append(f"budget = {_toml_val(build.budget)}")
    for lo_name, lo in build.loadouts:
        entry: dict[str, object] = {}
        if lo.weapon is not None:
            entry["weapon"] = lo.weapon
            entry["grip"] = lo.grip
        if lo.off_hand is not None:
            entry["off_hand"] = lo.off_hand
        entry["armor"] = lo.armor
        lines.append(f"loadouts.{_toml_key(lo_name)} = {_toml_val(entry)}")
    return "\n".join(lines) + "\n"


def load_build(name: str) -> Build:
    """A library build from data/builds/<name>.toml (parity builds: "parity/<name>")."""
    return Build.from_dict(name, load_toml("builds", *f"{name}.toml".split("/")))


def core_proficiencies(cores: tuple[str, ...]) -> frozenset[str]:
    table = load_toml("cores.toml")["cores"]
    granted: set[str] = set()
    for core in cores:
        if core not in table:
            raise ConfigError(f"no core ability {core!r}")
        granted.update(table[core]["proficiencies"])
    return frozenset(granted)


def expertise_cost(attributes: Attributes) -> int:
    """The Nth attribute point costs N (Packet: Costs)."""
    return sum(tri(v) for v in attributes.as_dict().values())


def ability_cost(
    cores: tuple[str, ...],
    rules: RuleSet,
    intelligence: int = 0,
    abilities: Sequence[str] = (),
) -> int:
    """Total AP cost of Class Cores, non-core Keystones, and non-Keystone tree/classless abilities
    (minus free Tier-1 spell-category grants from Wizard/Cleric cores; Packet: Costs, Magic)."""
    res = rules.resources
    in_fight = res.core_abilities_mode() == "in_fight"
    ver = res.ability_catalog_version()
    non_core_ks = non_core_keystone_count(abilities, in_fight_cores=in_fight, version=ver)
    keystone_ap = res.total_keystone_cost(len(cores), non_core_ks, intelligence)
    other_ap = tree_ability_cost(
        abilities,
        in_fight_cores=in_fight,
        cores=cores,
        version=ver,
        exclude_keystones=True,
    )
    return keystone_ap + other_ap


def extra_spell_sp_cost(
    abilities: Sequence[str], spells: Sequence[str], *, spell_catalog: str = "all"
) -> int:
    """Skill Point cost of combat spells beyond 1 free spell per unlocked spell category."""
    owned_cats = {
        aid for aid in abilities if aid in TREE_ABILITIES and TREE_ABILITIES[aid].spell_category
    }
    covered: set[str] = set()
    # Match spells belonging to a single owned category first, then multi-category (Warding Shell).
    def _cats(sid: str) -> tuple[str, ...]:
        sp = COMBAT_SPELLS[sid]
        if spell_catalog == "v0_14_0" and sid == "mage_ward":
            return ("sustained_wards",)
        if spell_catalog == "v0_14_0" and sid == "arcane_shield":
            return ("reactive_wards",)
        if spell_catalog == "v0_14_0" and sid == "rebuke":
            return ("phantasms",)
        return sp.category_ids

    ordered = sorted(
        (sid for sid in spells if sid in COMBAT_SPELLS),
        key=lambda sid: sum(1 for cid in _cats(sid) if cid in owned_cats),
    )
    free = 0
    for sid in ordered:
        for cid in _cats(sid):
            if cid in owned_cats and cid not in covered:
                covered.add(cid)
                free += 1
                break
    return max(0, len(ordered) - free)


def skill_point_cost(build: Build, rules: RuleSet) -> int:
    """Total Skill Points spent on SP attribute bonuses, extra combat spells, and utility spells."""
    res = rules.resources
    attr_sp = sum(res.sp_attribute_cost(v) for v in build.sp_attributes.as_dict().values())
    spell_sp = extra_spell_sp_cost(
        build.abilities, build.spells, spell_catalog=res.spell_catalog_version()
    )
    util_sp = len(build.utility_spells)
    return attr_sp + spell_sp + util_sp


def validate(build: Build, rules: RuleSet, table: EquipmentTable) -> None:
    """Check budgets, class-tree & spell prerequisites, and that each loadout is wieldable."""
    res = rules.resources
    for attr, value in build.attributes.as_dict().items():
        if not 0 <= value <= 6:
            raise BudgetError(f"{build.name}: {attr} {value} outside 0..6")
    for attr, sp_val in build.sp_attributes.as_dict().items():
        if not 0 <= sp_val <= 4:
            raise BudgetError(f"{build.name}: SP {attr} {sp_val} outside 0..4")
        if sp_val > 0 and res.skill_point_attr_curve() == "none":
            raise ConfigError(f"{build.name}: SP attribute bonuses require v0.14.0+")
    if build.budget not in ("check", "ignore"):
        raise ConfigError(f"{build.name}: budget must be check or ignore")
    if len(set(build.cores)) != len(build.cores):
        raise ConfigError(f"{build.name}: a core ability is listed twice")
    core_proficiencies(build.cores)
    if build.budget == "check":
        if not res.allows_spells():
            for core in build.cores:
                if core in CASTER_TREES:
                    raise ConfigError(f"{build.name}: {core} core requires v0.14.0+")
        elif res.spell_catalog_version() == "v0_14_0" and "cleric" in build.cores:
            raise ConfigError(f"{build.name}: Cleric is shelved in v0.14.0")
    in_fight = res.core_abilities_mode() == "in_fight"
    spell_cat = res.spell_catalog_version()
    tree_errors = validate_tree_abilities(
        build.cores,
        build.abilities,
        check_prereqs=build.budget == "check",
        in_fight_cores=in_fight,
        attributes=build.attributes.as_dict(),
        version=res.ability_catalog_version(),
        spell_catalog=spell_cat,
    )
    if tree_errors:
        raise ConfigError(f"{build.name}: {tree_errors[0]}")
    if build.spells or build.utility_spells:
        if not res.allows_spells():
            raise ConfigError(f"{build.name}: spells require v0.14.0+")
        if len(set(build.spells)) != len(build.spells):
            raise ConfigError(f"{build.name}: a combat spell is listed twice")
        if len(set(build.utility_spells)) != len(build.utility_spells):
            raise ConfigError(f"{build.name}: a utility spell is listed twice")
        owned_cats = {
            aid
            for aid in build.abilities
            if aid in TREE_ABILITIES and TREE_ABILITIES[aid].spell_category
        }
        owned_schools = {
            TREE_ABILITIES[aid].school
            for aid in owned_cats
            if TREE_ABILITIES[aid].school is not None
        }
        for sid in build.spells:
            if not is_known_combat_spell(sid):
                raise ConfigError(f"{build.name}: unknown spell {sid!r}")
            sp = COMBAT_SPELLS[sid]
            if not is_active_combat_spell(sid, spell_cat):
                raise ConfigError(f"{build.name}: {sp.name} is shelved in {spell_cat}")
            if build.budget == "check" and not any(cid in owned_cats for cid in sp.category_ids):
                opts = " or ".join(TREE_ABILITIES[c].name for c in sp.category_ids)
                raise ConfigError(f"{build.name}: {sp.name} requires {opts}")
        for uid in build.utility_spells:
            if not is_known_utility_spell(uid):
                raise ConfigError(f"{build.name}: unknown utility spell {uid!r}")
            usp = UTILITY_SPELLS[uid]
            if spell_cat == "v0_14_0" and usp.tree != "wizard":
                raise ConfigError(f"{build.name}: {usp.name} is shelved in v0.14.0")
            if build.budget == "check":
                if not usp.schools:
                    if usp.tree not in build.cores:
                        raise ConfigError(
                            f"{build.name}: {usp.name} requires {usp.tree.capitalize()} Core"
                        )
                elif not any(sch in owned_schools for sch in usp.schools):
                    opts = " or ".join(sch.capitalize() for sch in usp.schools)
                    raise ConfigError(
                        f"{build.name}: {usp.name} requires any Tier 1 {opts} category"
                    )
    if build.budget == "check":
        spent, budget = expertise_cost(build.attributes), res.expertise_budget(build.level)
        if spent > budget:
            raise BudgetError(f"{build.name}: {spent} Expertise spent, {budget} available")
        intelligence = build.attributes.INT
        spent = ability_cost(build.cores, rules, intelligence, build.abilities)
        budget = res.ability_budget(build.level, intelligence)
        if spent > budget:
            raise BudgetError(f"{build.name}: {spent} AP spent, {budget} available")
        if res.skill_point_attr_curve() != "none":
            sp_spent = skill_point_cost(build, rules)
            sp_budget = res.skill_point_budget(build.level)
            if sp_spent > sp_budget:
                raise BudgetError(f"{build.name}: {sp_spent} SP spent, {sp_budget} available")
    if not build.loadouts:
        raise ConfigError(f"{build.name}: no loadouts")
    for name, lo in build.loadouts:
        table.armor_named(lo.armor)
        if lo.weapon is not None:
            table.weapon(lo.weapon).damage(lo.grip)
        if lo.off_hand is not None:
            if lo.weapon is not None and lo.grip == "two":
                raise ConfigError(f"{build.name}/{name}: two-handed grip with an off hand")
            if not table.is_shield(lo.off_hand):
                table.weapon(lo.off_hand).damage("one")
