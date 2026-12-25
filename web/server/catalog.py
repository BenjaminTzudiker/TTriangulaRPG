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

from web.server.library import CustomLibrary, build_from_sanitized, validate_slug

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
    "v0.13.5",
    "v0.13.4",
    "v0.13.3",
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
        "magic_3v3_field",
        "magic_3v3_choke",
        "magic_2v2_open",
        "party_3v3",
        "hold_hill_3v3",
        "archer_cover",
        "reach_chokepoint",
        "one_v_three_corridor",
        "breakthrough_3v3",
        "extraction_3v3",
        "duel_open",
        "magic_l1_duel",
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


def get_builtin_build(name: str) -> dict[str, Any]:
    """Return a built-in library build in Character Creator format (for cloning)."""
    _reject_path_chars(name, "build")
    if name not in set(list_builds()):
        raise ConfigError(f"unknown library build {name!r}")
    b = load_build(name)
    return {
        "id": name,
        "name": name.replace("_", " ").replace("-", " ").title(),
        "source": "builtin",
        "ruleset": BASELINE,
        "notes": "",
        "build": b.to_dict(),
    }


def _normalized_map_text(field: Battlefield) -> str:
    """Render a Battlefield's terrain using only canonical terrain chars (`.`/`#`/`=`/`o`/`>`),
    stripping spawn letters so canvas editors have clean terrain + explicit `[x, y]` spawns."""
    sym = {"floor": ".", "wall": "#", "low": "=", "pillar": "o", "exit": ">"}
    lines: list[str] = []
    for y in range(field.height):
        row_chars = [sym.get(field.terrain((x, y)).name, ".") for x in range(field.width)]
        lines.append("".join(row_chars))
    return "\n".join(lines)


def get_builtin_scenario_spec(scenario_id: str) -> dict[str, Any]:
    """Return a built-in library scenario normalized into Scenario Creator format (for cloning)."""
    _reject_path_chars(scenario_id, "scenario")
    if scenario_id not in _library_scenario_ids():
        raise ConfigError(f"unknown library scenario {scenario_id!r}")
    path = _scenarios_dir() / f"{scenario_id}.toml"
    sc = _load_library_scenario(path)
    if sc is None:
        sc = load_scenario(path)
    first_team = sc.combatants[0].team if sc.combatants else ""
    spec: dict[str, Any] = {
        "name": f"{sc.name} (Copy)",
        "ruleset": sc.rules.name,
        "round_cap": sc.round_cap,
        "seed": sc.seed,
        "arena": sc.arena,
        "combatants": [
            {
                "id": c.id,
                "team": c.team,
                "build": c.build.name,
                "loadout": c.loadout or c.build.loadouts[0][0],
                "spawn": list(c.pos) if c.pos is not None else None,
                "default_controller": "human" if c.team == first_team else "ai",
                "agent": c.agent if isinstance(c.agent, str) else dict(c.agent),
                **(
                    {"precast_spells": list(c.precast_spells)}
                    if c.precast_spells
                    else {}
                ),
            }
            for c in sc.combatants
        ],
        "zones": [
            {"id": z.id, "cells": [list(cell) for cell in z.cells]} for z in sc.zones
        ],
        "objectives": [
            {
                "id": o.id,
                "kind": o.kind,
                "team": o.team,
                "who": list(o.who),
                "zone": o.zone.id if o.zone is not None else None,
                "deadline": o.deadline,
                "count": o.count,
                "control": o.control,
                "score": o.score,
                "rounds": o.rounds,
            }
            for o in sc.objectives
        ],
    }
    if sc.battlefield is not None:
        spec["map_name"] = sc.battlefield.name
        spec["map_text"] = _normalized_map_text(sc.battlefield)
    return {
        "id": scenario_id,
        "name": f"{sc.name} (Copy)",
        "source": "builtin",
        "notes": "",
        "spec": spec,
    }


def _custom_scenario_summary(
    record: Mapping[str, Any],
    library: CustomLibrary | None = None,
) -> dict[str, Any]:
    raw_spec = record.get("spec")
    spec: Mapping[str, Any] = raw_spec if isinstance(raw_spec, Mapping) else {}
    raw_combs_obj = spec.get("combatants")
    raw_combs: list[Any] = raw_combs_obj if isinstance(raw_combs_obj, list) else []
    teams: dict[str, int] = {}
    combatants_out: list[dict[str, Any]] = []
    for entry in raw_combs:
        if not isinstance(entry, Mapping):
            continue
        cid = str(entry.get("id") or "")
        team = str(entry.get("team") or cid)
        teams[team] = teams.get(team, 0) + 1
        b = entry.get("build")
        if isinstance(b, str):
            bname = b
        elif isinstance(b, Mapping):
            bname = str(b.get("name") or "inline")
        else:
            bname = "custom"
        combatants_out.append(
            {
                "id": cid,
                "team": team,
                "build": bname,
                "agent": entry.get("agent", {"kind": "tactical", "commit": "chipkill"}),
            }
        )
    map_size: list[int] | None = None
    has_map = bool(spec.get("map_text") or spec.get("map"))
    arena = str(spec.get("arena") or ("map" if has_map else "all_adjacent"))
    if arena == "map" and spec.get("map_text"):
        rows = [
            r
            for r in str(spec["map_text"]).splitlines()
            if r.strip() and not r.startswith(";")
        ]
        if rows:
            map_size = [len(rows[0]), len(rows)]
    elif arena == "map" and spec.get("map") and str(spec["map"]) in set(library_maps()):
        try:
            f = load_map(str(spec["map"]))
            map_size = [f.width, f.height]
        except ConfigError:
            pass
    raw_objs = spec.get("objectives")
    objs: list[Any] = raw_objs if isinstance(raw_objs, list) else []
    map_label = (
        str(spec.get("map_name") or spec.get("map") or ("custom" if arena == "map" else ""))
        or None
    )
    return {
        "id": f"custom:{record['id']}",
        "custom_id": record["id"],
        "source": "custom",
        "name": str(record.get("name") or record["id"]),
        "arena": arena,
        "map": map_label,
        "map_size": map_size,
        "ruleset": str(spec.get("ruleset") or BASELINE),
        "round_cap": int(spec.get("round_cap", 30)),
        "seed": int(spec.get("seed", 1)),
        "teams": teams,
        "combatants": combatants_out,
        "objectives": [
            {
                "id": str(o.get("id", "")),
                "kind": str(o.get("kind", "")),
                "team": str(o.get("team", "")),
                "deadline": int(o.get("deadline", spec.get("round_cap", 30))),
            }
            for o in objs
            if isinstance(o, Mapping)
        ],
    }


def catalog(library: CustomLibrary | None = None) -> dict[str, Any]:
    builtin_scenarios = [{**s, "source": "builtin"} for s in list_scenarios()]
    custom_scenarios = (
        [_custom_scenario_summary(r, library) for r in library.list_scenarios()]
        if library is not None
        else []
    )
    custom_characters = (
        [
            {
                "id": r["id"],
                "ref": f"custom:{r['id']}",
                "name": r["name"],
                "source": "custom",
                "level": r.get("build", {}).get("level", 1),
                "cores": r.get("build", {}).get("cores", []),
                "abilities": r.get("build", {}).get("abilities", []),
                "loadouts": list((r.get("build", {}).get("loadouts") or {}).keys()),
                "ruleset": r.get("ruleset", BASELINE),
                "updated_at": r.get("updated_at", 0),
            }
            for r in library.list_characters()
        ]
        if library is not None
        else []
    )
    return {
        "baseline_ruleset": BASELINE,
        "scenarios": builtin_scenarios,
        "custom_scenarios": custom_scenarios,
        "rulesets": list_rulesets(),
        "maps": library_maps(),
        "builds": list_builds(),
        "custom_characters": custom_characters,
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


def _resolve_build_spec(
    cid: str,
    build_spec: object,
    known_builds: set[str],
    library: CustomLibrary | None,
) -> Build:
    if isinstance(build_spec, str):
        if build_spec.startswith("custom:"):
            custom_id = build_spec.removeprefix("custom:")
            validate_slug(custom_id, "custom build")
            if library is None or not library.has_character(custom_id):
                raise ConfigError(f"{cid}: unknown custom character {custom_id!r}")
            return library.get_character_build(custom_id)
        _reject_path_chars(build_spec, "build")
        if build_spec not in known_builds:
            raise ConfigError(f"{cid}: unknown library build {build_spec!r}")
        return load_build(build_spec)
    if isinstance(build_spec, Mapping):
        bname = str(build_spec.get("name") or f"{cid}_build")
        clean_src = {k: v for k, v in build_spec.items() if k != "name"}
        return build_from_sanitized(bname, clean_src)
    raise ConfigError(f"{cid}: 'build' must be a build name, 'custom:<id>', or inline build object")


def resolve_match_spec(
    spec: Mapping[str, Any],
    library: CustomLibrary | None = None,
) -> dict[str, Any]:
    """Expand any `custom:<id>` scenario or build references into a self-contained frozen
    Match Spec dict so active rooms, undo replays, and saved rooms remain immutable even
    if the user later edits or deletes custom characters or scenarios."""
    out: dict[str, Any] = dict(spec)
    scenario_id = spec.get("scenario")
    if isinstance(scenario_id, str) and scenario_id.startswith("custom:"):
        sid = scenario_id.removeprefix("custom:")
        validate_slug(sid, "custom scenario")
        if library is None or not library.has_scenario(sid):
            raise ConfigError(f"unknown custom scenario {sid!r}")
        rec = library.get_scenario(sid)
        base_spec = dict(rec["spec"])
        # Merge caller overrides (ruleset, seed, round_cap, title, ai_agent, seats, ai_delay_ms)
        merged: dict[str, Any] = dict(base_spec)
        for k in (
            "ruleset",
            "seed",
            "round_cap",
            "title",
            "ai_agent",
            "ai_delay_ms",
            "player_id",
            "player_name",
            "precast_overrides",
        ):
            if spec.get(k) is not None:
                merged[k] = spec[k]
        # Default seats from scenario combatants' `default_controller` unless caller overrode.
        raw_caller_seats = spec.get("seats")
        caller_seats: Mapping[str, Any] = (
            raw_caller_seats if isinstance(raw_caller_seats, Mapping) else {}
        )
        default_seats: dict[str, dict[str, Any]] = {}
        for entry in merged.get("combatants", []):
            if not isinstance(entry, Mapping):
                continue
            cid = str(entry.get("id") or "")
            dc = entry.get("default_controller")
            if cid and dc in ("human", "ai"):
                seat_def: dict[str, Any] = {"controller": str(dc)}
                if entry.get("agent") is not None and not merged.get("ai_agent"):
                    seat_def["ai_agent"] = entry["agent"]
                default_seats[cid] = seat_def
        if default_seats or caller_seats:
            merged["seats"] = {**default_seats, **dict(caller_seats)}
        if not merged.get("title"):
            merged["title"] = rec.get("name") or sid
        out = merged

    # Inline any `custom:<id>` builds in `combatants` so room snapshots are frozen.
    if isinstance(out.get("combatants"), list):
        frozen_combs: list[Any] = []
        default_seats_inline: dict[str, dict[str, Any]] = {}
        for entry in out["combatants"]:
            if not isinstance(entry, Mapping):
                frozen_combs.append(entry)
                continue
            cdict = dict(entry)
            bref = cdict.get("build")
            if isinstance(bref, str) and bref.startswith("custom:"):
                cid_slug = bref.removeprefix("custom:")
                validate_slug(cid_slug, "custom build")
                if library is None or not library.has_character(cid_slug):
                    raise ConfigError(
                        f"{cdict.get('id', '?')}: unknown custom character {cid_slug!r}"
                    )
                crec = library.get_character(cid_slug)
                cdict["build"] = {"name": cid_slug, **dict(crec["build"])}
            if cdict.get("id") and cdict.get("default_controller") in ("human", "ai"):
                seat_def = {"controller": str(cdict["default_controller"])}
                if cdict.get("agent") is not None and not out.get("ai_agent"):
                    seat_def["ai_agent"] = cdict["agent"]
                default_seats_inline[str(cdict["id"])] = seat_def
            frozen_combs.append(cdict)
        out["combatants"] = frozen_combs
        if default_seats_inline:
            raw_existing = out.get("seats")
            existing_seats: Mapping[str, Any] = (
                raw_existing if isinstance(raw_existing, Mapping) else {}
            )
            out["seats"] = {**default_seats_inline, **dict(existing_seats)}
    return out


def _apply_precast_overrides(sc: Scenario, raw: Any) -> Scenario:
    if not isinstance(raw, Mapping):
        return sc
    updated: list[CombatantSpec] = []
    changed = False
    for c in sc.combatants:
        if c.id in raw:
            val = raw[c.id]
            if not isinstance(val, list | tuple):
                raise ConfigError(f"{c.id}: precast_overrides entry must be a list")
            updated.append(replace(c, precast_spells=tuple(str(s) for s in val if str(s))))
            changed = True
        else:
            updated.append(c)
    return replace(sc, combatants=tuple(updated)) if changed else sc


def scenario_from_match_spec(
    spec: Mapping[str, Any],
    library: CustomLibrary | None = None,
) -> tuple[Scenario, int]:
    """Build a `(Scenario, seed)` from a library scenario reference, a `custom:<id>`
    scenario, or an inline JSON Match Spec (the MegaMek/MekHQ entry point). All library
    references are strictly allowlisted so untrusted HTTP callers cannot traverse the
    filesystem."""
    scenario_id = spec.get("scenario")
    if isinstance(scenario_id, str) and scenario_id:
        if scenario_id.startswith("custom:"):
            resolved = resolve_match_spec(spec, library)
            return scenario_from_match_spec(resolved, library)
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
        sc = _apply_precast_overrides(sc, spec.get("precast_overrides"))
        return sc, seed

    # Custom inline Match Spec
    name = str(spec.get("name") or "custom-match")
    rules = _safe_ruleset(spec.get("ruleset") or BASELINE)
    round_cap = max(1, min(200, int(spec.get("round_cap", 30))))
    seed = int(spec.get("seed", 1))
    legend = {str(k): str(v) for k, v in dict(spec.get("legend", {})).items()}
    arena_hint = str(spec.get("arena") or "")
    field: Battlefield | None = None
    if arena_hint != "all_adjacent":
        if spec.get("map_text"):
            field = parse_map(
                str(spec["map_text"]), str(spec.get("map_name") or "inline"), legend
            )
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
        build = _resolve_build_spec(cid, entry.get("build"), known_builds, library)
        agent: AgentSpec = entry.get("agent") or {"kind": "tactical", "commit": "chipkill"}
        loadout = str(entry.get("loadout") or "")
        pos = (
            _take_spawn(field, entry.get("spawn"), used_spawns, cid)
            if field is not None
            else None
        )
        raw_precast = entry.get("precast_spells") or ()
        if not isinstance(raw_precast, list | tuple):
            raise ConfigError(f"{cid}: precast_spells must be a list")
        precast = tuple(str(s) for s in raw_precast if str(s))
        combatants.append(CombatantSpec(cid, team, build, agent, loadout, pos, precast))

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
    sc = _apply_precast_overrides(sc, spec.get("precast_overrides"))
    return sc, seed
