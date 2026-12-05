"""`sim/`-backed schema, validation, live sheet preview, and stateless cover overlay
endpoints for the Character Creator and Scenario Creator.

Zero combat or budget math is duplicated here: every rule, equipment stat, EP/AP budget,
prerequisite check, stat derivation, and cover calculation delegates directly to `sim/`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from stamina_engine.abilities.tree import (
    CORE_TREES,
    TREE_ABILITIES,
    tree_schema,
    validate_tree_abilities,
)
from stamina_engine.core.errors import BudgetError, ConfigError
from stamina_engine.core.mathx import tri
from stamina_engine.data import load_toml
from stamina_engine.grid.battlefield import Battlefield, Cell, library_maps, load_map, parse_map
from stamina_engine.grid.los import cover, terrain_cover
from stamina_engine.model.build import (
    Build,
    ability_cost,
    expertise_cost,
    validate,
)
from stamina_engine.model.derive import derive, equipment_for
from stamina_engine.model.equipment import ATTRIBUTES, EquipmentTable, load_table
from stamina_engine.rules.ruleset import BASELINE, PRESETS, RuleSet, preset

from web.server.catalog import (
    AI_PRESETS,
    _normalized_map_text,
    list_rulesets,
    scenario_from_match_spec,
)
from web.server.library import ALLOWED_BUILD_KEYS, CustomLibrary, sanitize_build_dict
from web.server.protocol import battlefield_wire, preview_combatant_card

CORE_DESCRIPTIONS: dict[str, dict[str, Any]] = {
    "fighter": {
        "name": "Fighter — Second Wind",
        "short": "Second Wind",
        "summary": (
            "Recover stamina outside your turn or at turn start "
            "(0 stamina, +1 escalation, skips next recovery)."
        ),
        "details": [
            "Use outside your turn (dash phase or before blocking), or at the start of your "
            "turn before you move or take any action.",
            "Costs 0 stamina (escalation and armor STR shortfall don't add to it), but counts "
            "as an action (+1 escalation until your next turn ends).",
            "Immediately recover stamina equal to your Recovery; skips your next end-of-turn "
            "recovery (cannot reuse until skipped).",
            "Unlocks the Fighter class tree (Tier 1 features + Tier 2/3 progression).",
        ],
    },
    "rogue": {
        "name": "Rogue — Opportunist",
        "short": "Opportunist",
        "summary": "Make a melee attack or shot during a dash phase (budget 1 + CUN, 1/round).",
        "details": [
            "Once per round during a dash phase, make a normal melee attack or ranged shot.",
            "Total stamina spent (attack + steps/aims) capped at 1 + Cunning.",
            "Resets at the start of your turn.",
            "Unlocks the Rogue class tree (Tier 1 features + Tier 2/3 progression).",
        ],
    },
    "barbarian": {
        "name": "Barbarian — Press the Wound",
        "short": "Press the Wound",
        "summary": "Pay 1–STR HP as extra attack steps (free of stamina, 1/turn).",
        "details": [
            "Once per turn when attacking with a melee weapon, pay up to STR HP (min 1 HP left).",
            "Each HP spent adds +1 step to the attack without paying stamina or escalating.",
            "Unlocks the Barbarian class tree (Tier 1 features + Tier 2/3 progression).",
        ],
    },
    "monk": {
        "name": "Monk — Poised Guard",
        "short": "Poised Guard",
        "summary": "Spend held stamina for non-escalating Perfect Blocks.",
        "details": [
            "When blocking an attack, spend held stamina on the attacker for free Perfect Blocks.",
            "Costs 1 + armor tier (0/1/2/3) + 2 if using a shield held stamina per Perfect Block.",
            "Does not add to Action Escalation.",
            "Unlocks the Monk class tree (Tier 1 features + Tier 2/3 progression).",
        ],
    },
}


def _resolve_rules(ruleset_name: str | None) -> RuleSet:
    name = ruleset_name or BASELINE
    if name not in PRESETS:
        raise ConfigError(f"unknown ruleset preset {name!r}")
    return preset(name)


def builder_schema(ruleset_name: str | None = None) -> dict[str, Any]:
    """Return the complete ruleset-derived schema powering Character & Scenario Creators."""
    rules = _resolve_rules(ruleset_name)
    eq_name = equipment_for(rules)
    table = load_table(eq_name)
    cores_toml = load_toml("cores.toml")["cores"]

    weapons: list[dict[str, Any]] = []
    for w in table.weapons:
        grips = {g: str(expr) for g, expr in w.grips}
        reaches = {g: w.reach_for(g) for g, _ in w.grips}
        weapons.append(
            {
                "name": w.name,
                "base": w.base,
                "reach": w.reach,
                "grip_reaches": reaches,
                "ranged": w.ranged,
                "band_width": w.band_width,
                "ranges": list(w.ranges),
                "strength": w.strength,
                "piercing": w.piercing,
                "properties": sorted(w.properties),
                "grips": grips,
                "one_hand_ok": "one" in grips,
                "two_hand_ok": "two" in grips,
                "thrown": (
                    {
                        "base": w.thrown.base,
                        "damage": str(w.thrown.damage),
                        "band_width": w.thrown.band_width,
                        "properties": sorted(w.thrown.properties),
                        "strength": w.thrown.strength,
                        "piercing": w.thrown.piercing,
                    }
                    if w.thrown is not None and rules.ranged.allows_thrown()
                    else None
                ),
            }
        )

    armors: list[dict[str, Any]] = []
    for a in table.armor:
        dash_cost = rules.movement.extra_movement_cost() + rules.defenses.dash_cost_extra(a.name)
        armors.append(
            {
                "name": a.name,
                "value": a.value,
                "agility_step": a.agility_step,
                "strength_requirement": a.strength_requirement,
                "dash_cost": dash_cost,
            }
        )

    shields: list[dict[str, Any]] = []
    for s in table.shields:
        shields.append(
            {
                "name": s.name,
                "melee": s.melee,
                "ranged": s.ranged,
                "strength_requirement": s.strength_requirement,
                "melee_strength": s.melee_strength,
                "ranged_strength": s.ranged_strength,
            }
        )

    cores: list[dict[str, Any]] = []
    for cid in CORE_TREES:
        meta = CORE_DESCRIPTIONS[cid]
        summary = meta["summary"]
        details = list(meta["details"])
        if cid == "fighter" and not rules.resources.second_wind_at_turn_start():
            summary = (
                "Off-turn / reaction stamina recovery "
                "(0 stamina, +1 escalation, skips next recovery)."
            )
            details[0] = (
                "Trigger outside your turn (in a dash phase or after an attack roll against "
                "you, before blocking)."
            )
        profs = list(cores_toml.get(cid, {}).get("proficiencies", []))
        cores.append(
            {
                "id": cid,
                "name": meta["name"],
                "short": meta["short"],
                "summary": summary,
                "details": details,
                "proficiencies": profs,
            }
        )

    maps_out: list[dict[str, Any]] = []
    for mid in library_maps():
        try:
            field = load_map(mid)
            maps_out.append(
                {
                    "id": mid,
                    "width": field.width,
                    "height": field.height,
                    "map_text": _normalized_map_text(field),
                    "spawns": {
                        k: [[x, y] for x, y in cells] for k, cells in field.spawn_list
                    },
                }
            )
        except ConfigError:
            continue

    res = rules.resources
    return {
        "ruleset": rules.name,
        "ruleset_digest": rules.short_digest(),
        "equipment_table": eq_name,
        "rulesets": list_rulesets(),
        "ai_presets": AI_PRESETS,
        "attributes": list(ATTRIBUTES),
        "attr_min": 0,
        "attr_max": 6,
        "tri_costs": [tri(v) for v in range(7)],
        "resources": {
            "cores_mode": res.core_abilities_mode(),
            "base_ep_l0": res.expertise_budget(0),
            "base_ep_l1": res.expertise_budget(1),
            "ep_per_level": res.expertise_budget(2) - res.expertise_budget(1),
            "base_ap_l0": res.ability_budget(0, 0),
            "base_ap_l1": res.ability_budget(1, 0),
            "ap_per_level": res.ability_budget(2, 0) - res.ability_budget(1, 0),
            "int_bonus_ap": res.ability_budget(1, 2) - res.ability_budget(1, 0),
            "int_core_discount": res.core_cost(1, 1) < res.core_cost(1, 0),
        },
        "weapons": weapons,
        "armors": armors,
        "shields": shields,
        "cores": cores,
        "class_trees": tree_schema(),
        "maps": maps_out,
    }


def _attr_hints(build: Build, rules: RuleSet, table: EquipmentTable) -> dict[str, dict[str, Any]]:
    """Per-attribute next-point EP cost and concise rule breakpoint hint."""
    attrs = build.attributes.as_dict()
    hints: dict[str, dict[str, Any]] = {}
    for attr in ATTRIBUTES:
        cur = attrs[attr]
        next_cost = cur + 1 if cur < 6 else None
        note = ""
        nxt = cur + 1
        if cur >= 6:
            note = "Max (6)"
        elif attr == "STR":
            parts: list[str] = []
            if nxt % 2 == 0:
                parts.append("+2 Base HP")
            if nxt == 1:
                parts.append("Shield +1 RD")
            elif nxt == 2:
                parts.append("Shield +1 MD")
            # Check armor STR req on loadouts
            for _, lo in build.loadouts:
                try:
                    req = table.armor_named(lo.armor).strength_requirement
                    if req == nxt:
                        parts.append(f"meets {lo.armor} armor req")
                        break
                except ConfigError:
                    pass
            note = ", ".join(parts) if parts else "+1 melee dmg / STR rolls"
        elif attr == "AGI":
            note = "+1 MD & +1 RD (even AGI)" if nxt % 2 == 0 else "+1 Initiative & agility dmg"
        elif attr == "FIN":
            note = (
                "+1 Melee Defense (even FIN)"
                if nxt % 2 == 0
                else "+1 ranged/finesse dmg & aim"
            )
        elif attr == "INT":
            note = "+1 AP (even INT)" if nxt % 2 == 0 else "+1 Help Dying rolls"
        elif attr == "WIL":
            note = "+1 Recovery & mental resilience"
        elif attr == "CUN":
            note = "+1 Initiative & Opportunist budget"
        hints[attr] = {
            "value": cur,
            "ep_spent": tri(cur),
            "next_ep": next_cost,
            "next_note": note,
        }
    return hints


def _tactical_warnings(
    build: Build,
    rules: RuleSet,
    table: EquipmentTable,
) -> list[str]:
    """Non-blocking tactical callouts derived strictly from `sim/` rules."""
    warnings: list[str] = []
    attrs = build.attributes
    seen_armors: set[str] = set()
    for lo_name, lo in build.loadouts:
        try:
            armor = table.armor_named(lo.armor)
        except ConfigError:
            continue
        shortfall = max(0, armor.strength_requirement - attrs.STR)
        if shortfall > 0 and lo.armor not in seen_armors:
            seen_armors.add(lo.armor)
            warnings.append(
                f"{lo.armor.title()} armor requires STR {armor.strength_requirement} "
                f"(you have STR {attrs.STR}): +{shortfall} stamina per action."
            )
        if lo.off_hand and table.is_shield(lo.off_hand):
            sh = table.shield(lo.off_hand)
            if sh.melee_strength > attrs.STR and sh.ranged_strength > attrs.STR:
                warnings.append(
                    f"Loadout '{lo_name}': {sh.name} gives +0 MD/+0 RD at STR {attrs.STR} "
                    f"(needs STR {sh.ranged_strength} for RD, STR {sh.melee_strength} for MD)."
                )
            elif sh.melee_strength > attrs.STR:
                warnings.append(
                    f"Loadout '{lo_name}': {sh.name} gives +0 Melee Defense at STR {attrs.STR} "
                    f"(needs STR {sh.melee_strength}; still gives +{sh.ranged} RD)."
                )
        if lo.weapon:
            try:
                w = table.weapon(lo.weapon)
            except ConfigError:
                continue
            if w.ranged and w.strength > attrs.STR and rules.ranged.uses_band_width():
                eff_bw = w.band_width - max(0, w.strength - attrs.STR)
                if eff_bw <= 0:
                    warnings.append(
                        f"Loadout '{lo_name}': {w.name} requires STR {w.strength}; at STR "
                        f"{attrs.STR} range band width drops to {eff_bw} (unusable at range)."
                    )
                else:
                    warnings.append(
                        f"Loadout '{lo_name}': {w.name} prefers STR {w.strength} "
                        f"(effective band width {eff_bw} sq instead of {w.band_width} sq)."
                    )
    return warnings


def preview_character(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and derive live Character Sheet preview + ability tree states from `sim/`."""
    rules = _resolve_rules(str(payload.get("ruleset") or BASELINE))
    eq_name = equipment_for(rules)
    table = load_table(eq_name)

    name = str(payload.get("name") or payload.get("id") or "preview")
    raw_build = payload.get("build")
    if not isinstance(raw_build, Mapping):
        raw_build = {k: v for k, v in payload.items() if k in ALLOWED_BUILD_KEYS}

    errors: list[str] = []
    try:
        clean = sanitize_build_dict(raw_build, name=name)
        build = Build.from_dict(name, clean)
    except ConfigError as exc:
        return {
            "valid": False,
            "ruleset": rules.name,
            "equipment_table": eq_name,
            "errors": [str(exc)],
            "warnings": [],
            "budget": None,
            "ability_states": {},
            "attr_hints": {},
            "loadouts": {},
            "default_loadout": None,
        }

    res = rules.resources
    in_fight = res.core_abilities_mode() == "in_fight"
    ep_spent = expertise_cost(build.attributes)
    ep_budget = res.expertise_budget(build.level)
    ap_spent = ability_cost(build.cores, rules, build.attributes.INT, build.abilities)
    ap_budget = res.ability_budget(build.level, build.attributes.INT)
    ignore_budget = build.budget == "ignore"

    # Attribute bounds
    attrs_ok = True
    for attr, val in build.attributes.as_dict().items():
        if not 0 <= val <= 6:
            attrs_ok = False
            errors.append(f"{attr} {val} is outside allowed range 0–6.")

    # Budget checks (unless Sandbox / ignore_budget)
    if not ignore_budget:
        if ep_spent > ep_budget:
            errors.append(f"Over Expertise budget: {ep_spent} spent, {ep_budget} available.")
        if ap_spent > ap_budget:
            errors.append(f"Over Ability Points budget: {ap_spent} spent, {ap_budget} available.")

    # Tree & prereq checks
    tree_errs = validate_tree_abilities(
        build.cores,
        build.abilities,
        check_prereqs=not ignore_budget,
        in_fight_cores=in_fight,
    )
    errors.extend(tree_errs)

    # Full `sim` validate() catches gear/loadout/grip/off-hand rules too.
    loadouts_ok = True
    try:
        validate(replace(build, budget="ignore"), rules, table)
    except (ConfigError, BudgetError) as exc:
        loadouts_ok = False
        msg = str(exc)
        if msg not in errors:
            errors.append(msg)

    # Per-ability live unlock/lock state for the 4 class trees.
    selected_set = set(build.abilities)
    ability_states: dict[str, dict[str, Any]] = {}
    for ab_id in TREE_ABILITIES:
        if ab_id in selected_set:
            ability_states[ab_id] = {"status": "selected", "reason": None}
        elif ignore_budget:
            ability_states[ab_id] = {"status": "available", "reason": None}
        else:
            cand_errs = validate_tree_abilities(
                build.cores,
                (*build.abilities, ab_id),
                check_prereqs=True,
                in_fight_cores=in_fight,
            )
            # Filter to errors that aren't already caused by existing selections
            new_errs = [e for e in cand_errs if e not in tree_errs]
            if new_errs:
                ability_states[ab_id] = {"status": "locked", "reason": new_errs[0]}
            else:
                ability_states[ab_id] = {"status": "available", "reason": None}

    # Live derived sheet per loadout — still computed even when temporarily over EP/AP budget!
    loadout_cards: dict[str, dict[str, Any]] = {}
    default_lo: str | None = build.loadouts[0][0] if build.loadouts else None
    if attrs_ok and loadouts_ok:
        try:
            profile = derive(replace(build, budget="ignore"), rules, table)
            for idx, lo_prof in enumerate(profile.loadouts):
                # Re-order profile.loadouts so `lo_prof` is active for `preview_combatant_card`.
                ordered = (lo_prof, *(x for i, x in enumerate(profile.loadouts) if i != idx))
                sub_profile = replace(profile, loadouts=ordered)
                loadout_cards[lo_prof.name] = preview_combatant_card(
                    sub_profile, rules, table, cid=name
                )
        except (ConfigError, BudgetError) as exc:
            errors.append(str(exc))

    # Core costs breakdown (for UI display of next core AP cost)
    next_core_cost = res.core_cost(len(build.cores), build.attributes.INT)

    return {
        "valid": len(errors) == 0,
        "ruleset": rules.name,
        "equipment_table": eq_name,
        "errors": errors,
        "warnings": _tactical_warnings(build, rules, table) if attrs_ok else [],
        "budget": {
            "mode": build.budget,
            "ep_spent": ep_spent,
            "ep_budget": ep_budget,
            "ep_remaining": ep_budget - ep_spent,
            "ap_spent": ap_spent,
            "ap_budget": ap_budget,
            "ap_remaining": ap_budget - ap_spent,
            "next_core_cost": next_core_cost,
        },
        "ability_states": ability_states,
        "attr_hints": _attr_hints(build, rules, table),
        "loadouts": loadout_cards,
        "default_loadout": default_lo,
    }


def preview_scenario(
    payload: Mapping[str, Any],
    library: CustomLibrary | None = None,
) -> dict[str, Any]:
    """Validate a Scenario Creator draft via `sim/` and return derived combatant cards."""
    raw_spec_obj = payload.get("spec")
    spec: dict[str, Any] = (
        dict(raw_spec_obj) if isinstance(raw_spec_obj, Mapping) else dict(payload)
    )
    errors: list[str] = []
    warnings: list[str] = []
    parsed_map: dict[str, Any] | None = None

    # Best-effort map parse so canvas stays synced even if combatants/objectives have errors.
    if spec.get("arena") != "all_adjacent":
        try:
            legend = {str(k): str(v) for k, v in dict(spec.get("legend", {})).items()}
            if spec.get("map_text"):
                f = parse_map(
                    str(spec["map_text"]), str(spec.get("map_name") or "inline"), legend
                )
                parsed_map = battlefield_wire(f)
            elif spec.get("map") and str(spec["map"]) in set(library_maps()):
                f = load_map(str(spec["map"]), None, legend)
                parsed_map = battlefield_wire(f)
        except ConfigError as exc:
            errors.append(str(exc))

    try:
        scenario, seed = scenario_from_match_spec(spec, library=library)
    except (ConfigError, BudgetError) as exc:
        if str(exc) not in errors:
            errors.append(str(exc))
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "map": parsed_map,
            "combatants": [],
            "objectives": [],
            "seed": int(spec.get("seed", 1)),
        }

    table = load_table(scenario.table_name)
    comb_cards: list[dict[str, Any]] = []
    for c in scenario.combatants:
        try:
            profile = derive(c.build, scenario.rules, table)
            # Pick requested starting loadout if specified
            if c.loadout:
                lo_match = [lo for lo in profile.loadouts if lo.name == c.loadout]
                if not lo_match:
                    errors.append(
                        f"{c.id}: build '{c.build.name}' has no loadout named '{c.loadout}'"
                    )
                else:
                    ordered = (
                        lo_match[0],
                        *(lo for lo in profile.loadouts if lo.name != c.loadout),
                    )
                    profile = replace(profile, loadouts=ordered)
            card = preview_combatant_card(
                profile, scenario.rules, table, cid=c.id, team=c.team
            )
            card["pos"] = list(c.pos) if c.pos is not None else None
            card["loadouts"] = [lo.name for lo in profile.loadouts]
            comb_cards.append(card)
        except (ConfigError, BudgetError) as exc:
            errors.append(f"{c.id}: {exc}")

    # Helpful non-blocking scenario warnings
    if scenario.battlefield is not None:
        for obj in scenario.objectives:
            if obj.kind == "escape" and not scenario.battlefield.exits():
                warnings.append(
                    "Escape objective has no Exit ('>') squares painted on the map."
                )

    return {
        "valid": len(errors) == 0,
        "ruleset": scenario.rules.name,
        "ruleset_digest": scenario.rules.short_digest(),
        "seed": seed,
        "errors": errors,
        "warnings": warnings,
        "map": battlefield_wire(scenario.battlefield),
        "combatants": comb_cards,
        "objectives": [
            {
                "id": o.id,
                "kind": o.kind,
                "team": o.team,
                "zone": o.zone.id if o.zone else None,
                "deadline": o.deadline,
                "count": o.count,
                "control": o.control,
                "score": o.score,
                "rounds": o.rounds,
            }
            for o in scenario.objectives
        ],
    }


def preview_cover(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Stateless canonical `sim/` cover overlay from `(x, y)` on a draft map."""
    rules = _resolve_rules(str(payload.get("ruleset") or BASELINE))
    field: Battlefield
    if payload.get("map_text"):
        legend = {str(k): str(v) for k, v in dict(payload.get("legend", {})).items()}
        field = parse_map(str(payload["map_text"]), "preview", legend)
    elif payload.get("map"):
        mname = str(payload["map"])
        if mname not in set(library_maps()):
            raise ConfigError(f"unknown library map {mname!r}")
        field = load_map(mname)
    else:
        raise ConfigError("preview_cover requires 'map_text' or 'map'")

    raw_x, raw_y = payload.get("x"), payload.get("y")
    if (
        isinstance(raw_x, bool)
        or isinstance(raw_y, bool)
        or not isinstance(raw_x, int)
        or not isinstance(raw_y, int)
    ):
        raise ConfigError("x and y must be integers")
    origin: Cell = (raw_x, raw_y)
    if not field.in_bounds(origin) or not field.walkable(origin):
        raise ConfigError(f"cell {origin} is not walkable")

    creatures: list[Cell] = []
    for raw_c in payload.get("combatants", []):
        if (
            isinstance(raw_c, list | tuple)
            and len(raw_c) == 2
            and isinstance(raw_c[0], int)
            and isinstance(raw_c[1], int)
        ):
            creatures.append((int(raw_c[0]), int(raw_c[1])))

    cells: dict[str, dict[str, int]] = {}
    for ty in range(field.height):
        for tx in range(field.width):
            target = (tx, ty)
            if target == origin or not field.walkable(target):
                continue
            lvl = int(cover(field, rules.grid, origin, target, creatures))
            if lvl > 0:
                terr = int(min(terrain_cover(field, origin, target)))
                cells[f"{tx},{ty}"] = {"cover": lvl, "terrain": terr}

    return {
        "origin": [raw_x, raw_y],
        "creature_cover_mode": rules.grid.creature_cover_mode(),
        "cells": cells,
    }
