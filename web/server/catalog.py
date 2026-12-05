"""Scenario, map, build, ruleset, and AI catalog + Match Spec loader (MegaMek/MekHQ boundary)."""

import sys
import tomllib
from collections.abc import Mapping
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from typing import Any

from stamina_engine.core.errors import ConfigError
from stamina_engine.experiments.scenario import (
    AgentSpec,
    CombatantSpec,
    Scenario,
    load_scenario,
    ruleset_from_spec,
    scenario_from_toml,
)
from stamina_engine.grid.battlefield import Battlefield, Cell, library_maps, load_map, parse_map
from stamina_engine.model.build import Build, load_build
from stamina_engine.model.equipment import library_tables
from stamina_engine.model.objectives import ObjectiveSpec, Zone
from stamina_engine.rules.ruleset import BASELINE, PRESETS, RuleSet, preset

AI_PRESETS: list[dict[str, Any]] = [
    {
        "id": "tactical_v2",
        "label": "Tactical v2 (Smart Holds, Dashes, Prone, Abilities)",
        "spec": {
            "kind": "tactical",
            "commit": "chipkill",
            "target": "smart",
            "holds": "smart",
            "dash": "proactive",
            "prone": "smart",
            "abilities": "use",
        },
    },
    {
        "id": "npc_disciplined_v2",
        "label": "NPC: Disciplined v2 (Smart Holds & Dashes)",
        "spec": {
            "kind": "npc",
            "profile": "disciplined_2step",
            "holds": "smart",
            "dash": "proactive",
            "prone": "smart",
            "abilities": "use",
        },
    },
    {
        "id": "tactical_chipkill",
        "label": "Tactical v1 (Chip-Kill)",
        "spec": {"kind": "tactical", "commit": "chipkill"},
    },
    {
        "id": "npc_disciplined",
        "label": "NPC: Disciplined 2-Step",
        "spec": {"kind": "npc", "profile": "disciplined_2step"},
    },
    {
        "id": "npc_cautious",
        "label": "NPC: Cautious",
        "spec": {"kind": "npc", "profile": "cautious"},
    },
    {
        "id": "npc_berserker",
        "label": "NPC: Berserker",
        "spec": {"kind": "npc", "profile": "berserker"},
    },
    {
        "id": "npc_minion",
        "label": "NPC: Minion",
        "spec": {"kind": "npc", "profile": "minion"},
    },
    {
        "id": "tactical_objective",
        "label": "Tactical (Objective-First)",
        "spec": {"kind": "tactical", "commit": "chipkill", "objective": "first"},
    },
]

# Highlighted presets at the top of the selector; all PRESETS remain selectable.
PREFERRED_RULESETS: tuple[str, ...] = (
    BASELINE,
    "v0.13.2",
    "v0.13.1",
    "v0.13.0",
    "v0.12.4",
    "v0.12.3",
    "v0.12.2",
    "v0.12.1",
    "v0.12.0",
    "v0.11.6",
    "v0.10.1",
    "v0.9",
)


def _scenarios_dir() -> Path:
    return Path(str(files("stamina_engine.data").joinpath("scenarios")))


def _library_scenario_ids() -> set[str]:
    return {p.stem for p in _scenarios_dir().glob("*.toml")}


def _reject_path_chars(value: str, kind: str) -> str:
    if not value or "/" in value or "\\" in value or ".." in value or "\x00" in value:
        raise ConfigError(f"invalid {kind} identifier {value!r}")
    return value


def _safe_ruleset(raw: object) -> RuleSet:
    """Resolve a ruleset from untrusted JSON without permitting filesystem reads or plugins."""
    if isinstance(raw, str):
        if raw not in PRESETS:
            raise ConfigError(f"unknown ruleset preset {raw!r}")
        return preset(raw)
    if isinstance(raw, Mapping):
        if "file" in raw or "plugins" in raw:
            raise ConfigError("file-based rulesets and plugins are not allowed via API")
        base_name = raw.get("preset")
        if base_name is not None and (not isinstance(base_name, str) or base_name not in PRESETS):
            raise ConfigError(f"unknown ruleset preset {base_name!r}")
        return ruleset_from_spec(dict(raw), Path("."))
    raise ConfigError(f"ruleset must be a preset name or inline object, got {type(raw).__name__}")


def _load_library_scenario(path: Path) -> Scenario | None:
    """Load a library scenario TOML, returning None for non-scenario files (e.g. sweeps).

    If a scenario names a ruleset preset that isn't loaded in this process (for instance when
    the repo switched to a newer packet version while an older web server was still running),
    fall back to loading it under BASELINE rather than silently dropping the library scenario.
    """
    try:
        text = path.read_text()
    except OSError:
        return None
    try:
        parsed = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    if not isinstance(parsed.get("scenario"), dict):
        return None
    try:
        return load_scenario(path)
    except ConfigError as exc:
        if "no preset" not in str(exc):
            return None
        # Replace only the scenario's preset reference with BASELINE as a safe fallback.
        patched_lines: list[str] = []
        section = ""
        replaced = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                section = stripped
            if section == "[scenario]" and not replaced and stripped.startswith("ruleset"):
                patched_lines.append(f'ruleset = "{BASELINE}"')
                replaced = True
            elif section == "[ruleset]" and not replaced and stripped.startswith("preset"):
                patched_lines.append(f'preset = "{BASELINE}"')
                replaced = True
            else:
                patched_lines.append(line)
        try:
            sc = scenario_from_toml("\n".join(patched_lines) + "\n", base_dir=path.parent)
        except (ConfigError, OSError, ValueError):
            return None
        print(
            f"[web] scenario {path.stem!r} referenced unknown preset ({exc}); "
            f"loaded under {BASELINE}",
            file=sys.stderr,
            flush=True,
        )
        return sc
    except (OSError, ValueError):
        return None


def list_scenarios() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    folder = _scenarios_dir()
    for path in sorted(folder.glob("*.toml")):
        s = _load_library_scenario(path)
        if s is None:
            continue
        teams: dict[str, int] = {}
        for c in s.combatants:
            teams[c.team] = teams.get(c.team, 0) + 1
        out.append(
            {
                "id": path.stem,
                "name": s.name,
                "arena": s.arena,
                "map": s.battlefield.name if s.battlefield is not None else None,
                "map_size": (
                    [s.battlefield.width, s.battlefield.height]
                    if s.battlefield is not None
                    else None
                ),
                "ruleset": s.rules.name,
                "round_cap": s.round_cap,
                "seed": s.seed,
                "teams": teams,
                "combatants": [
                    {
                        "id": c.id,
                        "team": c.team,
                        "build": c.build.name,
                        "agent": c.agent if isinstance(c.agent, str) else dict(c.agent),
                    }
                    for c in s.combatants
                ],
                "objectives": [
                    {"id": o.id, "kind": o.kind, "team": o.team, "deadline": o.deadline}
                    for o in s.objectives
                ],
            }
        )
    # Put rich grid skirmishes near the top, all-adjacent duels after.
    priority = [
        "party_3v3",
        "hold_hill_3v3",
        "archer_cover",
        "reach_chokepoint",
        "one_v_three_corridor",
        "breakthrough_3v3",
        "extraction_3v3",
        "duel_open",
    ]
    rank = {name: i for i, name in enumerate(priority)}
    out.sort(
        key=lambda item: (
            0 if item["arena"] == "map" else 1,
            rank.get(item["id"], 999),
            item["id"],
        )
    )
    return out


def list_rulesets() -> list[dict[str, Any]]:
    rest = sorted(k for k in PRESETS if k not in PREFERRED_RULESETS)
    ordered = list(dict.fromkeys([*PREFERRED_RULESETS, *rest]))
    out: list[dict[str, Any]] = []
    for name in ordered:
        if name not in PRESETS:
            continue
        rs = preset(name)
        out.append(
            {
                "name": name,
                "digest": rs.short_digest(),
                "baseline": name == BASELINE,
            }
        )
    return out


def list_builds() -> list[str]:
    folder = Path(str(files("stamina_engine.data").joinpath("builds")))
    return sorted(p.stem for p in folder.glob("*.toml"))


def catalog() -> dict[str, Any]:
    return {
        "baseline_ruleset": BASELINE,
        "scenarios": list_scenarios(),
        "rulesets": list_rulesets(),
        "maps": library_maps(),
        "builds": list_builds(),
        "ai_presets": AI_PRESETS,
    }


def _cell(val: object, where: str) -> Cell:
    if (
        isinstance(val, list | tuple)
        and len(val) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) for v in val)
    ):
        return (int(val[0]), int(val[1]))
    raise ConfigError(f"{where}: expected [x, y], got {val!r}")


def _take_spawn(
    field: Battlefield | None,
    spec: object,
    used: dict[str, int],
    who: str,
) -> Cell | None:
    if spec is None:
        return None
    if field is None:
        raise ConfigError(f"{who}: spawn given without a map")
    if isinstance(spec, str):
        cells = field.spawn(spec)
        idx = used.get(spec, 0)
        if idx >= len(cells):
            raise ConfigError(f"spawn marker {spec!r} exhausted for {who}")
        used[spec] = idx + 1
        return cells[idx]
    return _cell(spec, f"{who}.spawn")


def scenario_from_match_spec(spec: Mapping[str, Any]) -> tuple[Scenario, int]:
    """Build a `(Scenario, seed)` from either a library scenario reference or an inline
    JSON Match Spec (the MegaMek/MekHQ entry point). All library references are strictly
    allowlisted so untrusted HTTP callers cannot traverse the filesystem."""
    scenario_id = spec.get("scenario")
    if isinstance(scenario_id, str) and scenario_id:
        _reject_path_chars(scenario_id, "scenario")
        if scenario_id not in _library_scenario_ids():
            raise ConfigError(f"unknown library scenario {scenario_id!r}")
        path = _scenarios_dir() / f"{scenario_id}.toml"
        sc = _load_library_scenario(path)
        if sc is None:
            sc = load_scenario(path)
        if spec.get("ruleset"):
            rs: RuleSet = _safe_ruleset(spec["ruleset"])
            sc = sc.with_rules(rs)
        if "round_cap" in spec and spec["round_cap"] is not None:
            rc = max(1, min(200, int(spec["round_cap"])))
            sc = replace(sc, round_cap=rc)
        seed = int(spec["seed"]) if spec.get("seed") is not None else sc.seed
        return sc, seed

    # Custom inline Match Spec
    name = str(spec.get("name") or "custom-match")
    rules = _safe_ruleset(spec.get("ruleset") or BASELINE)
    round_cap = max(1, min(200, int(spec.get("round_cap", 30))))
    seed = int(spec.get("seed", 1))
    legend = {str(k): str(v) for k, v in dict(spec.get("legend", {})).items()}
    field: Battlefield | None = None
    if spec.get("map_text"):
        field = parse_map(str(spec["map_text"]), str(spec.get("map_name") or "inline"), legend)
    elif spec.get("map"):
        map_name = _reject_path_chars(str(spec["map"]), "map")
        if map_name not in set(library_maps()):
            raise ConfigError(f"unknown library map {map_name!r}")
        field = load_map(map_name, None, legend)

    raw_combatants = spec.get("combatants")
    if not isinstance(raw_combatants, list) or not raw_combatants:
        raise ConfigError("Match Spec needs either 'scenario' or a non-empty 'combatants' list")
    known_builds = set(list_builds())
    used_spawns: dict[str, int] = {}
    combatants: list[CombatantSpec] = []
    for entry in raw_combatants:
        if not isinstance(entry, Mapping):
            raise ConfigError("each combatant must be an object")
        cid = str(entry.get("id") or "")
        if not cid:
            raise ConfigError("combatant missing 'id'")
        team = str(entry.get("team") or cid)
        build_spec = entry.get("build")
        if isinstance(build_spec, str):
            _reject_path_chars(build_spec, "build")
            if build_spec not in known_builds:
                raise ConfigError(f"{cid}: unknown library build {build_spec!r}")
            build: Build = load_build(build_spec)
        else:
            raise ConfigError(f"{cid}: 'build' must be a library build name")
        agent: AgentSpec = entry.get("agent") or {"kind": "tactical", "commit": "chipkill"}
        loadout = str(entry.get("loadout") or "")
        pos = _take_spawn(field, entry.get("spawn"), used_spawns, cid)
        combatants.append(CombatantSpec(cid, team, build, agent, loadout, pos))

    equipment = str(spec.get("equipment") or "")
    if equipment:
        _reject_path_chars(equipment, "equipment")
        if equipment not in set(library_tables()):
            raise ConfigError(f"unknown library equipment table {equipment!r}")

    zones: list[Zone] = []
    for z in spec.get("zones", []):
        zid = str(z["id"])
        if "marker" in z and field is not None:
            cells = field.spawn(str(z["marker"]))
        elif "cells" in z:
            cells = tuple(_cell(c, f"zone {zid}") for c in z["cells"])
        else:
            raise ConfigError(f"zone {zid} needs 'marker' or 'cells'")
        zones.append(Zone(zid, cells))
    zones_by_id = {z.id: z for z in zones}

    objectives: list[ObjectiveSpec] = []
    for o in spec.get("objectives", []):
        oid = str(o["id"])
        kind = str(o["kind"])
        team = str(o["team"])
        who = tuple(str(w) for w in o.get("who", [c.id for c in combatants if c.team == team]))
        zone = zones_by_id.get(str(o["zone"])) if o.get("zone") else None
        objectives.append(
            ObjectiveSpec(
                id=oid,
                kind=kind,
                team=team,
                who=who,
                deadline=int(o.get("deadline", round_cap)),
                zone=zone,
                count=int(o.get("count", len(who))) if kind != "hold" else 0,
                control=str(o.get("control", "")),
                score=str(o.get("score", "")),
                rounds=int(o.get("rounds", 0)),
            )
        )

    sc = Scenario(
        name=name,
        rules=rules,
        combatants=tuple(combatants),
        round_cap=round_cap,
        trials=1,
        seed=seed,
        dice=str(spec.get("dice", "named")),
        arena="map" if field is not None else "all_adjacent",
        battlefield=field,
        equipment=equipment,
        zones=tuple(zones),
        objectives=tuple(objectives),
    )
    return sc, seed
