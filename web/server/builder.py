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
    CASTER_TREES,
    TREE_ABILITIES,
    core_ability_spec,
    core_trees_for,
    free_spell_category_credit,
    is_ability_in_version,
    max_tier_for,
    non_core_keystone_count,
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
    extra_spell_sp_cost,
    skill_point_cost,
    validate,
)
from stamina_engine.model.derive import CombatProfile, derive, equipment_for
from stamina_engine.model.equipment import ATTRIBUTES, EquipmentTable, load_table
from stamina_engine.rules.ruleset import BASELINE, PRESETS, RuleSet, preset
from stamina_engine.spells.catalog import (
    COMBAT_SPELLS,
    SHELVED_CATEGORIES_V0_14_0,
    SPELL_CATEGORIES,
    UTILITY_SPELLS,
    active_combat_spells,
    category_spells,
    is_active_combat_spell,
    is_known_combat_spell,
    is_known_utility_spell,
    precast_mode_for,
)

from web.server.catalog import (
    AI_PRESETS,
    _normalized_map_text,
    list_rulesets,
    scenario_from_match_spec,
)
from web.server.library import ALLOWED_BUILD_KEYS, CustomLibrary, sanitize_build_dict
from web.server.protocol import battlefield_wire, preview_combatant_card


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
                "spell_tax": rules.defenses.armor_spell_tax_amount(a.name),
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

    res = rules.resources
    ab_ver = res.ability_catalog_version()
    spell_cat = res.spell_catalog_version()
    max_t = max_tier_for(ab_ver)
    cores: list[dict[str, Any]] = []
    for cid in core_trees_for(ab_ver, spell_catalog=spell_cat):
        spec = core_ability_spec(cid, rules)
        tier_desc = (
            "Tier 1 features + Tier 2/3 progression"
            if max_t <= 3
            else f"Tiers 1–{max_t} progression"
        )
        details = [
            *spec.details,
            f"Unlocks the {cid.capitalize()} class tree ({tier_desc}).",
        ]
        profs = list(cores_toml.get(cid, {}).get("proficiencies", []))
        cores.append(
            {
                "id": cid,
                "name": spec.name,
                "short": spec.short,
                "summary": spec.summary,
                "details": details,
                "proficiencies": profs,
                "caster": cid in CASTER_TREES,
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

    combat_spells_out: list[dict[str, Any]] = []
    utility_spells_out: list[dict[str, Any]] = []
    spell_cats_out: dict[str, list[str]] = {}
    if res.allows_spells():
        for sp in active_combat_spells(spell_cat).values():
            combat_spells_out.append(
                {
                    "id": sp.id,
                    "name": sp.name,
                    "school": sp.school,
                    "trees": list(sp.trees),
                    "categories": [
                        {"tree": t, "category": c, "tier": r} for t, c, r in sp.categories
                    ],
                    "hands": sp.hands,
                    "actions": sp.actions,
                    "base_per_action": sp.base_per_action,
                    "sustain": sp.sustain,
                    "sustain_extra_per_target": sp.sustain_extra_per_target,
                    "timing": sp.timing,
                    "range_kind": sp.range_kind,
                    "range_value": sp.range_value,
                    "aoe_kind": sp.aoe_kind,
                    "defense": sp.defense,
                    "piercing": sp.piercing,
                    "variable_steps": sp.variable_steps,
                    "uses_aim": sp.uses_aim,
                    "precast_mode": precast_mode_for(sp.id, spell_cat),
                    "split_rays": sp.split_rays,
                    "provokes_oa": sp.provokes_oa,
                    "teleport_range": sp.teleport_range,
                    "free_escalation_once_turn": sp.free_escalation_once_turn,
                    "range_wil_rider": sp.range_wil_rider,
                    "range_wil_full": sp.range_wil_full,
                    "barrier_hp": sp.barrier_hp,
                    "barrier_armor": sp.barrier_armor,
                    "summary": sp.summary,
                }
            )
        for usp in UTILITY_SPELLS.values():
            if spell_cat == "v0_14_0" and usp.tree != "wizard":
                continue
            utility_spells_out.append(
                {
                    "id": usp.id,
                    "name": usp.name,
                    "school": usp.school,
                    "schools": list(usp.schools),
                    "tree": usp.tree,
                    "hands": usp.hands,
                    "sustain": usp.sustain,
                    "summary": usp.summary,
                }
            )
        for cat_id in SPELL_CATEGORIES:
            sids = category_spells(cat_id, spell_cat)
            if sids:
                spell_cats_out[cat_id] = list(sids)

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
            "expertise_digits": res.expertise_digits_spec(),
            "base_ap_l0": res.ability_budget(0, 0),
            "base_ap_l1": res.ability_budget(1, 0),
            "ap_per_level": res.ability_budget(2, 0) - res.ability_budget(1, 0),
            "ability_digits": res.ability_digits_spec(),
            "int_bonus_ap": res.ability_budget(1, 2) - res.ability_budget(1, 0),
            "int_core_discount": res.core_cost(1, 1) < res.core_cost(1, 0),
            "allows_spells": res.allows_spells(),
            "spell_catalog": spell_cat,
            "sp_attr_curve": res.skill_point_attr_curve(),
            "sp_attr_costs": [res.sp_attribute_cost(r) for r in range(5)],
            "sp_attr_max": 4,
            "mental_base": rules.defenses.mental_defense_base(),
            "armor_spell_tax": rules.defenses.has_armor_spell_tax(),
        },
        "weapons": weapons,
        "armors": armors,
        "shields": shields,
        "cores": cores,
        "class_trees": tree_schema(version=ab_ver, spell_catalog=spell_cat),
        "spells": {
            "enabled": res.allows_spells(),
            "catalog": spell_cat,
            "combat": combat_spells_out,
            "utility": utility_spells_out,
            "categories": spell_cats_out,
        },
        "maps": maps_out,
    }


def _attr_hints(build: Build, rules: RuleSet, table: EquipmentTable) -> dict[str, dict[str, Any]]:
    """Per-attribute next-point EP cost and concise rule breakpoint hint."""
    attrs = build.attributes.as_dict()
    cat_ver = rules.resources.ability_catalog_version()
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
            if cat_ver in ("v0_13_5", "v0_14_0"):
                if nxt == 3:
                    parts.append("Heavy Impact 2-step & unlocks Shield Wall (Fighter T3)")
                elif nxt == 5:
                    parts.append("Heavy Impact 1-step & OAs")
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
            note = (
                "+1 MD & +1 RD (even AGI)"
                if nxt % 2 == 0
                else "+1 Free Movement & +1 Dash sq (odd AGI)"
            )
        elif attr == "FIN":
            crit_lbl = (
                "+1 physical/damage crit range"
                if rules.crit.allows_mental_crits()
                else "+1 crit range"
            )
            note = (
                "+1 Melee Defense (even FIN)"
                if nxt % 2 == 0
                else f"{crit_lbl}, +1 band width, +1 OA cap (odd FIN)"
            )
            if cat_ver in ("v0_13_5", "v0_14_0"):
                if nxt == 2:
                    note += ", unlocks Bind the Blade (Fighter T3)"
                    if cat_ver == "v0_14_0":
                        note += " & War Caster (T2)"
                elif nxt == 3:
                    note += ", unlocks Measured Tempo (Fighter T3)"
                    if cat_ver == "v0_14_0":
                        note += " & War Caster 2H casting"
        elif attr == "INT":
            if cat_ver == "v0_14_0":
                if nxt % 2 == 0:
                    sched = {2: "L0/30/60/90", 4: "L10/40/70", 6: "L20/50/80"}.get(nxt, "")
                    note = f"+1 AP ({sched}), +1 Wizard STAT & Help Dying"
                else:
                    note = "+1 non-core Keystone exemption, +1 Wizard STAT & Help Dying"
                if nxt == 3:
                    note += ", unlocks Clear Mind (+1 Mental Armor) & Trained Guard"
            else:
                note = (
                    "+1 AP on L10/40/70 schedule (even INT), +1 Help Dying"
                    if nxt % 2 == 0
                    else "+1 Help Dying rolls"
                )
                if nxt == 3 and cat_ver in ("v0_13_4", "v0_13_5"):
                    note += ", unlocks Trained Guard (Monk T3)"
        elif attr == "WIL":
            if cat_ver == "v0_14_0":
                note = (
                    "+1 Mental Defense, +1 Cleric STAT & Unshaken keep"
                    if nxt % 2 == 0
                    else "+1 Hold Resilience (HP before holds break), +1 Cleric STAT"
                )
                ls_cnt = sum(
                    1 for a in ("last_stand", "unbroken") if a in build.abilities
                )
                if ls_cnt > 0:
                    note += f", −{ls_cnt} incap HP"
                if nxt == 3:
                    note += ", unlocks Iron Mind (+1 Mental Armor) & Trained Guard"
            else:
                note = "+1 Ready Poise hold & Unshaken HP threshold"
                if nxt == 3 and cat_ver in ("v0_13_4", "v0_13_5"):
                    note += ", unlocks Trained Guard (Monk T3)"
        elif attr == "CUN":
            if rules.crit.allows_mental_crits() and nxt % 2 == 1:
                note = "+1 mental crit range (odd CUN), +1 Initiative & Opportunist budget"
            else:
                note = "+1 Initiative & Opportunist budget"
            if cat_ver in ("v0_13_4", "v0_13_5", "v0_14_0"):
                if nxt == 1 and cat_ver in ("v0_13_5", "v0_14_0"):
                    note += ", unlocks Sand in the Eyes (Rogue T1)"
                elif nxt == 2:
                    note += ", unlocks Slip Away (Rogue T2)"
                elif nxt == 3 and cat_ver in ("v0_13_5", "v0_14_0"):
                    if cat_ver == "v0_14_0":
                        note += ", unlocks Guarded Mind (+1 Mental Armor) & Circle the Guard (T4)"
                    else:
                        note += ", unlocks Circle the Guard (Rogue T3)"
                elif nxt == 4:
                    note += ", unlocks Clean Escape (Rogue T3)"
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
    profile: CombatProfile | None = None,
) -> list[str]:
    """Non-blocking tactical callouts derived strictly from `sim/` rules."""
    warnings: list[str] = []
    attrs = build.attributes
    seen_armors: set[str] = set()
    lo_profs = {lp.name: lp for lp in profile.loadouts} if profile is not None else {}
    known_spells = [COMBAT_SPELLS[s] for s in build.spells if s in COMBAT_SPELLS]
    has_caster = bool(known_spells) or any(c in CASTER_TREES for c in build.cores)
    two_h_spells = [sp.name for sp in known_spells if sp.hands >= 2]
    one_h_spells = [sp.name for sp in known_spells if sp.hands == 1]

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
        lp = lo_profs.get(lo_name)
        if rules.resources.allows_spells() and has_caster and lp is not None:
            if lp.spell_armor_tax > 0:
                warnings.append(
                    f"Loadout '{lo_name}': {lo.armor} armor adds +{lp.spell_armor_tax} stamina "
                    "per spell action."
                )
            if one_h_spells and lp.casting_free_hands < 1:
                warnings.append(
                    f"Loadout '{lo_name}': 0 free casting hands — cannot cast spells without "
                    "freeing a hand or taking War Caster."
                )
            elif two_h_spells and lp.casting_free_hands < 2:
                names = ", ".join(two_h_spells[:3])
                more = f" +{len(two_h_spells) - 3}" if len(two_h_spells) > 3 else ""
                warnings.append(
                    f"Loadout '{lo_name}': only {lp.casting_free_hands} casting hand free — "
                    f"cannot cast 2H spells ({names}{more}) without freeing hands or War Caster "
                    "(FIN 3)."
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
            "spell_states": {},
            "utility_spell_states": {},
            "attr_hints": {},
            "loadouts": {},
            "default_loadout": None,
        }

    res = rules.resources
    in_fight = res.core_abilities_mode() == "in_fight"
    ab_version = res.ability_catalog_version()
    spell_cat = res.spell_catalog_version()
    sp_enabled = res.skill_point_attr_curve() != "none"
    ep_spent = expertise_cost(build.attributes)
    ep_budget = res.expertise_budget(build.level)
    ap_spent = ability_cost(build.cores, rules, build.attributes.INT, build.abilities)
    ap_budget = res.ability_budget(build.level, build.attributes.INT)
    sp_attr_cost = sum(res.sp_attribute_cost(v) for v in build.sp_attributes.as_dict().values())
    sp_extra_spell = extra_spell_sp_cost(build.abilities, build.spells, spell_catalog=spell_cat)
    sp_utility_cost = len(build.utility_spells)
    sp_spent = skill_point_cost(build, rules) if sp_enabled else 0
    sp_budget = res.skill_point_budget(build.level) if sp_enabled else 0
    ignore_budget = build.budget == "ignore"

    # Attribute bounds
    attrs_ok = True
    for attr, val in build.attributes.as_dict().items():
        if not 0 <= val <= 6:
            attrs_ok = False
            errors.append(f"{attr} {val} is outside allowed range 0–6.")
    for attr, sp_val in build.sp_attributes.as_dict().items():
        if not 0 <= sp_val <= 4:
            attrs_ok = False
            errors.append(f"SP {attr} {sp_val} is outside allowed range 0–4.")
        elif sp_val > 0 and not sp_enabled:
            errors.append("SP attribute bonuses require v0.14.0+.")

    # Caster core check on pre-0.14 rulesets & Cleric shelved in v0.14.0
    if not ignore_budget:
        if not res.allows_spells():
            for core in build.cores:
                if core in CASTER_TREES:
                    errors.append(f"{core.capitalize()} core requires v0.14.0+.")
        elif spell_cat == "v0_14_0" and "cleric" in build.cores:
            errors.append("Cleric core is shelved in v0.14.0.")

    # Budget checks (unless Sandbox / ignore_budget)
    if not ignore_budget:
        if ep_spent > ep_budget:
            errors.append(f"Over Expertise budget: {ep_spent} spent, {ep_budget} available.")
        if ap_spent > ap_budget:
            errors.append(f"Over Ability Points budget: {ap_spent} spent, {ap_budget} available.")
        if sp_enabled and sp_spent > sp_budget:
            errors.append(f"Over Skill Points budget: {sp_spent} spent, {sp_budget} available.")

    # Tree & prereq checks
    attrs_dict = build.attributes.as_dict()
    tree_errs = validate_tree_abilities(
        build.cores,
        build.abilities,
        check_prereqs=not ignore_budget,
        in_fight_cores=in_fight,
        attributes=attrs_dict,
        version=ab_version,
        spell_catalog=spell_cat,
    )
    errors.extend(tree_errs)

    # Spell checks (active catalog, category & school prereqs)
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
    if build.spells or build.utility_spells:
        if not res.allows_spells():
            errors.append("Spells require v0.14.0+.")
        else:
            for sid in build.spells:
                if not is_known_combat_spell(sid):
                    errors.append(f"Unknown combat spell {sid!r}.")
                elif not is_active_combat_spell(sid, spell_cat):
                    errors.append(f"{COMBAT_SPELLS[sid].name} is shelved in {spell_cat}.")
                elif not ignore_budget and not any(
                    cid in owned_cats for cid in COMBAT_SPELLS[sid].category_ids
                ):
                    opts = " or ".join(
                        TREE_ABILITIES[c].name for c in COMBAT_SPELLS[sid].category_ids
                    )
                    errors.append(f"{COMBAT_SPELLS[sid].name} requires {opts}.")
            for uid in build.utility_spells:
                if not is_known_utility_spell(uid):
                    errors.append(f"Unknown utility spell {uid!r}.")
                else:
                    usp = UTILITY_SPELLS[uid]
                    if spell_cat == "v0_14_0" and usp.tree != "wizard":
                        errors.append(f"{usp.name} is shelved in v0.14.0.")
                    elif not ignore_budget:
                        if not usp.schools:
                            if usp.tree not in build.cores:
                                errors.append(
                                    f"{usp.name} requires {usp.tree.capitalize()} Core."
                                )
                        elif not any(sch in owned_schools for sch in usp.schools):
                            opts = " or ".join(sch.capitalize() for sch in usp.schools)
                            errors.append(
                                f"{usp.name} requires any Tier 1 {opts} category."
                            )

    # Full `sim` validate() catches gear/loadout/grip/off-hand rules too.
    loadouts_ok = True
    try:
        validate(replace(build, budget="ignore"), rules, table)
    except (ConfigError, BudgetError) as exc:
        loadouts_ok = False
        msg = str(exc)
        if msg not in errors:
            errors.append(msg)

    # Per-ability live unlock/lock state for all active class trees & classless abilities.
    selected_set = set(build.abilities)
    ability_states: dict[str, dict[str, Any]] = {}
    for ab_id, ab_spec in TREE_ABILITIES.items():
        if not is_ability_in_version(ab_spec, ab_version) and ab_id not in selected_set:
            continue
        if (
            spell_cat == "v0_14_0"
            and ab_id in SHELVED_CATEGORIES_V0_14_0
            and ab_id not in selected_set
        ):
            continue
        if ab_id in selected_set:
            rem_ap = ap_spent - ability_cost(
                build.cores,
                rules,
                build.attributes.INT,
                tuple(a for a in build.abilities if a != ab_id),
            )
            ability_states[ab_id] = {
                "status": "selected",
                "reason": None,
                "ap_cost": max(0, rem_ap),
            }
        else:
            marg_ap = max(
                0,
                ability_cost(build.cores, rules, build.attributes.INT, (*build.abilities, ab_id))
                - ap_spent,
            )
            if ignore_budget:
                ability_states[ab_id] = {
                    "status": "available",
                    "reason": None,
                    "ap_cost": marg_ap,
                }
            else:
                cand_errs = validate_tree_abilities(
                    build.cores,
                    (*build.abilities, ab_id),
                    check_prereqs=True,
                    in_fight_cores=in_fight,
                    attributes=attrs_dict,
                    version=ab_version,
                    spell_catalog=spell_cat,
                )
                new_errs = [e for e in cand_errs if e not in tree_errs]
                if new_errs:
                    ability_states[ab_id] = {
                        "status": "locked",
                        "reason": new_errs[0],
                        "ap_cost": marg_ap,
                    }
                else:
                    ability_states[ab_id] = {
                        "status": "available",
                        "reason": None,
                        "ap_cost": marg_ap,
                    }

    # Per-spell live unlock/cost state when magic is enabled.
    spell_states: dict[str, dict[str, Any]] = {}
    utility_spell_states: dict[str, dict[str, Any]] = {}
    if res.allows_spells():
        selected_spells = set(build.spells)
        base_sp_extra = extra_spell_sp_cost(
            build.abilities, build.spells, spell_catalog=spell_cat
        )
        for sid, sp in active_combat_spells(spell_cat).items():
            if sid in selected_spells:
                spell_states[sid] = {"status": "selected", "reason": None, "sp_cost": 0}
            elif ignore_budget or any(cid in owned_cats for cid in sp.category_ids):
                marg_sp = (
                    extra_spell_sp_cost(
                        build.abilities, (*build.spells, sid), spell_catalog=spell_cat
                    )
                    - base_sp_extra
                )
                spell_states[sid] = {
                    "status": "available",
                    "reason": None,
                    "sp_cost": max(0, marg_sp),
                }
            else:
                opts = " or ".join(TREE_ABILITIES[c].name for c in sp.category_ids)
                spell_states[sid] = {
                    "status": "locked",
                    "reason": f"Requires {opts}",
                    "sp_cost": 1,
                }
        selected_util = set(build.utility_spells)
        for uid, usp in UTILITY_SPELLS.items():
            if spell_cat == "v0_14_0" and usp.tree != "wizard" and uid not in selected_util:
                continue
            if uid in selected_util:
                utility_spell_states[uid] = {"status": "selected", "reason": None, "sp_cost": 1}
            elif ignore_budget:
                utility_spell_states[uid] = {"status": "available", "reason": None, "sp_cost": 1}
            elif not usp.schools:
                if usp.tree in build.cores:
                    utility_spell_states[uid] = {
                        "status": "available",
                        "reason": None,
                        "sp_cost": 1,
                    }
                else:
                    utility_spell_states[uid] = {
                        "status": "locked",
                        "reason": f"Requires {usp.tree.capitalize()} Core",
                        "sp_cost": 1,
                    }
            elif any(sch in owned_schools for sch in usp.schools):
                utility_spell_states[uid] = {"status": "available", "reason": None, "sp_cost": 1}
            else:
                opts = " or ".join(sch.capitalize() for sch in usp.schools)
                utility_spell_states[uid] = {
                    "status": "locked",
                    "reason": f"Requires any Tier 1 {opts} category",
                    "sp_cost": 1,
                }

    # Live derived sheet per loadout — still computed even when temporarily over EP/AP/SP budget!
    loadout_cards: dict[str, dict[str, Any]] = {}
    default_lo: str | None = build.loadouts[0][0] if build.loadouts else None
    profile: CombatProfile | None = None
    if attrs_ok and loadouts_ok:
        try:
            profile = derive(replace(build, budget="ignore"), rules, table)
            for idx, lo_prof in enumerate(profile.loadouts):
                ordered = (lo_prof, *(x for i, x in enumerate(profile.loadouts) if i != idx))
                sub_profile = replace(profile, loadouts=ordered)
                loadout_cards[lo_prof.name] = preview_combatant_card(
                    sub_profile, rules, table, cid=name
                )
        except (ConfigError, BudgetError) as exc:
            errors.append(str(exc))

    # Core / Keystone cost breakdown for UI display
    non_core_ks = non_core_keystone_count(
        build.abilities, in_fight_cores=in_fight, version=ab_version
    )
    cur_ks_ap = res.total_keystone_cost(len(build.cores), non_core_ks, build.attributes.INT)
    next_core_cost = (
        res.total_keystone_cost(len(build.cores) + 1, non_core_ks, build.attributes.INT)
        - cur_ks_ap
    )
    next_non_core_ks_cost = (
        res.total_keystone_cost(len(build.cores), non_core_ks + 1, build.attributes.INT)
        - cur_ks_ap
    )
    free_cat_credit = free_spell_category_credit(
        build.cores, build.abilities, version=ab_version
    )

    return {
        "valid": len(errors) == 0,
        "ruleset": rules.name,
        "equipment_table": eq_name,
        "errors": errors,
        "warnings": _tactical_warnings(build, rules, table, profile) if attrs_ok else [],
        "budget": {
            "mode": build.budget,
            "ep_spent": ep_spent,
            "ep_budget": ep_budget,
            "ep_remaining": ep_budget - ep_spent,
            "ap_spent": ap_spent,
            "ap_budget": ap_budget,
            "ap_remaining": ap_budget - ap_spent,
            "next_core_cost": next_core_cost,
            "next_keystone_cost": next_non_core_ks_cost,
            "keystones": len(build.cores) + non_core_ks,
            "non_core_keystones": non_core_ks,
            "free_category_credit": free_cat_credit,
            "sp_enabled": sp_enabled,
            "sp_spent": sp_spent,
            "sp_budget": sp_budget,
            "sp_remaining": sp_budget - sp_spent,
            "sp_attr_cost": sp_attr_cost,
            "sp_extra_spell_cost": sp_extra_spell,
            "sp_utility_cost": sp_utility_cost,
        },
        "ability_states": ability_states,
        "spell_states": spell_states,
        "utility_spell_states": utility_spell_states,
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
            card["precast_spells"] = list(c.precast_spells)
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
