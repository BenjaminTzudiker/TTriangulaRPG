"""Persistent custom character & scenario library + JSON/TOML/ZIP import & export.

Pure Python 3.12+ standard library. Persists custom characters under
`<data_dir>/characters/<id>.json` and custom scenarios under
`<data_dir>/scenarios/<id>.json` via atomic write + `os.replace`.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import tomllib
import zipfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from stamina_engine.core.errors import ConfigError
from stamina_engine.experiments.scenario import Scenario, scenario_to_toml
from stamina_engine.model.build import Build, build_to_toml
from stamina_engine.rules.ruleset import BASELINE

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

CHARACTER_FORMAT = "ttriangularpg.character.v1"
SCENARIO_FORMAT = "ttriangularpg.scenario.v1"

ALLOWED_BUILD_KEYS = frozenset(
    {
        "level",
        "attributes",
        "cores",
        "abilities",
        "spells",
        "utility_spells",
        "sp_attributes",
        "proficiencies",
        "budget",
        "loadouts",
    }
)
ALLOWED_LOADOUT_KEYS = frozenset({"armor", "weapon", "grip", "off_hand"})
ALLOWED_ATTR_KEYS = frozenset({"STR", "AGI", "FIN", "INT", "WIL", "CUN"})


def validate_slug(raw: str, kind: str = "id") -> str:
    """Ensure an identifier is a safe, portable lowercase slug (no path traversal)."""
    if not isinstance(raw, str) or not SLUG_RE.match(raw):
        raise ConfigError(
            f"invalid {kind} {raw!r}: use 1-48 lowercase letters, digits, '_' or '-', "
            "starting with a letter or digit"
        )
    return raw


def slugify(raw: str, fallback: str = "custom") -> str:
    """Derive a valid slug from a display name or filename."""
    s = re.sub(r"[^a-z0-9_-]+", "_", raw.strip().lower()).strip("_-")
    if not s or not s[0].isalnum():
        s = f"{fallback}_{s}" if s else fallback
    return s[:48]


def sanitize_build_dict(raw: Mapping[str, Any], name: str = "build") -> dict[str, Any]:
    """Validate and normalize an untrusted build dict (strict key allowlisting)."""
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{name}: build must be an object")
    extra = set(raw.keys()) - ALLOWED_BUILD_KEYS
    if extra:
        raise ConfigError(f"{name}: unknown build fields {sorted(extra)}")
    raw_level = raw.get("level", 1)
    if isinstance(raw_level, bool) or not isinstance(raw_level, int):
        raise ConfigError(f"{name}: level must be an integer")
    level = int(raw_level)
    if not 0 <= level <= 99:
        raise ConfigError(f"{name}: level must be between 0 and 99")

    raw_attrs = raw.get("attributes", {})
    if not isinstance(raw_attrs, Mapping):
        raise ConfigError(f"{name}: attributes must be an object")
    bad_attrs = set(raw_attrs.keys()) - ALLOWED_ATTR_KEYS
    if bad_attrs:
        raise ConfigError(f"{name}: unknown attributes {sorted(bad_attrs)}")
    attrs: dict[str, int] = {}
    for k in ("STR", "AGI", "FIN", "INT", "WIL", "CUN"):
        v = raw_attrs.get(k, 0)
        if isinstance(v, bool) or not isinstance(v, int):
            raise ConfigError(f"{name}: attribute {k} must be an integer")
        attrs[k] = int(v)

    raw_loadouts = raw.get("loadouts")
    if not isinstance(raw_loadouts, Mapping) or not raw_loadouts:
        raise ConfigError(f"{name}: at least one loadout is required")
    loadouts: dict[str, dict[str, Any]] = {}
    for lo_name, lo_val in raw_loadouts.items():
        if not isinstance(lo_name, str) or not lo_name.strip():
            raise ConfigError(f"{name}: loadout name must be a non-empty string")
        if not isinstance(lo_val, Mapping):
            raise ConfigError(f"{name}/{lo_name}: loadout must be an object")
        bad_lo = set(lo_val.keys()) - ALLOWED_LOADOUT_KEYS
        if bad_lo:
            raise ConfigError(f"{name}/{lo_name}: unknown loadout fields {sorted(bad_lo)}")
        entry: dict[str, Any] = {"armor": str(lo_val.get("armor") or "none")}
        w = lo_val.get("weapon")
        if w is not None and str(w) != "":
            entry["weapon"] = str(w)
            entry["grip"] = str(lo_val.get("grip") or "one")
        oh = lo_val.get("off_hand")
        if oh is not None and str(oh) != "":
            entry["off_hand"] = str(oh)
        loadouts[lo_name.strip()] = entry

    raw_cores = raw.get("cores", [])
    if not isinstance(raw_cores, list | tuple):
        raise ConfigError(f"{name}: cores must be a list")
    cores = [str(c) for c in raw_cores if str(c)]

    raw_abils = raw.get("abilities", [])
    if not isinstance(raw_abils, list | tuple):
        raise ConfigError(f"{name}: abilities must be a list")
    abilities = [str(a) for a in raw_abils if str(a)]

    raw_spells = raw.get("spells", [])
    if not isinstance(raw_spells, list | tuple):
        raise ConfigError(f"{name}: spells must be a list")
    spells = [str(s) for s in raw_spells if str(s)]

    raw_utility = raw.get("utility_spells", [])
    if not isinstance(raw_utility, list | tuple):
        raise ConfigError(f"{name}: utility_spells must be a list")
    utility_spells = [str(u) for u in raw_utility if str(u)]

    raw_sp_attrs = raw.get("sp_attributes", {})
    if not isinstance(raw_sp_attrs, Mapping):
        raise ConfigError(f"{name}: sp_attributes must be an object")
    bad_sp_attrs = set(raw_sp_attrs.keys()) - ALLOWED_ATTR_KEYS
    if bad_sp_attrs:
        raise ConfigError(f"{name}: unknown sp_attributes {sorted(bad_sp_attrs)}")
    sp_attrs: dict[str, int] = {}
    for k in ("STR", "AGI", "FIN", "INT", "WIL", "CUN"):
        v = raw_sp_attrs.get(k, 0)
        if isinstance(v, bool) or not isinstance(v, int):
            raise ConfigError(f"{name}: SP attribute {k} must be an integer")
        sp_attrs[k] = int(v)

    raw_profs = raw.get("proficiencies", [])
    if not isinstance(raw_profs, list | tuple):
        raise ConfigError(f"{name}: proficiencies must be a list")
    profs = sorted({str(p) for p in raw_profs if str(p)})

    budget = str(raw.get("budget") or "check")
    if budget not in ("check", "ignore"):
        raise ConfigError(f"{name}: budget must be 'check' or 'ignore'")

    out: dict[str, Any] = {
        "level": level,
        "attributes": attrs,
        "cores": cores,
        "abilities": abilities,
        "loadouts": loadouts,
        "budget": budget,
    }
    if spells:
        out["spells"] = spells
    if utility_spells:
        out["utility_spells"] = utility_spells
    if any(v != 0 for v in sp_attrs.values()):
        out["sp_attributes"] = sp_attrs
    if profs:
        out["proficiencies"] = profs
    return out


def build_from_sanitized(name: str, data: Mapping[str, Any]) -> Build:
    """Parse a sanitized build dictionary into a `sim` Build object."""
    clean = sanitize_build_dict(data, name=name)
    return Build.from_dict(name, clean)


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(blob)
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


class CustomLibrary:
    """Thread-safe store of custom characters and custom scenarios."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir
        self._lock = threading.RLock()
        self._characters: dict[str, dict[str, Any]] = {}
        self._scenarios: dict[str, dict[str, Any]] = {}
        if data_dir is not None:
            self._load_dir(data_dir / "characters", self._characters, "character")
            self._load_dir(data_dir / "scenarios", self._scenarios, "scenario")

    def _load_dir(self, folder: Path, target: dict[str, dict[str, Any]], kind: str) -> None:
        if not folder.is_dir():
            return
        for path in sorted(folder.glob("*.json")):
            try:
                cid = validate_slug(path.stem, kind)
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("root must be a JSON object")
                raw["id"] = cid
                target[cid] = raw
            except (ConfigError, OSError, ValueError, KeyError) as exc:
                print(
                    f"[web] skipping unreadable custom {kind} {path.name}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )

    def _unique_id_locked(self, base: str, existing: Mapping[str, Any]) -> str:
        slug = slugify(base)
        if slug not in existing:
            return slug
        for i in range(2, 1000):
            suffix = f"_{i}"
            cand = f"{slug[: 48 - len(suffix)]}{suffix}"
            if cand not in existing:
                return cand
        raise ConfigError(f"cannot allocate unique id from {base!r}")

    # --- Characters ------------------------------------------------------------------

    def list_characters(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [json.loads(json.dumps(v)) for v in self._characters.values()]
        items.sort(key=lambda d: (-float(d.get("updated_at", 0.0)), str(d.get("id", ""))))
        return items

    def has_character(self, cid: str) -> bool:
        with self._lock:
            return cid in self._characters

    def get_character(self, cid: str) -> dict[str, Any]:
        validate_slug(cid, "character id")
        with self._lock:
            rec = self._characters.get(cid)
            if rec is None:
                raise KeyError(cid)
            return json.loads(json.dumps(rec))  # type: ignore[no-any-return]

    def get_character_build(self, cid: str) -> Build:
        rec = self.get_character(cid)
        return build_from_sanitized(cid, rec["build"])

    def save_character(
        self,
        payload: Mapping[str, Any],
        *,
        cid: str | None = None,
    ) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        raw_build = payload.get("build")
        if not isinstance(raw_build, Mapping):
            # Also accept flat build payloads (e.g. from CLI/TOML tools).
            raw_build = {k: v for k, v in payload.items() if k in ALLOWED_BUILD_KEYS}
        with self._lock:
            if cid is not None:
                slug = validate_slug(cid, "character id")
            elif payload.get("id"):
                slug = validate_slug(str(payload["id"]), "character id")
            else:
                slug = self._unique_id_locked(name or "character", self._characters)
            if not name:
                name = slug.replace("_", " ").replace("-", " ").title()
            clean_build = sanitize_build_dict(raw_build, name=slug)
            # Verify Build.from_dict parses cleanly.
            Build.from_dict(slug, clean_build)
            record: dict[str, Any] = {
                "v": 1,
                "id": slug,
                "name": name,
                "notes": str(payload.get("notes") or ""),
                "ruleset": str(payload.get("ruleset") or BASELINE),
                "build": clean_build,
                "updated_at": time.time(),
            }
            self._characters[slug] = record
            if self.data_dir is not None:
                _atomic_write_json(self.data_dir / "characters" / f"{slug}.json", record)
            return json.loads(json.dumps(record))  # type: ignore[no-any-return]

    def delete_character(self, cid: str) -> None:
        slug = validate_slug(cid, "character id")
        with self._lock:
            if slug not in self._characters:
                raise KeyError(slug)
            del self._characters[slug]
            if self.data_dir is not None:
                path = self.data_dir / "characters" / f"{slug}.json"
                if path.exists():
                    path.unlink()

    # --- Scenarios -------------------------------------------------------------------

    def list_scenarios(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [json.loads(json.dumps(v)) for v in self._scenarios.values()]
        items.sort(key=lambda d: (-float(d.get("updated_at", 0.0)), str(d.get("id", ""))))
        return items

    def has_scenario(self, sid: str) -> bool:
        with self._lock:
            return sid in self._scenarios

    def get_scenario(self, sid: str) -> dict[str, Any]:
        validate_slug(sid, "scenario id")
        with self._lock:
            rec = self._scenarios.get(sid)
            if rec is None:
                raise KeyError(sid)
            return json.loads(json.dumps(rec))  # type: ignore[no-any-return]

    def save_scenario(
        self,
        payload: Mapping[str, Any],
        *,
        sid: str | None = None,
    ) -> dict[str, Any]:
        raw_spec = payload.get("spec")
        if isinstance(raw_spec, Mapping):
            spec = dict(raw_spec)
        else:
            # Accept direct Match Spec payload too.
            spec = {
                k: v
                for k, v in payload.items()
                if k not in ("v", "id", "notes", "updated_at", "format", "bundled_characters")
            }
        name = str(payload.get("name") or spec.get("name") or "").strip()
        with self._lock:
            if sid is not None:
                slug = validate_slug(sid, "scenario id")
            elif payload.get("id"):
                slug = validate_slug(str(payload["id"]), "scenario id")
            else:
                slug = self._unique_id_locked(name or "scenario", self._scenarios)
            if not name:
                name = slug.replace("_", " ").replace("-", " ").title()
            spec["name"] = name
            record: dict[str, Any] = {
                "v": 1,
                "id": slug,
                "name": name,
                "notes": str(payload.get("notes") or ""),
                "spec": json.loads(json.dumps(spec)),
                "updated_at": time.time(),
            }
            self._scenarios[slug] = record
            if self.data_dir is not None:
                _atomic_write_json(self.data_dir / "scenarios" / f"{slug}.json", record)
            return json.loads(json.dumps(record))  # type: ignore[no-any-return]

    def delete_scenario(self, sid: str) -> None:
        slug = validate_slug(sid, "scenario id")
        with self._lock:
            if slug not in self._scenarios:
                raise KeyError(slug)
            del self._scenarios[slug]
            if self.data_dir is not None:
                path = self.data_dir / "scenarios" / f"{slug}.json"
                if path.exists():
                    path.unlink()


# --- Export & Import Helpers ---------------------------------------------------------


def export_character_json(record: Mapping[str, Any]) -> dict[str, Any]:
    """Portable JSON export envelope for a custom character."""
    return {
        "format": CHARACTER_FORMAT,
        "id": record["id"],
        "name": record["name"],
        "notes": record.get("notes", ""),
        "ruleset": record.get("ruleset", BASELINE),
        "build": record["build"],
    }


def export_character_toml(record: Mapping[str, Any]) -> str:
    """Canonical `sim/` build TOML loadable by `Build.from_toml` / `load_build`."""
    build = build_from_sanitized(str(record.get("id") or "custom"), record["build"])
    header = f"# {record.get('name', build.name)} (exported from TTriangulaRPG Character Creator)\n"
    return header + build_to_toml(build)


def parse_imported_character(
    raw: Mapping[str, Any] | str,
    *,
    filename: str | None = None,
) -> dict[str, Any]:
    """Parse an uploaded/pasted JSON or TOML character into a normalized save payload."""
    data: Mapping[str, Any]
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise ConfigError("import text is empty")
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ConfigError(f"invalid JSON: {exc}") from exc
            if not isinstance(parsed, Mapping):
                raise ConfigError("character JSON must be an object")
            data = parsed
        else:
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError(f"invalid TOML: {exc}") from exc
    else:
        data = raw

    stem = Path(filename).stem if filename else ""
    if "build" in data and isinstance(data["build"], Mapping):
        build_raw = data["build"]
        name = str(data.get("name") or stem or data.get("id") or "Imported Character")
        notes = str(data.get("notes") or "")
        ruleset = str(data.get("ruleset") or BASELINE)
        hint_id = str(data.get("id") or "")
    else:
        # Plain Build TOML / JSON
        build_raw = {k: v for k, v in data.items() if k in ALLOWED_BUILD_KEYS}
        name = str(data.get("name") or stem or "Imported Character")
        notes = ""
        ruleset = BASELINE
        hint_id = slugify(stem) if stem else ""

    clean_build = sanitize_build_dict(build_raw, name=name)
    out: dict[str, Any] = {
        "name": name,
        "notes": notes,
        "ruleset": ruleset,
        "build": clean_build,
    }
    if hint_id and SLUG_RE.match(hint_id):
        out["id"] = hint_id
    return out


def export_scenario_json(
    record: Mapping[str, Any],
    library: CustomLibrary | None = None,
) -> dict[str, Any]:
    """Self-contained portable JSON export for a custom scenario, bundling any referenced
    `custom:<id>` characters so sharing a single file works on another computer."""
    spec = record["spec"]
    bundled: dict[str, dict[str, Any]] = {}
    if library is not None:
        for c in spec.get("combatants", []):
            bref = c.get("build")
            if isinstance(bref, str) and bref.startswith("custom:"):
                cid = bref.removeprefix("custom:")
                if cid not in bundled and library.has_character(cid):
                    bundled[cid] = export_character_json(library.get_character(cid))
    out: dict[str, Any] = {
        "format": SCENARIO_FORMAT,
        "id": record["id"],
        "name": record["name"],
        "notes": record.get("notes", ""),
        "spec": spec,
    }
    if bundled:
        out["bundled_characters"] = bundled
    return out


def export_scenario_zip(scenario: Scenario, custom_build_ids: set[str]) -> bytes:
    """Build an in-memory CLI-ready ZIP bundle (`scenario.toml` + `builds/<id>.toml`)
    that loads directly with `stamina_engine.experiments.scenario.load_scenario`."""
    rewritten_combatants = []
    written_builds: dict[str, Build] = {}
    for c in scenario.combatants:
        if c.build.name in custom_build_ids:
            rel = f"builds/{c.build.name}.toml"
            written_builds[rel] = c.build
            rewritten_combatants.append(replace(c, build=replace(c.build, name=rel)))
        else:
            rewritten_combatants.append(c)
    bundle_scenario = replace(scenario, combatants=tuple(rewritten_combatants))
    toml_text = scenario_to_toml(bundle_scenario)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("scenario.toml", toml_text)
        for rel_path, build in sorted(written_builds.items()):
            zf.writestr(rel_path, build_to_toml(build))
    return buf.getvalue()


def parse_imported_scenario(
    raw: Mapping[str, Any] | str,
    *,
    filename: str | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Parse an uploaded/pasted JSON or TOML scenario.

    Returns `(scenario_payload, bundled_characters_by_id)`.
    """
    data: Mapping[str, Any]
    is_toml = False
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise ConfigError("import text is empty")
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ConfigError(f"invalid JSON: {exc}") from exc
            if not isinstance(parsed, Mapping):
                raise ConfigError("scenario JSON must be an object")
            data = parsed
        else:
            is_toml = True
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError(f"invalid TOML: {exc}") from exc
    else:
        data = raw

    stem = Path(filename).stem if filename else ""
    bundled: dict[str, dict[str, Any]] = {}

    if is_toml or "scenario" in data and isinstance(data.get("scenario"), Mapping):
        # Convert `sim/` scenario TOML structure into Match Spec dict.
        sc_tbl = data.get("scenario", {})
        if not isinstance(sc_tbl, Mapping):
            raise ConfigError("TOML [scenario] must be a table")
        rs_raw = sc_tbl.get("ruleset", BASELINE)
        if isinstance(rs_raw, Mapping):
            # Prefer preset name if it matches a known preset; otherwise pass inline without file.
            ruleset: Any = rs_raw.get("name") or rs_raw.get("base") or BASELINE
        else:
            ruleset = str(rs_raw or BASELINE)
        has_map = bool(sc_tbl.get("map_text") or sc_tbl.get("map"))
        spec: dict[str, Any] = {
            "name": str(sc_tbl.get("name") or stem or "Imported Scenario"),
            "ruleset": ruleset,
            "round_cap": int(sc_tbl.get("round_cap", 30)),
            "seed": int(sc_tbl.get("seed", 1)),
            "arena": str(sc_tbl.get("arena", "map" if has_map else "all_adjacent")),
        }
        if sc_tbl.get("map_text"):
            spec["map_text"] = str(sc_tbl["map_text"])
            if sc_tbl.get("map_name"):
                spec["map_name"] = str(sc_tbl["map_name"])
        elif sc_tbl.get("map"):
            spec["map"] = str(sc_tbl["map"])
        if sc_tbl.get("equipment"):
            spec["equipment"] = str(sc_tbl["equipment"])
        if sc_tbl.get("legend"):
            spec["legend"] = dict(sc_tbl["legend"])

        raw_combs = data.get("combatant", [])
        if not isinstance(raw_combs, list) or not raw_combs:
            raise ConfigError("scenario TOML has no [[combatant]] entries")
        combatants: list[dict[str, Any]] = []
        for entry in raw_combs:
            if not isinstance(entry, Mapping):
                continue
            cnt = int(entry.get("count", 1))
            base_id = str(entry.get("id") or "unit")
            spawn = entry.get("spawn")
            for i in range(cnt):
                cid = base_id if cnt == 1 else f"{base_id}{i}"
                c_out: dict[str, Any] = {
                    "id": cid,
                    "team": str(entry.get("team") or cid),
                    "build": entry.get("build"),
                    "agent": entry.get("agent", {"kind": "tactical", "commit": "chipkill"}),
                }
                if entry.get("loadout"):
                    c_out["loadout"] = str(entry["loadout"])
                if isinstance(spawn, list) and cnt > 1 and i < len(spawn):
                    c_out["spawn"] = spawn[i]
                elif spawn is not None:
                    c_out["spawn"] = spawn
                combatants.append(c_out)
        spec["combatants"] = combatants
        if data.get("zone"):
            spec["zones"] = [dict(z) for z in data["zone"] if isinstance(z, Mapping)]
        if data.get("objective"):
            spec["objectives"] = [dict(o) for o in data["objective"] if isinstance(o, Mapping)]
        payload: dict[str, Any] = {
            "name": spec["name"],
            "notes": "",
            "spec": spec,
        }
        if stem and SLUG_RE.match(slugify(stem)):
            payload["id"] = slugify(stem)
        return payload, bundled

    # JSON export envelope or direct Match Spec JSON
    raw_bundled = data.get("bundled_characters")
    if isinstance(raw_bundled, Mapping):
        for bcid, bval in raw_bundled.items():
            if isinstance(bval, Mapping):
                parsed_c = parse_imported_character(bval, filename=str(bcid))
                if SLUG_RE.match(str(bcid)):
                    parsed_c["id"] = str(bcid)
                bundled[str(parsed_c.get("id") or slugify(str(bcid)))] = parsed_c

    if "spec" in data and isinstance(data["spec"], Mapping):
        spec_out = dict(data["spec"])
        name = str(data.get("name") or spec_out.get("name") or stem or "Imported Scenario")
        notes = str(data.get("notes") or "")
        hint_id = str(data.get("id") or "")
    else:
        spec_out = {
            k: v
            for k, v in data.items()
            if k not in ("v", "id", "notes", "updated_at", "format", "bundled_characters")
        }
        name = str(spec_out.get("name") or stem or "Imported Scenario")
        notes = ""
        hint_id = slugify(stem) if stem else ""

    spec_out["name"] = name
    out_sc: dict[str, Any] = {"name": name, "notes": notes, "spec": spec_out}
    if hint_id and SLUG_RE.match(hint_id):
        out_sc["id"] = hint_id
    return out_sc, bundled
