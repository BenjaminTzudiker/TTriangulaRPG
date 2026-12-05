"""Builds: only what a player chooses. Every number is derived (see derive.py)."""

import json
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from stamina_engine.abilities.tree import tree_ability_cost, validate_tree_abilities
from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.core.mathx import tri
from stamina_engine.data import load_toml
from stamina_engine.model.equipment import ATTRIBUTES, EquipmentTable
from stamina_engine.rules.ruleset import RuleSet

cites = (
    "Packet: Character Creation",
    "Packet: Class Trees",
    "Packet: Abilities",
    "Packet: Costs",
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
    abilities: tuple[str, ...] = ()  # candidate abilities (cores bring their own); not costed yet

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
    """Each core ability costs 1, +1 per core ability already owned (less Intelligence's
    discount from 0.9.1; Packet: Costs, Intelligence), plus 1 AP per Packet tree ability."""
    res = rules.resources
    core_ap = sum(res.core_cost(owned, intelligence) for owned in range(len(cores)))
    in_fight = res.core_abilities_mode() == "in_fight"
    return core_ap + tree_ability_cost(abilities, in_fight_cores=in_fight)


def validate(build: Build, rules: RuleSet, table: EquipmentTable) -> None:
    """Check budgets, class-tree prerequisites, and that each loadout is wieldable."""
    res = rules.resources
    for attr, value in build.attributes.as_dict().items():
        if not 0 <= value <= 6:
            raise BudgetError(f"{build.name}: {attr} {value} outside 0..6")
    if build.budget not in ("check", "ignore"):
        raise ConfigError(f"{build.name}: budget must be check or ignore")
    if len(set(build.cores)) != len(build.cores):
        raise ConfigError(f"{build.name}: a core ability is listed twice")
    core_proficiencies(build.cores)
    in_fight = res.core_abilities_mode() == "in_fight"
    tree_errors = validate_tree_abilities(
        build.cores,
        build.abilities,
        check_prereqs=build.budget == "check",
        in_fight_cores=in_fight,
        attributes=build.attributes.as_dict(),
        version=res.ability_catalog_version(),
    )
    if tree_errors:
        raise ConfigError(f"{build.name}: {tree_errors[0]}")
    if build.budget == "check":
        spent, budget = expertise_cost(build.attributes), res.expertise_budget(build.level)
        if spent > budget:
            raise BudgetError(f"{build.name}: {spent} Expertise spent, {budget} available")
        intelligence = build.attributes.INT
        spent = ability_cost(build.cores, rules, intelligence, build.abilities)
        budget = res.ability_budget(build.level, intelligence)
        if spent > budget:
            raise BudgetError(f"{build.name}: {spent} AP spent, {budget} available")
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
