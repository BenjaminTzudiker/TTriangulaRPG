"""Structured JSON wire protocol for interactive clients (web UI, bots, external tools).

Complements `wire.py` (which serializes requests) with:
- static `Battlefield` geometry serialization;
- rich per-combatant card views (preserving `Observation` visibility rules);
- 0ms client-side hover hints (threat maps, cheapest paths, non-dominated block frontier,
  per-enemy OA avoidance prices, and melee/ranged target quote previews);
- bijective structured JSON answer encoding and decoding for all 11 decision kinds.
"""

from collections.abc import Mapping
from fractions import Fraction
from typing import Any

from stamina_engine.abilities.tree import (
    TREE_ABILITIES,
    core_ability_spec,
    heavy_impact_min_steps,
    resolve_spec,
)
from stamina_engine.agents.decisions import (
    AbilityRequest,
    AimChoice,
    AimRequest,
    Attack,
    AttackBarrier,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CastSpell,
    CombatantView,
    CommitChoice,
    Commitment,
    DiveRequest,
    Draw,
    DropProne,
    DropSustain,
    EndTurn,
    Flee,
    ForcedMoveRequest,
    ForceMove,
    HelpDying,
    HoldRequest,
    Holds,
    Move,
    MoveOptions,
    OATake,
    Observation,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    SandInTheEyes,
    ShiftHold,
    Shoot,
    SpellOption,
    StandUp,
    Surrender,
    SustainKeep,
    SustainKeepRequest,
    TakeOA,
    TurnCommand,
    UnshakenKeep,
    UnshakenRequest,
    UseAbility,
)
from stamina_engine.agents.grid_view import Board, bodies_from
from stamina_engine.agents.wire import KINDS
from stamina_engine.agents.wire import request as wire_request
from stamina_engine.agents.wire import view as wire_view
from stamina_engine.analysis.dist import Joint, p_any_crit
from stamina_engine.analysis.dist import attack as dist_attack
from stamina_engine.analysis.dist import mean as dist_mean
from stamina_engine.analysis.ranged import shot as ranged_shot_dist
from stamina_engine.analysis.ranged import totals as ranged_totals
from stamina_engine.core.dice import Dice
from stamina_engine.core.errors import RulesError, Unaffordable
from stamina_engine.core.mathx import even_count, odd_count, round_half_up
from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.los import Cover, cover
from stamina_engine.grid.threat import primary_melee_weapon, ranged_weapon_for, threatened_by
from stamina_engine.model.derive import (
    CombatProfile,
    LoadoutProfile,
    WeaponProfile,
    aimed_spell_weapon_profile,
    equipment_for,
)
from stamina_engine.model.equipment import EquipmentTable, load_table
from stamina_engine.model.state import incap_hp_threshold, min_active_hp
from stamina_engine.rules.components.defenses import V09Defenses
from stamina_engine.rules.components.dying import DirectHPDying
from stamina_engine.rules.components.movement import V09Movement
from stamina_engine.rules.components.resources import V09Resources
from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import FRESH, Pricing
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import COMBAT_SPELLS, UTILITY_SPELLS, precast_mode_for
from stamina_engine.spells.geometry import area_3x3, aura_cells, burst_1, cone_3, line_6

cites = ("Packet: Starting Combat and Turn Structure", "Review F11")


def request_kind(req: object) -> str:
    name = type(req).__name__
    return KINDS.get(name, name)


def battlefield_wire(field: Battlefield | None) -> dict[str, Any] | None:
    """Static map geometry sent once per battle or room join."""
    if field is None:
        return None
    terrain = [
        [field.terrain((x, y)).name for x in range(field.width)] for y in range(field.height)
    ]
    return {
        "name": field.name,
        "width": field.width,
        "height": field.height,
        "rows": list(field.rows),
        "terrain": terrain,
        "exits": [[x, y] for x, y in field.exits()],
    }


def _fmt_signed(n: int) -> str:
    return f"+{n}" if n >= 0 else str(n)


def _dice_crit_text(dice: tuple[Dice, ...], widen: int, rules: RuleSet) -> str:
    parts = []
    for d in dice:
        faces = [
            f
            for f in range(1, d.size + 1)
            if rules.crit.is_crit(f, d.size, widen)
        ]
        if faces:
            span = str(faces[0]) if len(faces) == 1 else f"{faces[0]}–{faces[-1]}"
            parts.append(f"{span} on d{d.size}")
    return ", ".join(parts) if parts else "none"


def _crit_text(weapon: WeaponProfile, rules: RuleSet) -> str:
    return _dice_crit_text(weapon.damage.dice, weapon.crit_widen, rules)


def _ability_details(
    v: CombatantView,
    rules: RuleSet,
    *,
    skip_next_recovery: bool = False,
    opportunist_used: bool = False,
    press_wound_used: bool = False,
    measured_tempo_used: bool = False,
    closing_charge_used: bool = False,
    circle_guard_used: bool = False,
    abj_free_esc_used: int = 0,
) -> list[dict[str, Any]]:
    """Structured character abilities and rule-accurate explanations for the active RuleSet."""
    g = v.gear
    attrs = g.attributes
    mode = rules.resources.core_abilities_mode()
    weapon = g.weapon
    out: list[dict[str, Any]] = []

    _CORE_MAP = {
        "fighter_core": "fighter",
        "rogue_core": "rogue",
        "barbarian_core": "barbarian",
        "monk_core": "monk",
        "wizard_core": "wizard",
        "cleric_core": "cleric",
    }

    for raw in v.profile.abilities:
        if raw in _CORE_MAP:
            tree = _CORE_MAP[raw]
            cspec = core_ability_spec(tree, rules)
            if not cspec.active or mode == "strain":
                lines = list(cspec.details)
                if mode == "strain" and tree == "fighter":
                    lines = [
                        "Window: on your turn, off-turn, or before declaring blocks.",
                        f"Cost: 3 strain · Effect: recover +{v.profile.recovery} stamina now.",
                    ]
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": cspec.active,
                        "spent": False,
                        "status_note": None if cspec.active else "off",
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
            elif tree == "fighter":
                lines = [
                    cspec.details[0],
                    f"Effect: recover +{v.profile.recovery} stamina now, then skip your next "
                    "end-of-turn recovery (cannot reuse until skipped).",
                    cspec.details[2],
                ]
                if skip_next_recovery:
                    lines.append("Status: USED — next end-of-turn recovery will be skipped.")
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": True,
                        "spent": skip_next_recovery,
                        "status_note": "skip next rec" if skip_next_recovery else None,
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
            elif tree == "rogue":
                base_cap = rules.resources.opportunist_cap_base()
                cap = base_cap + attrs.CUN
                lines = [
                    *cspec.details,
                    f"Current budget cap: {cap} stamina ({base_cap} + CUN {attrs.CUN}).",
                ]
                if opportunist_used:
                    lines.append("Status: USED since your last turn ended (resets at turn end).")
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": True,
                        "spent": opportunist_used,
                        "status_note": "used" if opportunist_used else None,
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
            elif tree == "barbarian":
                w_base = weapon.base if (weapon is not None and not weapon.ranged) else 0
                lines = [
                    cspec.details[0],
                    "Effect: recover stamina equal to your weapon's base cost"
                    + (f" (+{w_base} with {weapon.name})" if weapon and w_base else "")
                    + ", up to Max Stamina"
                    + (
                        " (upgraded by Relentless Fury to the attack's most expensive step)."
                        if "relentless_fury" in v.profile.abilities
                        else "."
                    ),
                    cspec.details[2],
                ]
                if press_wound_used:
                    lines.append("Status: USED this turn (resets on your next turn).")
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": True,
                        "spent": press_wound_used,
                        "status_note": "used" if press_wound_used else None,
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
            elif tree in ("wizard", "cleric"):
                stat_name = "INT" if tree == "wizard" else "WIL"
                stat_val = attrs.INT if tree == "wizard" else attrs.WIL
                lines = [
                    *cspec.details,
                    f"Casting STAT: {stat_name} ({stat_val}) · "
                    f"Free casting hands: {g.casting_free_hands} · "
                    f"Armor spell tax: +{g.spell_armor_tax}/action",
                    f"Known combat spells: {len(v.profile.spells)}",
                ]
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": True,
                        "spent": False,
                        "status_note": f"{stat_name} {stat_val}",
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
            else:  # monk
                unit = rules.resources.poised_guard_block_cost(g.armor, g.shield is not None)
                prone_extra = rules.movement.prone_stamina_extra() if v.prone else 0
                bind_extra = v.bind_action_extra
                if unit is None:
                    lines = [
                        "Requirement: unarmored (0 armor) and carrying no shield — "
                        "NOT MET with current gear.",
                        *cspec.details[:2],
                    ]
                    status_note: str | None = "needs unarmored"
                    spent_flag = True
                else:
                    eff_unit = unit + prone_extra + bind_extra
                    cost_parts = ["1 base"]
                    if g.armor > 0:
                        cost_parts.append(f"+{g.armor} {g.armor_name} armor")
                    if g.shield is not None:
                        cost_parts.append("+2 shield")
                    if prone_extra:
                        cost_parts.append(f"+{prone_extra} prone")
                    if bind_extra:
                        cost_parts.append(f"+{bind_extra} restrained")
                    max_blks = 3 if "trained_guard" in v.profile.abilities else 2
                    lines = [
                        f"Current cost: {eff_unit} held stamina per perfect block "
                        f"({' '.join(cost_parts)}), up to {max_blks} blocks"
                        + (" (Trained Guard)." if max_blks == 3 else "."),
                        *cspec.details[:2],
                    ]
                    status_note = f"{eff_unit} held/blk" if eff_unit > 1 else None
                    spent_flag = False
                out.append(
                    {
                        "id": raw,
                        "name": cspec.short,
                        "kind": "core",
                        "active": True,
                        "spent": spent_flag,
                        "status_note": status_note,
                        "title": cspec.title,
                        "summary": cspec.summary,
                        "lines": lines,
                    }
                )
        elif raw in TREE_ABILITIES and (raw != "riposte" or mode == "in_fight"):
            spec = resolve_spec(
                TREE_ABILITIES[raw],
                rules.resources.ability_catalog_version(),
                spell_catalog=rules.resources.spell_catalog_version(),
            )
            if spec.classless:
                tree_tags = "Classless"
            else:
                tree_tags = ", ".join(
                    f"{t.capitalize()} T{r}"
                    + (" unlock" if spec.unlocks_tier is not None else "")
                    for t, r in spec.trees
                )
            lines = list(spec.details)
            spent = False
            status_note = None
            if raw == "steady_aim" and not rules.resources.steady_aim_on_turn_only():
                lines[0] = (
                    "When shooting a creature you hold (including Opportunist in this ruleset), "
                    "spend held stamina to pay for aim steps."
                )
            elif raw == "heavy_impact":
                min_s = heavy_impact_min_steps(attrs.STR)
                oa_note = " (and OAs)" if attrs.STR >= 5 else ""
                lines.append(
                    f"Current threshold at STR {attrs.STR}: {min_s}+ steps{oa_note} "
                    "with a base-3+ melee weapon."
                )
            elif raw == "sand_in_the_eyes" and not g.has_free_hand:
                spent = True
                status_note = "needs free hand"
                lines.append("Requirement: a free hand — NOT MET with current gear.")
            elif raw == "bind_the_blade" and not g.duelist_active:
                spent = True
                status_note = "needs Duelist gear"
            elif raw == "measured_tempo":
                if not g.duelist_active:
                    spent = True
                    status_note = "needs Duelist gear"
                elif measured_tempo_used:
                    spent = True
                    status_note = "used"
            elif raw == "shield_wall" and g.shield is None:
                spent = True
                status_note = "needs shield"
            elif (raw == "closing_charge" and closing_charge_used) or (
                raw == "circle_the_guard" and circle_guard_used
            ):
                spent = True
                status_note = "used"
            elif raw == "abjuration_specialist":
                cap = odd_count(attrs.INT)
                used = max(abj_free_esc_used, v.abj_free_esc_used)
                rem = max(0, cap - used)
                if cap <= 0:
                    spent = True
                    status_note = "INT 0"
                    lines.append(
                        "Current cycle budget at INT 0: 0 waived Abjuration actions "
                        "(gains 1/2/3 at INT 1/3/5)."
                    )
                else:
                    spent = rem <= 0
                    status_note = f"{rem}/{cap} free esc" if rem > 0 else "used"
                    lines.append(
                        f"Current cycle budget at INT {attrs.INT}: {rem} of {cap} "
                        "non-escalating Abjuration actions left (resets at end of your turn)."
                    )
            elif raw in ("last_stand", "unbroken"):
                wil = attrs.WIL
                thresh = incap_hp_threshold(v.profile.abilities, wil)
                stacked = (
                    "last_stand" in v.profile.abilities and "unbroken" in v.profile.abilities
                )
                if wil <= 0:
                    status_note = "WIL 0"
                    lines.append(
                        "Current threshold at WIL 0: 0 HP (no lowering until WIL >= 1)."
                    )
                else:
                    other = "Unbroken" if raw == "last_stand" else "Last Stand"
                    stack_tag = f", stacked with {other}" if stacked else ""
                    status_note = f"down <= {thresh} HP"
                    lines.append(
                        f"Current incapacitation threshold: {thresh} HP "
                        f"(WIL {wil}{stack_tag}) or 0 Max Stamina."
                    )
            out.append(
                {
                    "id": raw,
                    "name": spec.name,
                    "kind": "ability",
                    "active": True,
                    "spent": spent,
                    "status_note": status_note,
                    "title": f"{spec.name} ({tree_tags})",
                    "summary": spec.summary,
                    "lines": lines,
                }
            )
        elif raw == "heavy_swing":
            out.append(
                {
                    "id": raw,
                    "name": "Heavy Swing",
                    "kind": "ability",
                    "active": True,
                    "spent": False,
                    "status_note": None,
                    "title": "Heavy Swing",
                    "summary": "Spend extra stamina per melee step to punch through armor.",
                    "lines": [
                        "Window: when declaring a melee attack (before committing steps).",
                        "Effect: each attack step costs +1 stamina, and the attack ignores "
                        "2 additional points of armor.",
                    ],
                }
            )
        elif raw == "riposte":
            out.append(
                {
                    "id": raw,
                    "name": "Riposte",
                    "kind": "ability",
                    "active": True,
                    "spent": False,
                    "status_note": None,
                    "title": "Riposte",
                    "summary": "Counter-attack after stopping a melee strike with a perfect block.",
                    "lines": [
                        "Window: immediately after resolving a melee attack against which you "
                        "made at least 1 perfect block.",
                        "Effect: make an opportunity attack on the attacker (priced and capped "
                        "like any OA, including any held stamina on them).",
                    ],
                }
            )
        elif raw == "tactical_withdrawal":
            out.append(
                {
                    "id": raw,
                    "name": "Tactical Withdrawal",
                    "kind": "ability",
                    "active": True,
                    "spent": False,
                    "status_note": None,
                    "title": "Tactical Withdrawal",
                    "summary": "Step back out of melee reach before an attack lands.",
                    "lines": [
                        "Window: reactions step when targeted by a melee attack.",
                        f"Cost: 2 stamina (not an escalating off-turn action) · Move up to "
                        f"{g.squares_per_purchase} sq (provokes OAs as normal).",
                        "If the attacker can no longer reach you, the attack is avoided.",
                    ],
                }
            )
        else:
            label = raw.replace("_", " ").title()
            out.append(
                {
                    "id": raw,
                    "name": label,
                    "kind": "ability",
                    "active": True,
                    "spent": False,
                    "status_note": None,
                    "title": label,
                    "summary": "Special character ability.",
                    "lines": [f"Ability key: {raw}"],
                }
            )
    return out


def combatant_explanations(
    v: CombatantView,
    rules: RuleSet,
    table: EquipmentTable | None = None,
    *,
    skip_next_recovery: bool = False,
    opportunist_used: bool = False,
    press_wound_used: bool = False,
    measured_tempo_used: bool = False,
    closing_charge_used: bool = False,
    circle_guard_used: bool = False,
    abj_free_esc_used: int = 0,
) -> dict[str, dict[str, Any]]:
    """Rule-accurate mouseover breakdown for every number and item on a character sheet."""
    eq = table or load_table(equipment_for(rules))
    pricing = Pricing(rules)
    trackers = v.trackers or FRESH
    g = v.gear
    attrs = g.attributes
    armor_spec = eq.armor_named(g.armor_name)
    shield_spec = eq.shield(g.shield) if g.shield else None
    weapon = g.weapon
    off = g.off_hand_weapon
    def_rule = rules.defenses
    res_rule = rules.resources
    mv_rule = rules.movement
    other_loadouts = [
        lo for lo in v.profile.loadouts if lo.name != g.name and lo.armor_name == g.armor_name
    ]

    def _draw_cost_note(lo: LoadoutProfile) -> str:
        q_free = pricing.draw(
            g, lo, on_turn=True, used_weapon=False, bow_hands=False, trackers=trackers
        )
        q_off = pricing.draw(
            g, lo, on_turn=False, used_weapon=False, bow_hands=False, trackers=trackers
        )
        q_after = pricing.draw(
            g, lo, on_turn=False, used_weapon=True, bow_hands=False, trackers=trackers
        )
        parts: list[str] = []
        if q_free is not None:
            free_txt = "free on turn before acting"
            parts.append(free_txt if q_free.total == 0 else f"{q_free.total}s on turn")
        if q_off is not None:
            tag = "quick-draw, " if (lo.weapon and lo.weapon.quick_draw) else ""
            if q_after is not None and q_after.total == q_off.total:
                parts.append(f"{tag}{q_off.total}s off-turn / reaction draw")
            else:
                parts.append(f"{tag}{q_off.total}s off-turn / reaction (if unused)")
        return "; ".join(parts) if parts else "turn-only loadout swap"

    # --- Melee Defense ---
    md_lines: list[str] = []
    md_potential: list[str] = []
    req_prof = def_rule.requires_proficiency()
    has_melee = weapon is not None and not weapon.ranged and (not req_prof or weapon.proficient)
    has_second = off is not None and not off.ranged and (not req_prof or off.proficient)
    shield_md = (
        shield_spec.melee
        if (shield_spec is not None and shield_spec.melee_strength <= attrs.STR)
        else 0
    )
    if isinstance(def_rule, V09Defenses):
        base_md = def_rule.melee_base_bonus() if attrs.AGI >= 0 else 0
        md_lines.append(
            f"Base Melee Defense: {_fmt_signed(base_md)}"
            + (" (0 when AGI < 0)" if attrs.AGI < 0 else "")
        )
        if weapon is None:
            if g.unarmed is not None:
                md_lines.append(
                    f"Weapon (unarmed free hand, {g.unarmed.damage} dmg): +0 Melee Defense"
                )
            else:
                md_lines.append("Weapon (unarmed): +0")
        elif weapon.ranged:
            md_lines.append(f"Weapon ({weapon.name}, ranged): +0")
        elif has_melee:
            w_bonus = def_rule.proficient_weapon if attrs.FIN >= 0 else 0
            md_lines.append(f"Melee weapon ({weapon.name}): {_fmt_signed(w_bonus)}")
            fin_bonus = even_count(attrs.FIN)
            md_lines.append(f"Even Finesse (FIN {attrs.FIN}): {_fmt_signed(fin_bonus)}")
            if weapon.grip == "two" and def_rule.two_hander_bonus:
                md_lines.append(f"Two-handed grip: {_fmt_signed(def_rule.two_hander_bonus)}")
            if has_second and shield_md == 0 and def_rule.second_weapon_bonus:
                md_lines.append(
                    f"Second weapon ({off.name if off else ''}): "
                    f"{_fmt_signed(def_rule.second_weapon_bonus)}"
                )
        else:
            md_lines.append(f"Weapon ({weapon.name}, not proficient): +0")
        if shield_spec is not None:
            if shield_md:
                md_lines.append(f"Shield ({shield_spec.name}): {_fmt_signed(shield_md)}")
            else:
                md_lines.append(
                    f"Shield ({shield_spec.name}): +0 (needs STR {shield_spec.melee_strength})"
                )
        agi_md = def_rule._agi_bonus(
            attrs.AGI, armor_spec.agility_step, g.armor_name, attrs.STR
        )
        if def_rule.armor_agility_mode == "str_gate" and g.armor_name in ("medium", "heavy"):
            gate = "even STR" if g.armor_name == "medium" else "even STR − 1"
            md_lines.append(
                f"Agility (AGI {attrs.AGI}, {g.armor_name} armor caps by {gate}): "
                f"{_fmt_signed(agi_md)}"
            )
        else:
            md_lines.append(f"Even Agility (AGI {attrs.AGI}): {_fmt_signed(agi_md)}")
    else:
        md_lines.append(f"Derived Melee Defense: {g.melee_defense}")

    for lo in other_loadouts:
        diff = lo.melee_defense - g.melee_defense
        if diff != 0:
            w_desc = lo.weapon.name if lo.weapon else "unarmed"
            if lo.shield and lo.shield != g.shield:
                w_desc = f"{w_desc} + {lo.shield}"
            md_potential.append(
                f"Draw {lo.name} ({w_desc}): MD {lo.melee_defense} ({_fmt_signed(diff)}) — "
                f"{_draw_cost_note(lo)}"
            )
    md_potential.append(
        "Point-blank shots (shooter within your reach): uses MD + cover (+1 half / +2 3/4)"
    )

    # --- Ranged Defense ---
    rd_lines: list[str] = []
    rd_potential: list[str] = []
    shield_rd = (
        shield_spec.ranged
        if (shield_spec is not None and shield_spec.ranged_strength <= attrs.STR)
        else 0
    )
    if isinstance(def_rule, V09Defenses):
        base_rd = def_rule.base if attrs.AGI >= 0 else 0
        rd_lines.append(f"Base Ranged Defense: {_fmt_signed(base_rd)}")
        if shield_spec is not None:
            if shield_rd:
                rd_lines.append(f"Shield ({shield_spec.name}): {_fmt_signed(shield_rd)}")
            else:
                rd_lines.append(
                    f"Shield ({shield_spec.name}): +0 (needs STR {shield_spec.ranged_strength})"
                )
        if def_rule.ranged_mode == "dodge_folded":
            agi_rd = def_rule._agi_bonus(
                attrs.AGI, armor_spec.agility_step, g.armor_name, attrs.STR, fine=True
            )
            rd_lines.append(f"Agility ({g.armor_name} armor): {_fmt_signed(agi_rd)}")
    else:
        rd_lines.append(f"Derived Ranged Defense: {g.ranged_defense}")
    prone_rd = mv_rule.prone_ranged_defense() if (v.prone and mv_rule.allows_prone()) else 0
    if prone_rd:
        rd_lines.append(
            f"Prone condition: {_fmt_signed(prone_rd)} RD "
            "(does not stack with a dive reaction's +1 RD)"
        )
    rx_bonus = rules.ranged.reaction_defense()
    if rx_bonus:
        eff_rx = rx_bonus + (1 if "clean_escape" in v.profile.abilities else 0)
        ce_tag = " (Clean Escape)" if eff_rx > rx_bonus else ""
        note = (
            f" (does not stack with Prone's +{mv_rule.prone_ranged_defense()} RD)"
            if mv_rule.allows_prone()
            else " (only against a shot you dash in reaction to)"
        )
        rd_potential.append(
            f"Reacting / diving to a shot: +{eff_rx} RD{ce_tag}{note}"
        )
    if mv_rule.allows_prone() and not v.prone:
        rd_potential.append(
            f"Prone: +{mv_rule.prone_ranged_defense()} RD (free on your turn, or 1 dash off-turn "
            "/ dive prone in place; does not stack with dive +1 RD)"
        )
    rd_potential.append("Cover: +1 RD (half cover) or +2 RD (3/4 cover, or diving behind cover)")
    if g.melee_defense != g.ranged_defense:
        rd_potential.append(
            f"Point-blank shot (shooter within your melee reach): uses MD ({g.melee_defense}) "
            "instead + cover"
        )
    for lo in other_loadouts:
        diff = lo.ranged_defense - g.ranged_defense
        if diff != 0:
            rd_potential.append(
                f"Switch to {lo.name}: RD {lo.ranged_defense} ({_fmt_signed(diff)}) — "
                f"{_draw_cost_note(lo)}"
            )

    # --- Armor ---
    dash_base = mv_rule.extra_movement_cost() + g.armor_dash_extra
    arm_lines = [
        f"Armor tier: {g.armor_name} (blocks {g.armor} damage after blocks)",
        f"Strength requirement: {armor_spec.strength_requirement} (character STR {attrs.STR})",
    ]
    if g.armor_action_extra > 0:
        arm_lines.append(
            f"STR short by {g.armor_action_extra}: +{g.armor_action_extra} stamina per action"
        )
    elif armor_spec.strength_requirement > 0:
        arm_lines.append("Strength requirement met: no action penalty")
    arm_lines.append(f"Dash base cost in {g.armor_name} armor: {dash_base} stamina")
    if rules.defenses.has_armor_spell_tax():
        raw_tax = rules.defenses.armor_spell_tax_amount(g.armor_name)
        if g.spell_armor_tax > 0:
            red_note = (
                f" (reduced from +{raw_tax})"
                if g.spell_armor_tax < raw_tax
                else ""
            )
            arm_lines.append(
                f"Spellcasting tax: +{g.spell_armor_tax} stamina per spell action{red_note}"
            )
        elif raw_tax > 0:
            arm_lines.append(
                f"Spellcasting tax: +0 (fully negated from +{raw_tax} by casting training)"
            )
    if rules.crit.variant == "double_once":
        crit_note = (
            "Critical hits: each crit die ignores 1 armor (and doubles remaining HP damage once)"
        )
    elif rules.crit.variant == "per_die_if_through":
        crit_note = (
            "Critical hits: each crit die ignores 1 armor (and adds +1 if any damage gets through)"
        )
    else:
        crit_note = "Critical hits: each crit die ignores 1 armor"
    arm_potential = [
        crit_note,
        "Piercing weapons reduce effective armor by their Piercing value",
    ]

    # --- Movement ---
    mov_lines: list[str] = []
    if isinstance(mv_rule, V09Movement):
        duel_part = " + 1 (Duelist)" if g.duelist_active else ""
        mov_lines.append(
            f"Free movement: {mv_rule.free_base} base + {odd_count(attrs.AGI)} "
            f"(odd AGI {attrs.AGI}){duel_part} = {g.movement} sq/turn"
        )
    else:
        mov_lines.append(f"Free movement: {g.movement} sq/turn")
    if g.duelist_active:
        mov_lines.append(
            "Duelist active (1H light/medium weapon, empty off-hand): once/turn after a melee "
            "attack, spend all remaining free movement to step 1 sq (no OA from target unless held)"
        )
    swift_note = " (includes +1 Swift Step)" if "swift_step" in v.profile.abilities else ""
    mov_potential = [
        f"Extra on-turn move: +{g.extra_squares_per_purchase} sq/purchase"
        f"{swift_note} (base {dash_base} stam + escalation)",
        f"Off-turn dash: {g.squares_per_purchase} sq/purchase"
        f"{swift_note} (base {dash_base} stam + escalation)",
    ]
    if mv_rule.allows_prone():
        if v.prone:
            mov_lines.append(
                f"Prone: crawling costs {mv_rule.prone_move_multiplier()} movement squares per "
                f"grid square; standing up costs {mv_rule.prone_stand_squares()} movement squares"
            )
        else:
            mov_potential.append(
                f"Prone: drop prone free on your turn (or 1 dash off-turn); crawling costs "
                f"{mv_rule.prone_move_multiplier()} sq/grid square, standing costs "
                f"{mv_rule.prone_stand_squares()} movement squares"
            )

    # --- HP & Stamina & Recovery ---
    hp_lines: list[str] = []
    if isinstance(res_rule, V09Resources):
        if res_rule.hp_strength == "per_even":
            str_hp = res_rule.hp_per_even * even_count(attrs.STR)
            hp_lines.append(
                f"Max HP: {res_rule.hp_base} base + {str_hp} "
                f"({res_rule.hp_per_even}/even STR {attrs.STR}) = {v.profile.hp_max}"
            )
        else:
            hp_lines.append(
                f"Max HP: {res_rule.hp_base} base + {attrs.STR} (STR) = {v.profile.hp_max}"
            )
    else:
        hp_lines.append(f"Max HP: {v.profile.hp_max}")
    dying_rule = rules.dying
    incap_thr = incap_hp_threshold(v.profile.abilities, attrs.WIL)
    if isinstance(dying_rule, DirectHPDying):
        if incap_thr < 0:
            has_ls = "last_stand" in v.profile.abilities
            has_ub = "unbroken" in v.profile.abilities
            src = (
                "Last Stand + Unbroken"
                if (has_ls and has_ub)
                else ("Last Stand" if has_ls else "Unbroken")
            )
            hp_lines.append(
                f"At {incap_thr} HP or below (or 0 Max Stamina): Incapacitated "
                f"({src}, WIL {attrs.WIL}; optional to stay active at 0 to {incap_thr + 1} HP)"
            )
            hp_lines.append(
                f"Below 0 HP: Dying; at −{v.profile.hp_max} HP (−Max HP): Dead"
            )
        else:
            hp_lines.append(
                f"At 0 HP or below: Incapacitated & Dying; at −{v.profile.hp_max} HP "
                "(−Max HP): Dead"
            )
        hp_lines.append(
            f"Dying roll (start of turn): {dying_rule.roll_count}d{dying_rule.roll_size} + STR "
            f"(lose 1 HP below {dying_rule.bleed_below} + (−HP); stabilize at "
            f"{dying_rule.stabilize_at} + (−HP)+)"
        )
        if dying_rule.help_enabled:
            hp_lines.append(
                f"Help (adjacent): {dying_rule.roll_count}d{dying_rule.roll_size} + INT "
                f">= {dying_rule.help_at} + (−HP) to stabilize"
            )
    elif dying_rule.uses_shock():
        hp_lines.append("At 0 HP: Incapacitated (System Shock); at −10 HP or 10 Shock: Dead")
    else:
        hp_lines.append("At 0 HP or below: out of the fight")
    if res_rule.floors_hp_term():
        hp_lines.append("Each HP lost reduces Max Stamina by 1 (floored at 0 HP)")
    else:
        hp_lines.append(
            "Each HP lost reduces Max Stamina by 1 (even below 0 HP, floored at 0)"
        )

    stam_lines: list[str] = []
    lost_cap = max(0, v.profile.stamina_max - v.max_stamina)
    if isinstance(res_rule, V09Resources):
        lvl_bonus = round_half_up(Fraction(v.profile.level, res_rule.stamina_level_div))
        if res_rule.floor_hp_term:
            hp_term = max(v.hp, 0)
            stam_lines.append(
                f"Max Stamina: {res_rule.stamina_base} base + {hp_term} current HP + "
                f"{lvl_bonus} (L{v.profile.level}) = {v.max_stamina}"
            )
        else:
            stam_lines.append(
                f"Max Stamina: max(0, {res_rule.stamina_base} base + {v.hp} current HP + "
                f"{lvl_bonus} (L{v.profile.level})) = {v.max_stamina}"
            )
    else:
        stam_lines.append(f"Current Max Stamina: {v.max_stamina}")
    if lost_cap:
        stam_lines.append(
            f"Wounds reduce cap by −{lost_cap} (healthy max {v.profile.stamina_max})"
        )
    if v.prone and mv_rule.allows_prone():
        stam_lines.append(
            f"Prone penalty: +{mv_rule.prone_stamina_extra()} stamina on melee attacks, OAs, "
            "shots, aims, and paid blocks"
        )
    sustain_total = sum(s.held for s in v.sustained) + (
        v.sustain_surcharge if v.sustained else 0
    )
    held_total = sum(v.holds.values()) + v.reach_hold + sustain_total
    sustain_tag = f" ({sustain_total} Sustain)" if sustain_total > 0 else ""
    stam_lines.append(
        f"Ready: {v.stamina} · Held: {held_total}{sustain_tag} · Returning: {v.parked}"
        + ("" if v.stamina_exact else " (estimated)")
    )
    if v.reach_hold > 0:
        stam_lines.append(f"Hold the Line (entire reach): {v.reach_hold} stam")
    for sus in v.sustained:
        sp_def = COMBAT_SPELLS.get(sus.spell_id)
        sp_name = sp_def.name if sp_def is not None else sus.spell_id
        sup = " [SUPPRESSED]" if sus.suppressed else ""
        pip_txt = (
            f"{sus.held}/{sus.sustain_cost} held stam"
            if sus.held != sus.sustain_cost
            else f"{sus.held} held stam"
        )
        stam_lines.append(f"Sustaining {sp_name}: {pip_txt}{sup}")
    if v.sustain_surcharge > 0 and v.sustained:
        stam_lines.append(
            f"Multi-sustain surcharge: +{v.sustain_surcharge} held stam "
            f"({len(v.sustained)} active spells)"
        )

    rec_lines = [
        f"Regains +{v.profile.recovery} stamina at the end of turn (capped at Max Stamina)."
    ]
    if isinstance(res_rule, V09Resources):
        lvl_rec = round_half_up(Fraction(v.profile.level, res_rule.recovery_level_div))
        rec_lines.append(
            f"Formula: {res_rule.recovery_base} base + {lvl_rec} "
            f"(round(L{v.profile.level}/{res_rule.recovery_level_div}))"
        )

    # --- Weapon ---
    def _weapon_tip(wp: WeaponProfile) -> dict[str, Any]:
        if wp.name == "unarmed":
            lines = [
                f"Grip: free hand · Base cost: {wp.base} stam/step",
                f"Damage: {wp.damage} (1 + STR per step; flat damage)",
                f"Reach: {wp.reach} square",
                "Does not grant melee-weapon Melee Defense (+0 MD).",
                "Unarmed opportunity attacks are paid only from held stamina.",
            ]
            return {
                "title": "Unarmed Strike (melee)",
                "summary": "Free-hand melee strike (Packet 0.12.4+).",
                "lines": lines,
            }
        spec = eq.weapon(wp.name)
        raw_expr = str(spec.damage(wp.grip))
        lines = [
            f"Grip: {wp.grip}-handed · Base cost: {wp.base} stam"
            + ("/shot" if wp.ranged else "/step"),
            f"Damage: {wp.damage} (formula: {raw_expr})",
        ]
        if wp.ranged:
            if rules.ranged.uses_band_width():
                pen = rules.ranged.range_penalty(2, 1)
                lines.append(
                    f"Range band width: {wp.band_width} sq (−{pen} dmg per band beyond Band 1)"
                )
            elif wp.ranges:
                lines.append(f"Ranges (short/med/long): {' / '.join(str(x) for x in wp.ranges)} sq")
            if spec.strength:
                lines.append(f"Strength req: {spec.strength} (character STR {attrs.STR})")
            band1 = "band 1" if rules.ranged.uses_band_width() else "short"
            pinpoint = "pinpoint_aim" in v.profile.abilities
            d0 = _damage_summary(
                ranged_totals(
                    ranged_shot_dist(wp, 0, attrs.FIN, band1, rules, 0, pinpoint_aim=pinpoint)
                )
            )
            d2 = _damage_summary(
                ranged_totals(
                    ranged_shot_dist(wp, 2, attrs.FIN, band1, rules, 0, pinpoint_aim=pinpoint)
                )
            )
            lines.append(
                f"Band 1 avg: 0 aim {d0['avg']} ({d0['min']}–{d0['max']}) · "
                f"2 aims {d2['avg']} ({d2['min']}–{d2['max']})"
            )
            if pinpoint:
                lines.append(
                    "Pinpoint Aim: up to 1 aim die per shot can also crit (d6 crit table)."
                )
        else:
            lines.append(f"Reach: {wp.reach} square{'s' if wp.reach != 1 else ''}")
            d1 = _damage_summary(dist_attack(wp, 1, rules.crit))
            d2 = _damage_summary(dist_attack(wp, 2, rules.crit))
            lines.append(
                f"1 step: avg {d1['avg']} ({d1['min']}–{d1['max']}), {d1['crit_pct']}% crit"
            )
            lines.append(
                f"2 steps: avg {d2['avg']} ({d2['min']}–{d2['max']}), {d2['crit_pct']}% crit"
            )
            if "heavy_impact" in v.profile.abilities and wp.base >= 3:
                min_s = heavy_impact_min_steps(attrs.STR)
                oa_txt = " (and OAs)" if attrs.STR >= 5 else ""
                lines.append(
                    f"Heavy Impact (STR {attrs.STR}): Piercing 1 at {min_s}+ steps{oa_txt}."
                )
            oa_cap = g.oa_cap
            if oa_cap is None:
                lines.append("OA cap: none (limited only by stamina)")
            elif oa_cap >= wp.base:
                lines.append(
                    f"OA cap: {oa_cap} stam (FIN {attrs.FIN}) — can 1-step OA without a Hold"
                )
            else:
                need = wp.base - oa_cap
                lines.append(
                    f"OA cap: {oa_cap} stam (FIN {attrs.FIN}) — needs ≥{need} Held stamina to OA"
                )
        lines.append(f"Crit range: {_crit_text(wp, rules)}")
        props = sorted(spec.properties)
        if wp.piercing:
            props.append(f"piercing {wp.piercing}")
        if props:
            lines.append("Properties: " + ", ".join(props))
        if wp.thrown is not None and spec.thrown is not None:
            tw = wp.thrown
            pen = rules.ranged.range_penalty(2, 1)
            qt_note = " (includes +1 Quick Throw)" if "quick_throw" in v.profile.abilities else ""
            lines.append(
                f"Thrown (1H ranged): {tw.base} stam/shot · {tw.damage} "
                f"(formula: {spec.thrown.damage})"
            )
            lines.append(
                f"Thrown band width: {tw.band_width} sq{qt_note} "
                f"(−{pen} dmg per band beyond Band 1)"
            )
            pinpoint_t = "pinpoint_aim" in v.profile.abilities
            td0 = _damage_summary(
                ranged_totals(
                    ranged_shot_dist(
                        tw, 0, attrs.FIN, "band 1", rules, 0, pinpoint_aim=pinpoint_t
                    )
                )
            )
            td2 = _damage_summary(
                ranged_totals(
                    ranged_shot_dist(
                        tw, 2, attrs.FIN, "band 1", rules, 0, pinpoint_aim=pinpoint_t
                    )
                )
            )
            lines.append(
                f"Thrown Band 1 avg: 0 aim {td0['avg']} ({td0['min']}–{td0['max']}) · "
                f"2 aims {td2['avg']} ({td2['min']}–{td2['max']})"
            )
            if tw.precise:
                lines.append(
                    "Precise (thrown): FIN counts like aim; "
                    f"aim limit is max(die, FIN {attrs.FIN})."
                )
            lines.append("Throwing leaves that hand empty and counts as shooting for draws.")
        w_potential: list[str] = []
        if not wp.ranged and g.oa_cap is not None:
            w_potential.append("Held stamina on a target adds +N to your OA cap against them")
        for lo in other_loadouts:
            lw = lo.weapon
            if lw is not None:
                md_diff = lo.melee_defense - g.melee_defense
                md_note = f", MD {lo.melee_defense} ({_fmt_signed(md_diff)})" if md_diff else ""
                w_potential.append(
                    f"Backup loadout — {lo.name} ({lw.damage}{md_note}): {_draw_cost_note(lo)}"
                )
            else:
                w_potential.append(f"Backup loadout — {lo.name}: {_draw_cost_note(lo)}")
        tip_out: dict[str, Any] = {
            "title": f"{wp.name.title()} ({'ranged' if wp.ranged else 'melee'})",
            "summary": "Equipped weapon stats and averages.",
            "lines": lines,
        }
        if w_potential:
            tip_out["potential"] = w_potential
        return tip_out

    abilities_info = _ability_details(
        v,
        rules,
        skip_next_recovery=skip_next_recovery,
        opportunist_used=opportunist_used,
        press_wound_used=press_wound_used,
        measured_tempo_used=measured_tempo_used,
        closing_charge_used=closing_charge_used,
        circle_guard_used=circle_guard_used,
        abj_free_esc_used=abj_free_esc_used,
    )
    if rules.off_turn.unified():
        esc_summary = (
            "Each action or dash since your last turn ended adds +1 stamina to your next action."
        )
        esc_lines = [
            f"Current escalation: +{v.trackers.actions_this_turn if v.trackers else 0}",
            "Resets to 0 at the end of your turn (as you recover stamina, before the next "
            "dash phase).",
            "Off-turn dashes, off-turn draws, Second Wind, and Opportunist actions carry into "
            "your next turn.",
        ]
    else:
        esc_summary = "Separate on-turn and off-turn escalation tracks (pre-0.11.0 split mode)."
        esc_lines = [
            f"On-turn actions: +{v.trackers.actions_this_turn if v.trackers else 0} · "
            f"Off-turn actions: +{v.trackers.off_turn_costs if v.trackers else 0}",
            "Both tracks reset at the start of your turn.",
        ]

    # --- Mental Defense & Spellcasting (v0.14.0+) ---
    mental_lines: list[str] = []
    if rules.defenses.mental_defense_base() > 0 or g.mental_defense > 0:
        mental_lines.append(
            f"Base Mental Defense: {rules.defenses.mental_defense_base()} + "
            f"{even_count(attrs.WIL)} (even WIL {attrs.WIL}) = {g.mental_defense}"
        )
        if g.mental_armor > 0:
            m_sources = [
                TREE_ABILITIES[a].name
                for a in ("iron_mind", "clear_mind", "guarded_mind")
                if a in v.profile.abilities
            ]
            mental_lines.append(
                f"Mental Armor: {g.mental_armor}"
                + (f" ({', '.join(m_sources)})" if m_sources else "")
            )
        else:
            mental_lines.append("Mental Armor: 0 (subtracted from unblocked mental force)")
        if g.hold_resilience > 0:
            mental_lines.append(
                f"Hold resilience (odd WIL): up to {g.hold_resilience} HP lost from one attack "
                "does not break holds or sustained spells"
            )
        mental_lines.append(
            "Blocks vs Mental spells use Mental Defense (no HP damage; unblocked force "
            "triggers threshold effects)."
        )
        if rules.crit.allows_mental_crits():
            mental_lines.append(
                "Mental crits (widened by odd CUN, not FIN): each crit die ignores 1 Mental "
                "Armor and adds +1 unblocked force if any gets through."
            )

    explanations: dict[str, dict[str, Any]] = {
        "build": {
            "title": f"{v.id} — {v.profile.build} (Level {v.profile.level})",
            "summary": "Derived character profile and effective attributes.",
            "lines": [
                f"STR {attrs.STR} · AGI {attrs.AGI} · FIN {attrs.FIN} · "
                f"INT {attrs.INT} · WIL {attrs.WIL} · CUN {attrs.CUN}",
                f"Initiative bonus: {_fmt_signed(g.initiative_bonus)}",
                f"OA base cap: {'none' if g.oa_cap is None else f'{g.oa_cap} stam'}",
                *(
                    [
                        f"Mental Defense: {g.mental_defense}"
                        + (f" · Mental Armor: {g.mental_armor}" if g.mental_armor else "")
                    ]
                    if g.mental_defense > 0
                    else []
                ),
                *(
                    [
                        f"Casting hands: {g.casting_free_hands} · "
                        f"Armor spell tax: +{g.spell_armor_tax}/act"
                    ]
                    if v.profile.spells
                    else []
                ),
                "Abilities: " + (", ".join(a["name"] for a in abilities_info) or "none"),
                *(
                    [
                        "Spells: "
                        + ", ".join(
                            COMBAT_SPELLS[sp.id].name
                            for sp in v.profile.spells
                            if sp.id in COMBAT_SPELLS
                        )
                    ]
                    if v.profile.spells
                    else []
                ),
            ],
        },
        "hp": {
            "title": f"Hit Points — {v.hp} / {v.profile.hp_max}",
            "summary": "Health pool; losing HP shrinks Max Stamina 1-for-1.",
            "lines": hp_lines,
        },
        "stamina": {
            "title": f"Stamina — {v.stamina} / {v.max_stamina}",
            "summary": "Shared pool for attacks, dashes, blocks, holds, spells, and OA avoidance.",
            "lines": stam_lines,
        },
        "melee_defense": {
            "title": f"Melee Defense — {g.melee_defense}",
            "summary": "Current defense per block against melee attacks (and point-blank shots).",
            "lines": md_lines,
            "potential": md_potential,
        },
        "ranged_defense": {
            "title": (
                f"Ranged Defense — {g.ranged_defense + prone_rd} "
                f"({g.ranged_defense} + {prone_rd} Prone)"
                if prone_rd
                else f"Ranged Defense — {g.ranged_defense}"
            ),
            "summary": "Current baseline defense per block against ranged shots.",
            "lines": rd_lines,
            "potential": rd_potential,
        },
        **(
            {
                "mental_defense": {
                    "title": (
                        f"Mental Defense — {g.mental_defense}"
                        + (f" · Mental Armor {g.mental_armor}" if g.mental_armor else "")
                    ),
                    "summary": "Defense per block against Mental spells (Compel Step, etc.).",
                    "lines": mental_lines,
                }
            }
            if mental_lines
            else {}
        ),
        "armor": {
            "title": f"Armor — {g.armor} ({g.armor_name})",
            "summary": "Subtracted after blocks on hits that deal damage.",
            "lines": arm_lines,
            "potential": arm_potential,
        },
        "movement": {
            "title": f"Movement — {g.movement} sq/turn",
            "summary": "Free movement per turn; can be split before and after actions.",
            "lines": mov_lines,
            "potential": mov_potential,
        },
        "recovery": {
            "title": f"Recovery — +{v.profile.recovery} stam/turn",
            "summary": "Stamina regained automatically at the end of your turn.",
            "lines": rec_lines,
        },
        "escalation": {
            "title": "Action Escalation",
            "summary": esc_summary,
            "lines": esc_lines,
        },
        "holds": {
            "title": "Held Stamina",
            "summary": "Stamina held on enemies, reach, allies, or active sustained spells.",
            "lines": [
                *(
                    [
                        f"Hold the Line active: {v.reach_hold} stam held across your melee reach "
                        "(applies to every enemy in reach; does not end when an enemy leaves)."
                    ]
                    if v.reach_hold > 0
                    else []
                ),
                *(
                    [
                        f"Hold resilience (odd WIL): up to {g.hold_resilience} HP lost from one "
                        "attack does not break your holds or sustained spells."
                    ]
                    if g.hold_resilience > 0
                    else []
                ),
                *(
                    [
                        f"Sustained spells ({sustain_total} held stam): "
                        + ", ".join(
                            f"{COMBAT_SPELLS[s.spell_id].name} "
                            f"({s.held}/{s.sustain_cost}s)"
                            if s.held != s.sustain_cost
                            else f"{COMBAT_SPELLS[s.spell_id].name} ({s.held}s)"
                            for s in v.sustained
                            if s.spell_id in COMBAT_SPELLS
                        )
                        + (
                            f" (+{v.sustain_surcharge}s multi-sustain)"
                            if v.sustain_surcharge > 0
                            else ""
                        )
                    ]
                    if v.sustained
                    else []
                ),
                "Adds +N to the target's cost to avoid your OA on the first square it leaves.",
                (
                    "Adds +N to your OA stamina cap against that target (you choose how much "
                    "comes from held vs Ready stamina, up to your base OA cap from Ready)."
                    if rules.opportunity.allows_hold_spend_choice()
                    else "Adds +N to your OA stamina cap against that target (spent before "
                    "Ready stamina)."
                ),
                "Unspent held stamina returns to Ready at the end of your next turn.",
                *(
                    [
                        "Shield Wall: you may also hold stamina on allies to lend 1–2 Step-4 "
                        "shield blocks at your own Defense."
                    ]
                    if "shield_wall" in v.profile.abilities
                    else []
                ),
            ],
        },
        "prone": {
            "title": "Prone Condition",
            "summary": "Lying on the ground (Packet 0.13.0+).",
            "lines": [
                f"+{mv_rule.prone_ranged_defense()} Ranged Defense (does not stack with a dive "
                "reaction's +1 RD).",
                f"+{mv_rule.prone_stamina_extra()} stamina on melee attacks, OAs, shots, aims, "
                "and paid blocks.",
                f"Crawling costs {mv_rule.prone_move_multiplier()} movement squares per grid "
                "square.",
                f"Standing up costs {mv_rule.prone_stand_squares()} movement squares "
                "(not doubled).",
            ],
        },
        "skip_recovery": {
            "title": "Skipping Next Recovery",
            "summary": "Second Wind was used; next end-of-turn recovery is skipped.",
            "lines": [
                "You already took your stamina recovery early via Second Wind.",
                "At the end of your turn, you will skip stamina recovery.",
                "Second Wind cannot be used again until that recovery has been skipped.",
            ],
        },
        "off_balance": {
            "title": "Off-Balance",
            "summary": "Made a grazing block against an enemy with Off-Balance (Rogue T2).",
            "lines": [
                "Cannot spend ready (non-held) stamina on opportunity attacks until the end "
                "of the next turn.",
                "Held stamina on a target can still be spent on opportunity attacks as normal.",
            ],
        },
        "sand_in_the_eyes": {
            "title": "Sand in the Eyes",
            "summary": "Hit by Sand in the Eyes (+1 action escalation).",
            "lines": [
                "Already suffered +1 action escalation from Sand in the Eyes since your last "
                "turn ended.",
                "Cannot be affected by Sand in the Eyes again until after your next turn ends.",
            ],
        },
        "rebuke_no_free_move": {
            "title": "Rebuked (No Free Move)",
            "summary": "Cannot use free movement until the end of the next turn.",
            "lines": ["Inflicted by a Mental Defense spell threshold."],
        },
        "bind": {
            "title": (
                f"Bind ({v.bind_score}/12 · "
                + (
                    "Paralyzed"
                    if v.bind_score >= 10
                    else "Restrained"
                    if v.bind_score >= 5
                    else "Slowed"
                )
                + ")"
            ),
            "summary": f"Progressive Bind from {v.bind_caster or 'enemy'} (decays −3/round).",
            "lines": [
                "1–4 Slowed: halve Free Movement (round half up); OAs & holds unaffected.",
                "5–9 Restrained: no Free Movement; +1 stam per action, Melee/Ranged block "
                "(Mental blocks unaffected), and OA step (counts toward OA cap); holds intact.",
                "10–12 Paralyzed: no moves/actions/OAs/holds (active holds end), "
                "auto 0 Melee/Ranged blocks, skips Step-3 recovery (still blocks Mental).",
            ],
        },
    }
    for ab in abilities_info:
        explanations[f"ability:{ab['id']}"] = {
            "title": ab["title"],
            "summary": ab["summary"],
            "lines": ab["lines"],
        }
    for sp_prof in v.profile.spells:
        sp = COMBAT_SPELLS.get(sp_prof.id)
        if sp is None:
            continue
        if sp.uses_aim:
            act_txt = f"{sp.actions} act + Aim"
        elif sp.variable_steps:
            act_txt = "1+ steps"
        else:
            act_txt = f"{sp.actions} act"
        sust_txt = f" · Sustain {sp.sustain}" if sp.sustain else ""
        tax_txt = f" (+{g.spell_armor_tax} armor tax/act)" if g.spell_armor_tax else ""
        crit_lines: list[str] = []
        is_aoe_dmg = (
            sp.aoe_kind in ("3x3", "cone3", "burst1", "line6", "aura2")
            and sp.defense != "mental"
        )
        if sp.dice and (sp.defense != "mental" or rules.crit.allows_mental_crits()):
            if is_aoe_dmg and not rules.crit.allows_aoe_damage_widen():
                crit_lines.append("Crit range (AoE): natural max only (FIN does not widen)")
            else:
                widen_stat = "odd CUN" if sp.defense == "mental" else "odd FIN"
                crit_lines.append(
                    f"Crit range ({widen_stat}): "
                    f"{_dice_crit_text(sp.dice, sp_prof.crit_widen, rules)}"
                )
        extra_lines: list[str] = []
        if sp.teleport_range > 0:
            extra_lines.append(
                f"Teleport up to {sp.teleport_range} visible empty sq "
                "(ignores standard OAs; respects Holds)."
            )
        if sp.free_escalation_once_turn:
            extra_lines.append("+0 escalation once on your turn.")
        if sp.range_wil_full:
            extra_lines.append(
                f"Range: {sp.range_value} + WIL ({g.attributes.WIL}) "
                f"= {sp.range_value + g.attributes.WIL} sq."
            )
        elif sp.range_wil_rider:
            extra_lines.append(
                f"Range: {sp.range_value} + odd WIL ({odd_count(g.attributes.WIL)}) "
                f"= {sp.range_value + odd_count(g.attributes.WIL)} sq."
            )
        if sp.uses_aim:
            dice_expr = " + ".join(f"{d.count}d{d.size}" for d in sp.dice)
            flat_tot = sp.flat + (sp_prof.stat_value if sp.adds_stat else 0)
            lim_txt = f"{dice_expr} + {flat_tot}" if flat_tot else dice_expr
            extra_lines.append(
                f"Uses Aim: {rules.ranged.free_aims()} free 1d{rules.ranged.aim_dice()} aim die, "
                f"optional {rules.ranged.aim_base()}-base aim steps (spell actions), "
                f"aim limit {lim_txt} before crits."
            )
            if "pinpoint_aim" in v.profile.abilities and sp.aoe_kind is None:
                extra_lines.append(
                    "Pinpoint Aim: up to 1 aim die per attack can also crit (d6 crit table)."
                )
        if sp.barrier_hp > 0:
            extra_lines.append(
                f"Barrier: {sp.barrier_hp} HP, Armor {sp.barrier_armor} (crit-immune, full cover)."
            )
        explanations[f"spell:{sp.id}"] = {
            "title": f"{sp.name} ({sp.school.capitalize()})",
            "summary": sp.summary,
            "lines": [
                f"Cost: {act_txt}, {sp.base_per_action} base/act{tax_txt}{sust_txt}",
                f"Hands: {sp.hands}H (have {g.casting_free_hands}) · "
                f"Casting STAT: {sp_prof.stat_name} ({sp_prof.stat_value})",
                f"Defense: {sp.defense.capitalize()} · "
                + ("Provokes OA in melee" if sp.provokes_oa else "Does not provoke OA"),
                *extra_lines,
                *crit_lines,
            ],
        }
    for sus in v.sustained:
        sp = COMBAT_SPELLS.get(sus.spell_id)
        sp_name = sp.name if sp is not None else sus.spell_id
        tgt_txt = ", ".join(sus.targets) if sus.targets else "self / area"
        pip_txt = (
            f"{sus.held}/{sus.sustain_cost} (drained)"
            if sus.held != sus.sustain_cost
            else f"{sus.held}"
        )
        explanations[f"sustain:{sus.id}"] = {
            "title": f"Sustained: {sp_name} ({pip_txt}s)",
            "summary": sp.summary if sp is not None else "Active sustained spell.",
            "lines": [
                f"Held stamina: {pip_txt} · Target(s): {tgt_txt}",
                *(
                    ["Status: SUPPRESSED (ally moved beyond INT-square leash)."]
                    if sus.suppressed
                    else ["Status: Active (may drop for free on your turn or at end of turn)."]
                ),
            ],
        }
    if weapon is not None:
        explanations["weapon"] = _weapon_tip(weapon)
    elif g.unarmed is not None:
        explanations["weapon"] = _weapon_tip(g.unarmed)
    if off is not None:
        explanations["off_hand"] = _weapon_tip(off)
    if shield_spec is not None:
        sh_lines = [
            f"Melee Defense: {_fmt_signed(shield_spec.melee)}"
            + (
                f" (requires STR {shield_spec.melee_strength})"
                if shield_spec.melee_strength
                else ""
            ),
            f"Ranged Defense: {_fmt_signed(shield_spec.ranged)}"
            + (
                f" (requires STR {shield_spec.ranged_strength})"
                if shield_spec.ranged_strength
                else ""
            ),
            "Usable with one-handed Reach-1 weapons.",
        ]
        explanations["shield"] = {
            "title": f"Shield ({shield_spec.name})",
            "summary": "Passive bonus to Melee and/or Ranged Defense.",
            "lines": sh_lines,
        }
    return explanations


def combatant_card(
    v: CombatantView,
    *,
    shock: int | None = None,
    dying: bool = False,
    stabilized: bool = False,
    rules: RuleSet | None = None,
    table: EquipmentTable | None = None,
    skip_next_recovery: bool = False,
    opportunist_used: bool = False,
    press_wound_used: bool = False,
    measured_tempo_used: bool = False,
    closing_charge_used: bool = False,
    circle_guard_used: bool = False,
    abj_free_esc_used: int = 0,
    main_thrown: bool = False,
    off_thrown: bool = False,
) -> dict[str, Any]:
    """Rich combatant view for interactive UIs, extending `wire.view` without breaking
    `Observation` visibility rules."""
    out = wire_view(v)
    g = v.gear
    weapon = g.weapon
    melee_w = primary_melee_weapon(g)
    shown_w = weapon or melee_w
    ranged_pick = ranged_weapon_for(g)
    thrown_wp = ranged_pick[0] if (ranged_pick is not None and ranged_pick[0].is_thrown) else None
    thrown_hand = ranged_pick[1] if thrown_wp is not None and ranged_pick is not None else None
    out.update(
        {
            "build": v.profile.build,
            "level": v.profile.level,
            "recovery": v.profile.recovery,
            "stamina_max_full": v.profile.stamina_max,
            "prone": v.prone,
            "off_balance": v.off_balance,
            "sand_in_the_eyes_hit": v.sand_in_the_eyes_hit,
            "has_free_hand": g.has_free_hand,
            "duelist_active": g.duelist_active,
            "reach_hold": v.reach_hold,
            "skip_next_recovery": skip_next_recovery,
            "dying": dying,
            "stabilized": stabilized,
            "uses_shock": rules.dying.uses_shock() if rules is not None else True,
            "hp_death": (
                -v.profile.hp_max
                if (rules is not None and isinstance(rules.dying, DirectHPDying))
                else -10
            ),
            "incap_threshold": incap_hp_threshold(v.profile.abilities, g.attributes.WIL),
            "loadout": g.name,
            "loadouts": [lo.name for lo in v.profile.loadouts],
            "armor_name": g.armor_name,
            "shield": g.shield,
            "weapon_ranged": bool(weapon.ranged) if weapon is not None else False,
            "weapon_reach": shown_w.reach if shown_w is not None else 0,
            "weapon_base": shown_w.base if shown_w is not None else 0,
            "weapon_damage": str(shown_w.damage) if shown_w is not None else None,
            "weapon_ranges": list(weapon.ranges) if weapon is not None else [],
            "weapon_band_width": weapon.band_width if weapon is not None else 0,
            "thrown_weapon": thrown_wp.name if thrown_wp is not None else None,
            "thrown_hand": thrown_hand,
            "thrown_base": thrown_wp.base if thrown_wp is not None else 0,
            "thrown_damage": str(thrown_wp.damage) if thrown_wp is not None else None,
            "thrown_band_width": thrown_wp.band_width if thrown_wp is not None else 0,
            "thrown_precise": bool(thrown_wp.precise) if thrown_wp is not None else False,
            "main_thrown": main_thrown,
            "off_thrown": off_thrown,
            "initiative_bonus": g.initiative_bonus,
            "oa_cap": g.oa_cap,
            "off_hand": g.off_hand_weapon.name if g.off_hand_weapon is not None else None,
            "has_unarmed": g.unarmed is not None,
            "sustain_total": sum(s.held for s in v.sustained)
            + (v.sustain_surcharge if v.sustained else 0),
            "sustain_surcharge": v.sustain_surcharge,
            "bind_score": v.bind_score,
            "bind_tier": (
                "paralyzed"
                if v.bind_score >= 10
                else "restrained"
                if v.bind_score >= 5
                else "slowed"
                if v.bind_score >= 1
                else None
            ),
            "bind_caster": v.bind_caster,
            "spell_armor_tax": g.spell_armor_tax,
            "casting_free_hands": g.casting_free_hands,
            "spells": [
                {
                    "id": sp.id,
                    "name": sp.name,
                    "school": sp.school,
                    "stat_name": sp.stat_name,
                    "stat_value": sp.stat_value,
                    "band_width": sp.band_width,
                    "hands": COMBAT_SPELLS[sp.id].hands if sp.id in COMBAT_SPELLS else 1,
                    "sustain": COMBAT_SPELLS[sp.id].sustain if sp.id in COMBAT_SPELLS else 0,
                    "timing": COMBAT_SPELLS[sp.id].timing if sp.id in COMBAT_SPELLS else "turn",
                    "precast_mode": precast_mode_for(
                        sp.id,
                        rules.resources.spell_catalog_version() if rules is not None else "v0_14_0",
                    ),
                    "summary": COMBAT_SPELLS[sp.id].summary if sp.id in COMBAT_SPELLS else "",
                }
                for sp in v.profile.spells
            ],
            "utility_spells": [
                {
                    "id": u,
                    "name": UTILITY_SPELLS[u].name if u in UTILITY_SPELLS else u,
                }
                for u in v.profile.utility_spells
            ],
            "sp_attributes": v.profile.sp_attributes.as_dict(),
            "abilities": list(v.profile.abilities),
            "attributes": {
                "STR": g.attributes.STR,
                "AGI": g.attributes.AGI,
                "FIN": g.attributes.FIN,
                "INT": g.attributes.INT,
                "WIL": g.attributes.WIL,
                "CUN": g.attributes.CUN,
            },
        }
    )
    if shock is not None:
        out["shock"] = shock
    if rules is not None:
        ab_details = _ability_details(
            v,
            rules,
            skip_next_recovery=skip_next_recovery,
            opportunist_used=opportunist_used,
            press_wound_used=press_wound_used,
            measured_tempo_used=measured_tempo_used,
            closing_charge_used=closing_charge_used,
            circle_guard_used=circle_guard_used,
            abj_free_esc_used=abj_free_esc_used,
        )
        out["ability_cards"] = [
            {
                "id": a["id"],
                "name": a["name"],
                "kind": a["kind"],
                "active": a["active"],
                "spent": a["spent"],
                "status_note": a["status_note"],
            }
            for a in ab_details
        ]
        out["explanations"] = combatant_explanations(
            v,
            rules,
            table,
            skip_next_recovery=skip_next_recovery,
            opportunist_used=opportunist_used,
            press_wound_used=press_wound_used,
            measured_tempo_used=measured_tempo_used,
            closing_charge_used=closing_charge_used,
            circle_guard_used=circle_guard_used,
            abj_free_esc_used=abj_free_esc_used,
        )
    return out


def preview_combatant_card(
    profile: CombatProfile,
    rules: RuleSet,
    table: EquipmentTable | None = None,
    *,
    loadout_name: str = "",
    cid: str | None = None,
    team: str = "preview",
) -> dict[str, Any]:
    """Build a full-HP, fresh-stamina combatant card + explanations from a derived profile
    (used by the Character Creator live preview without duplicating any combat math)."""
    lo = profile.loadout(loadout_name) if loadout_name else profile.main
    view = CombatantView(
        id=cid or profile.build,
        team=team,
        profile=profile,
        gear=lo,
        hp=profile.hp_max,
        max_stamina=profile.stamina_max,
        stamina=profile.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=None,
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=lo.movement,
        banked=0,
        prone=False,
    )
    return combatant_card(view, rules=rules, table=table)


def block_frontier(req: BlocksRequest, rules: RuleSet) -> list[dict[str, Any]]:
    """Every affordable (perfect, grazing) pair no other pair beats on cost and injury."""
    pricing = Pricing(rules)
    points: list[tuple[Blocks, int, int]] = []
    p = req.free_perfect
    while True:
        try:
            pricing.blocks(
                p,
                0,
                req.stamina,
                req.prior_perfect,
                req.ranged,
                req.flat_perfect,
                req.free_perfect,
                extra=req.block_extra,
            )
        except Unaffordable:
            break
        g = 0
        while True:
            try:
                cost = pricing.blocks(
                    p,
                    g,
                    req.stamina,
                    req.prior_perfect,
                    req.ranged,
                    req.flat_perfect,
                    req.free_perfect,
                    extra=req.block_extra,
                ).total
            except Unaffordable:
                break
            out = resolve(
                req.damage,
                req.crit_dice,
                req.defense,
                req.armor,
                Blocks(p, g),
                rules,
                req.limit,
            )
            points.append((Blocks(p, g), cost, out.injury))
            if out.injury == 0:
                break
            g += 1
        p += 1
    hp = req.observation.me.hp
    is_mental = req.defense_kind == "mental"
    frontier = [
        (b, c, i)
        for b, c, i in points
        if not any(c2 <= c and i2 <= i and (c2, i2) != (c, i) for _, c2, i2 in points)
    ]
    if is_mental:
        rows: list[dict[str, Any]] = []
        for b, cost, unblocked in frontier:
            thr_hit = 0
            eff_text = "Resisted"
            for thr, desc in req.mental_thresholds:
                if unblocked >= thr:
                    thr_hit = thr
                    eff_text = desc
            rows.append(
                {
                    "perfect": b.perfect,
                    "grazing": b.grazing,
                    "cost": cost,
                    "injury": unblocked,
                    "unblocked": unblocked,
                    "threshold": thr_hit,
                    "effect": eff_text,
                    "mental": True,
                    "stamina_after": req.stamina - cost,
                    "hp_after": hp,
                    "down": False,
                }
            )
        return rows
    me = req.observation.me
    min_hp = min_active_hp(
        me.profile.abilities,
        me.gear.attributes.WIL,
        me.profile.level,
        me.profile.hp_max,
        rules,
    )
    return [
        {
            "perfect": b.perfect,
            "grazing": b.grazing,
            "cost": cost,
            "injury": injury,
            "stamina_after": req.stamina - cost,
            "hp_after": hp - injury,
            "down": (hp - injury) < min_hp,
        }
        for b, cost, injury in frontier
    ]


def _threats_hint(obs: Observation, rules: RuleSet) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """(enemy threat_map keyed 'x,y', all_threats keyed combatant_id)."""
    if obs.field is None:
        return {}, {}
    enemy_threats: dict[str, list[str]] = {}
    all_threats: dict[str, list[list[int]]] = {}
    for b in bodies_from(obs):
        cells = sorted(threatened_by(obs.field, rules.grid, b))
        all_threats[b.id] = [[x, y] for x, y in cells]
        if b.team != obs.me.team:
            for x, y in cells:
                enemy_threats.setdefault(f"{x},{y}", []).append(b.id)
    return enemy_threats, all_threats


def _paths_hint(obs: Observation, moves: MoveOptions | None, rules: RuleSet) -> dict[str, Any]:
    if obs.field is None or moves is None or not moves.destinations:
        return {}
    board = Board(obs, rules)
    routes = board.routes(moves, moves.max_squares)
    out: dict[str, list[list[int]]] = {}
    for cell in moves.destinations:
        route = routes.get(cell)
        if route is not None:
            out[f"{cell[0]},{cell[1]}"] = [[x, y] for x, y in route.path]
    return out


def _damage_summary(joint: Joint) -> dict[str, Any]:
    totals = [t for (t, _) in joint]
    return {
        "min": min(totals) if totals else 0,
        "max": max(totals) if totals else 0,
        "avg": round(float(dist_mean(joint)), 1),
        "crit_pct": round(float(p_any_crit(joint)) * 100),
    }


def _attack_quotes_hint(
    obs: Observation,
    targets: tuple[str, ...],
    rules: RuleSet,
    *,
    max_spend: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    weapon = primary_melee_weapon(obs.me.gear)
    trackers = obs.me.trackers
    if not targets or weapon is None or weapon.ranged or trackers is None:
        return {}
    pricing = Pricing(rules)
    prone_extra = (
        rules.movement.prone_stamina_extra()
        if (obs.me.prone and rules.movement.allows_prone())
        else 0
    ) + obs.me.bind_action_extra
    limit = obs.me.stamina if max_spend is None else min(obs.me.stamina, max_spend)
    quotes: list[dict[str, Any]] = []
    while True:
        steps = len(quotes) + 1
        q = pricing.melee_attack(
            weapon.base,
            steps,
            trackers,
            light=weapon.light,
            extra=obs.me.gear.armor_action_extra + prone_extra,
        )
        if q.total > limit:
            break
        dmg = _damage_summary(dist_attack(weapon, steps, rules.crit))
        quotes.append(
            {
                "steps": steps,
                "parts": list(q.parts),
                "total": q.total,
                "damage": dmg,
            }
        )
    return {t: list(quotes) for t in targets}


def _shot_previews_hint(
    obs: Observation,
    shots: tuple[str, ...],
    rules: RuleSet,
    *,
    max_spend: int | None = None,
) -> dict[str, dict[str, Any]]:
    trackers = obs.me.trackers
    picked = ranged_weapon_for(obs.me.gear)
    if (
        not shots
        or picked is None
        or trackers is None
        or obs.field is None
        or obs.me.pos is None
    ):
        return {}
    pricing = Pricing(rules)
    prone_extra = (
        rules.movement.prone_stamina_extra()
        if (obs.me.prone and rules.movement.allows_prone())
        else 0
    ) + obs.me.bind_action_extra
    limit = obs.me.stamina if max_spend is None else min(obs.me.stamina, max_spend)
    weapon, hand_used = picked
    if (
        pricing.ranged_attack(
            weapon.base, 0, trackers, extra=obs.me.gear.armor_action_extra + prone_extra
        ).total
        > limit
    ):
        alt = ranged_weapon_for(obs.me.gear, "off")
        if alt is not None:
            weapon, hand_used = alt
    board = Board(obs, rules)
    finesse = obs.me.gear.attributes.FIN
    aim_base_quotes: list[tuple[int, list[int], int]] = []
    while True:
        aims = len(aim_base_quotes)
        q = pricing.ranged_attack(
            weapon.base,
            aims,
            trackers,
            extra=obs.me.gear.armor_action_extra + prone_extra,
        )
        if q.total > limit:
            break
        aim_base_quotes.append((aims, list(q.parts), q.total))
    out: dict[str, dict[str, Any]] = {}
    for tid in shots:
        tv = obs.view(tid)
        if tv.pos is None:
            continue
        dist = distance(obs.me.pos, tv.pos, rules.grid)
        band = rules.ranged.band(dist, weapon.ranges, weapon.band_width)
        cov = int(board.cover_at(obs.me.pos, tv.pos, (obs.me.id, tid)))
        penalty = rules.ranged.range_penalty(dist, weapon.band_width)
        required = rules.ranged.required_aims(band)
        quotes = []
        pinpoint = "pinpoint_aim" in obs.me.profile.abilities
        for aims, parts, total in aim_base_quotes:
            dmg = (
                _damage_summary(
                    ranged_totals(
                        ranged_shot_dist(
                            weapon, aims, finesse, band, rules, penalty, pinpoint_aim=pinpoint
                        )
                    )
                )
                if aims >= required
                else None
            )
            quotes.append({"aims": aims, "parts": parts, "total": total, "damage": dmg})
        out[tid] = {
            "distance": dist,
            "band": band,
            "cover": cov,
            "required": required,
            "penalty": penalty,
            "quotes": quotes,
            "is_thrown": weapon.is_thrown,
            "weapon_name": weapon.name,
            "hand": hand_used,
            "precise": weapon.precise,
        }
    return out


def _avoid_costs_hint(req: AvoidOA, rules: RuleSet) -> dict[str, Any]:
    pricing = Pricing(rules)
    extras = req.extras or (0,) * len(req.enemies)
    per_enemy: dict[str, dict[str, int]] = {}
    for enemy, cap, extra in zip(req.enemies, req.caps, extras, strict=True):
        base = pricing.avoid_opportunity(
            1, caps=[cap], trackers=req.trackers, on_turn=req.on_turn
        ).total
        total = pricing.avoid_opportunity(
            1,
            caps=[cap],
            trackers=req.trackers,
            on_turn=req.on_turn,
            extras=[extra] if req.extras else None,
        ).total
        per_enemy[enemy] = {"base": base, "held": extra, "total": total}
    all_total = pricing.avoid_opportunity(
        len(req.enemies),
        caps=req.caps,
        trackers=req.trackers,
        on_turn=req.on_turn,
        extras=req.extras if req.extras else None,
    ).total
    return {
        "per_enemy": per_enemy,
        "all_total": all_total,
        "allows_debt": rules.opportunity.allows_debt(),
    }


def _spell_previews_hint(
    obs: Observation,
    spells: tuple[SpellOption, ...],
    rules: RuleSet,
) -> dict[str, dict[str, Any]]:
    """Precomputed 0ms spell metadata, step quotes, and exact AoE geometry from `sim/`."""
    if not spells:
        return {}
    pricing = Pricing(rules)
    trackers = obs.me.trackers or FRESH
    gear = obs.me.gear
    barriers = obs.barrier_cells()
    occupied = frozenset(
        v.pos for v in (obs.me, *obs.others) if v.status == "active" and v.pos is not None
    )
    evoker_spec = "evocation_specialist" in obs.me.profile.abilities
    evoker_int = gear.attributes.INT
    out: dict[str, dict[str, Any]] = {}
    for opt in spells:
        sp = COMBAT_SPELLS.get(opt.spell)
        if sp is None:
            continue
        sprof = obs.me.profile.spell(opt.spell)
        stat_val = sprof.stat_value if sprof is not None else 0
        stat_name = sprof.stat_name if sprof is not None else "INT"
        band_w = sprof.band_width if sprof is not None else sp.range_value

        entry: dict[str, Any] = {
            "spell": sp.id,
            "name": sp.name,
            "school": sp.school,
            "hands": sp.hands,
            "actions": sp.actions,
            "base_per_action": sp.base_per_action,
            "sustain": opt.sustain,
            "sustain_extra_per_target": sp.sustain_extra_per_target,
            "range_kind": sp.range_kind,
            "range_value": band_w if sp.range_kind == "band" else sp.range_value,
            "aoe_kind": sp.aoe_kind,
            "defense": sp.defense,
            "piercing": sp.piercing,
            "variable_steps": sp.variable_steps,
            "uses_aim": sp.uses_aim,
            "max_aims": opt.max_aims,
            "split_rays": sp.split_rays,
            "hits_allies": sp.hits_allies,
            "provokes_oa": sp.provokes_oa,
            "stat_name": stat_name,
            "stat_value": stat_val,
            "summary": sp.summary,
            "evoker_specialist": evoker_spec and sp.hits_allies and sp.aoe_kind is not None,
            "evoker_int": evoker_int,
            "max_steps": opt.max_steps,
            "max_targets": opt.max_targets,
            "teleport_range": sp.teleport_range,
            "free_escalation_once_turn": sp.free_escalation_once_turn,
            "barrier_hp": sp.barrier_hp,
            "barrier_armor": sp.barrier_armor,
            "can_echo": opt.can_echo,
            "echo_cost": 2 if opt.can_echo else 0,
            "echo_range": opt.echo_range,
            "echo_sustain_extra": opt.echo_sustain_extra,
            "echo_targets": list(opt.targets) if opt.can_echo else [],
            "centers": [[cx, cy] for cx, cy in opt.centers] if opt.centers else [],
        }

        abj_waived = (
            max(0, odd_count(gear.attributes.INT) - obs.me.abj_free_esc_used)
            if (sp.school == "abjuration" and "abjuration_specialist" in obs.me.profile.abilities)
            else 0
        )
        # Aim quotes for Aim-based spells (Fire Bolt)
        if sp.uses_aim and sprof is not None:
            free_aims = rules.ranged.free_aims()
            aim_size = rules.ranged.aim_dice()
            dice_expr = " + ".join(f"{d.count}d{d.size}" for d in sp.dice)
            flat_tot = sp.flat + (stat_val if sp.adds_stat else 0)
            base_formula = f"{dice_expr} + {flat_tot}" if flat_tot else dice_expr
            wp = aimed_spell_weapon_profile(sp, sprof)
            aim_quotes: list[dict[str, Any]] = []
            for k in range(0, opt.max_aims + 1):
                try:
                    q = pricing.spell_cast(
                        sp.actions,
                        sp.base_per_action,
                        trackers,
                        obs.me.stamina,
                        armor_shortfall=gear.armor_action_extra + obs.me.bind_action_extra,
                        armor_spell_tax=gear.spell_armor_tax,
                        sustain=opt.sustain,
                        waived_escalation=abj_waived,
                        aims=k,
                    )
                except Unaffordable:
                    break
                pinpoint_sp = (
                    "pinpoint_aim" in obs.me.profile.abilities and sp.aoe_kind is None
                )
                dmg_summary = _damage_summary(
                    ranged_totals(
                        ranged_shot_dist(
                            wp,
                            k,
                            gear.attributes.FIN,
                            "band 1",
                            rules,
                            0,
                            pinpoint_aim=pinpoint_sp,
                        )
                    )
                )
                aim_quotes.append(
                    {
                        "aims": k,
                        "total": q.total,
                        "parts": list(q.parts),
                        "formula": f"{base_formula} + {free_aims + k}d{aim_size} aim",
                        "aim_limit": base_formula,
                        "damage": dmg_summary,
                    }
                )
            entry["formula"] = f"{base_formula} (+{free_aims}d{aim_size} aim)"
            entry["aim_quotes"] = aim_quotes
        # Step quotes for variable-step spells (Acid Bolt)
        elif sp.variable_steps:
            step_quotes: list[dict[str, Any]] = []
            for k in range(1, opt.max_steps + 1):
                try:
                    q = pricing.spell_cast(
                        k,
                        sp.base_per_action,
                        trackers,
                        obs.me.stamina,
                        armor_shortfall=gear.armor_action_extra + obs.me.bind_action_extra,
                        armor_spell_tax=gear.spell_armor_tax,
                        sustain=opt.sustain,
                        waived_escalation=abj_waived,
                    )
                except Unaffordable:
                    break
                dice_expr = (
                    " + ".join(f"{d.count * k}d{d.size}" for d in sp.dice)
                    if sp.dice
                    else ""
                )
                flat_tot = sp.flat * k + (stat_val if sp.adds_stat else 0)
                formula = f"{dice_expr} + {flat_tot}" if flat_tot else dice_expr
                step_quotes.append(
                    {"steps": k, "total": q.total, "parts": list(q.parts), "formula": formula}
                )
            entry["step_quotes"] = step_quotes
        elif sp.dice:
            dice_expr = " + ".join(f"{d.count}d{d.size}" for d in sp.dice)
            flat_tot = sp.flat + (stat_val if sp.adds_stat else 0)
            entry["formula"] = f"{dice_expr} + {flat_tot}" if flat_tot else dice_expr
            if sp.split_rays:
                entry["split_formula"] = (
                    f"{sp.split_rays} rays: 1d6+1 each (+{stat_val} on 1 ray)"
                )

        # Exact sim/ AoE geometry for 0ms canvas hover previews
        if obs.field is not None and obs.me.pos is not None:
            if sp.aoe_kind == "3x3" and opt.centers:
                entry["center_cells"] = {
                    f"{cx},{cy}": [
                        [x, y] for x, y in area_3x3(obs.field, (cx, cy), barriers=barriers)
                    ]
                    for cx, cy in opt.centers
                }
            elif sp.aoe_kind == "cone3" and opt.directions:
                entry["cone_cells"] = {
                    f"{dx},{dy}": [
                        [x, y]
                        for x, y in cone_3(
                            obs.field, obs.me.pos, (dx, dy), rules.grid, barriers=barriers
                        )
                    ]
                    for dx, dy in opt.directions
                }
            elif sp.aoe_kind == "burst1":
                entry["burst_cells"] = [
                    [x, y] for x, y in burst_1(obs.field, obs.me.pos, barriers=barriers)
                ]
            elif sp.aoe_kind == "line6" and opt.line_targets:
                entry["line_cells"] = {
                    f"{tx},{ty}": [
                        [x, y]
                        for x, y in line_6(
                            obs.field, obs.me.pos, (tx, ty), rules.grid, barriers=barriers
                        )
                    ]
                    for tx, ty in opt.line_targets
                }
            elif sp.aoe_kind == "aura2":
                entry["aura_cells"] = [
                    [x, y] for x, y in aura_cells(obs.field, obs.me.pos, 2, rules.grid)
                ]
            elif sp.aoe_kind == "pillar1" and opt.centers:
                entry["pillar_cells"] = [[cx, cy] for cx, cy in opt.centers]
            elif sp.teleport_range > 0 and opt.centers:
                entry["teleport_cells"] = [[cx, cy] for cx, cy in opt.centers]
            elif sp.aoe_kind == "wall3" and opt.wall_valid:
                ox, oy = obs.me.pos
                rv = sp.range_value
                eligible: list[list[int]] = []
                for y in range(max(0, oy - rv), min(obs.field.height, oy + rv + 1)):
                    for x in range(max(0, ox - rv), min(obs.field.width, ox + rv + 1)):
                        c = (x, y)
                        if (
                            obs.field.walkable(c)
                            and c not in occupied
                            and c not in barriers
                            and distance(obs.me.pos, c, rules.grid) <= sp.range_value
                            and cover(obs.field, rules.grid, obs.me.pos, c, barriers=barriers)
                            < Cover.TOTAL
                        ):
                            eligible.append([x, y])
                entry["wall_eligible_cells"] = eligible
        out[sp.id] = entry
    return out


def _barrier_quotes_hint(
    obs: Observation,
    melee_ids: tuple[str, ...],
    ranged_ids: tuple[str, ...],
    rules: RuleSet,
) -> dict[str, dict[str, Any]]:
    """Melee & ranged quotes for Force Wall barriers targetable on this turn."""
    if not melee_ids and not ranged_ids:
        return {}
    trackers = obs.me.trackers
    if trackers is None:
        return {}
    pricing = Pricing(rules)
    bar_by_id = {b.id: b for b in obs.barriers}
    out: dict[str, dict[str, Any]] = {}
    mw = primary_melee_weapon(obs.me.gear)
    rw_info = ranged_weapon_for(obs.me.gear)

    melee_quotes: list[dict[str, Any]] = []
    if melee_ids and mw is not None and not mw.ranged:
        while True:
            steps = len(melee_quotes) + 1
            q = pricing.melee_attack(
                mw.base,
                steps,
                trackers,
                light=mw.light,
                extra=obs.me.gear.armor_action_extra,
            )
            if q.total > obs.me.stamina:
                break
            melee_quotes.append({"steps": steps, "total": q.total, "parts": list(q.parts)})

    ranged_quotes: list[dict[str, Any]] = []
    ranged_hand = ""
    if ranged_ids and rw_info is not None:
        rw, ranged_hand = rw_info
        while True:
            aims = len(ranged_quotes)
            q = pricing.ranged_attack(
                rw.base, aims, trackers, extra=obs.me.gear.armor_action_extra
            )
            if q.total > obs.me.stamina:
                break
            ranged_quotes.append({"aims": aims, "total": q.total, "parts": list(q.parts)})

    for bid in dict.fromkeys([*melee_ids, *ranged_ids]):
        b = bar_by_id.get(bid)
        out[bid] = {
            "id": bid,
            "hp": b.hp if b is not None else 0,
            "hp_max": b.hp_max if b is not None else 24,
            "armor": b.armor if b is not None else 3,
            "caster_id": b.caster_id if b is not None else "",
            "melee": list(melee_quotes) if bid in melee_ids else [],
            "ranged": list(ranged_quotes) if bid in ranged_ids else [],
            "ranged_hand": ranged_hand if bid in ranged_ids else "",
        }
    return out


def decision_hints(req: object, rules: RuleSet) -> dict[str, Any]:
    """Precomputed 0ms client-side hover and UI hints derived strictly from `req` and `rules`."""
    obs = getattr(req, "observation", None)
    if not isinstance(obs, Observation):
        return {}
    hints: dict[str, Any] = {}
    if obs.field is not None:
        threat_map, all_threats = _threats_hint(obs, rules)
        hints["threat_map"] = threat_map
        hints["all_threats"] = all_threats
    if isinstance(req, TurnCommand):
        if req.moves is not None:
            hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
        if req.targets:
            hints["attack_quotes"] = _attack_quotes_hint(obs, req.targets, rules)
        if req.shots:
            hints["shot_previews"] = _shot_previews_hint(obs, req.shots, rules)
        if req.spells:
            hints["spell_previews"] = _spell_previews_hint(obs, req.spells, rules)
        if req.sustained_ids:
            hints["sustained_info"] = {
                s.id: {
                    "id": s.id,
                    "spell_id": s.spell_id,
                    "name": (
                        COMBAT_SPELLS[s.spell_id].name
                        if s.spell_id in COMBAT_SPELLS
                        else s.spell_id
                    ),
                    "cost": s.held,
                    "sustain_cost": s.sustain_cost,
                    "targets": list(s.targets),
                    "suppressed": s.suppressed,
                }
                for s in obs.me.sustained
                if s.id in req.sustained_ids
            }
        if req.barrier_targets or req.ranged_barrier_targets:
            hints["barrier_quotes"] = _barrier_quotes_hint(
                obs, req.barrier_targets, req.ranged_barrier_targets, rules
            )
        if req.help_targets and obs.me.trackers is not None:
            hints["help_cost"] = Pricing(rules).help_dying(
                obs.me.trackers, extra=obs.me.gear.armor_action_extra
            ).total
    elif isinstance(req, OffTurnMove):
        if req.moves is not None:
            hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
        slip_targets_all: list[str] = []
        if req.opportunist_slip is not None:
            hints["opportunist_slip_paths"] = _paths_hint(obs, req.opportunist_slip, rules)
        if req.opportunist_slip_targets:
            by_target: dict[str, list[list[int]]] = {}
            for cell, tgts in sorted(req.opportunist_slip_targets.items()):
                for tid in tgts:
                    by_target.setdefault(tid, []).append([cell[0], cell[1]])
                    if tid not in slip_targets_all:
                        slip_targets_all.append(tid)
            hints["opportunist_slip_by_target"] = by_target
        if req.opportunist_sand_slip_targets:
            sand_by_target: dict[str, list[list[int]]] = {}
            for cell, tgts in sorted(req.opportunist_sand_slip_targets.items()):
                for tid in tgts:
                    sand_by_target.setdefault(tid, []).append([cell[0], cell[1]])
            hints["opportunist_sand_slip_by_target"] = sand_by_target
        shot_slip_targets_all: list[str] = []
        if req.opportunist_shot_slip_targets:
            shot_by_target: dict[str, list[list[int]]] = {}
            for cell, tgts in sorted(req.opportunist_shot_slip_targets.items()):
                for tid in tgts:
                    shot_by_target.setdefault(tid, []).append([cell[0], cell[1]])
                    if tid not in shot_slip_targets_all:
                        shot_slip_targets_all.append(tid)
            hints["opportunist_shot_slip_by_target"] = shot_by_target
        all_melee_targets = tuple(dict.fromkeys([*req.targets, *slip_targets_all]))
        if all_melee_targets:
            hints["attack_quotes"] = _attack_quotes_hint(
                obs, all_melee_targets, rules, max_spend=req.opportunist_budget
            )
        if req.spells:
            hints["spell_previews"] = _spell_previews_hint(obs, req.spells, rules)
        all_shot_targets = tuple(dict.fromkeys([*req.shots, *shot_slip_targets_all]))
        if all_shot_targets:
            hints["shot_previews"] = _shot_previews_hint(
                obs, all_shot_targets, rules, max_spend=req.opportunist_budget
            )
    elif isinstance(req, HoldRequest):
        hints["ally_targets"] = [t for t in req.targets if obs.view(t).team == obs.me.team]
        hints["enemy_targets"] = [t for t in req.targets if obs.view(t).team != obs.me.team]
    elif isinstance(req, DiveRequest):
        hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
    elif isinstance(req, Commitment):
        weapon = primary_melee_weapon(obs.me.gear)
        if weapon is not None and not weapon.ranged:
            hints["weapon_formula"] = str(weapon.damage)
            hints["step_damage"] = [
                _damage_summary(dist_attack(weapon, k, rules.crit))
                for k in range(1, len(req.quotes) + 1)
            ]
    elif isinstance(req, AimRequest):
        picked = ranged_weapon_for(obs.me.gear, req.hand)
        weapon = picked[0] if picked is not None else None
        if weapon is not None and weapon.ranged:
            hints["weapon_formula"] = str(weapon.damage)
            hints["is_thrown"] = weapon.is_thrown
            hints["weapon_name"] = weapon.name
            hints["precise"] = weapon.precise
            fin = obs.me.gear.attributes.FIN
            pinpoint = "pinpoint_aim" in obs.me.profile.abilities
            max_k = max(len(req.quotes), len(req.steady_aim_quotes))
            hints["aim_damage"] = [
                (
                    _damage_summary(
                        ranged_totals(
                            ranged_shot_dist(
                                weapon,
                                k,
                                fin,
                                req.band,
                                rules,
                                req.penalty,
                                pinpoint_aim=pinpoint,
                            )
                        )
                    )
                    if k >= req.required
                    else None
                )
                for k in range(max_k)
            ]
    elif isinstance(req, TakeOA):
        oa_dmg: dict[str, list[dict[str, Any]]] = {}
        gear = obs.me.gear
        weapons_by_slot = {
            "main": gear.weapon,
            "off_hand": gear.off_hand_weapon,
            "unarmed": gear.unarmed,
        }
        for opt in req.options:
            w = weapons_by_slot.get(opt.weapon)
            if w is not None:
                oa_dmg[opt.weapon] = [
                    _damage_summary(dist_attack(w, k, rules.crit))
                    for k in range(1, len(opt.quotes) + 1)
                ]
        hints["oa_damage"] = oa_dmg
    elif isinstance(req, BlocksRequest):
        hints["block_frontier"] = block_frontier(req, rules)
        if req.defense_kind == "mental":
            hints["mental"] = True
            hints["spell_name"] = (
                COMBAT_SPELLS[req.spell].name
                if req.spell and req.spell in COMBAT_SPELLS
                else (req.spell or "Mental Spell")
            )
    elif isinstance(req, AvoidOA):
        hints["avoid_costs"] = _avoid_costs_hint(req, rules)
        if req.hold_only:
            hints["hold_only"] = True
    elif isinstance(req, SustainKeepRequest):
        hints["sustained_info"] = [
            {
                "id": s.id,
                "spell_id": s.spell_id,
                "name": (
                    COMBAT_SPELLS[s.spell_id].name if s.spell_id in COMBAT_SPELLS else s.spell_id
                ),
                "cost": s.sustain_cost,
                "targets": list(s.targets),
                "suppressed": s.suppressed,
            }
            for s in req.sustained
        ]
    elif isinstance(req, UnshakenRequest):
        hints["sustained_info"] = {
            s.id: {
                "id": s.id,
                "spell_id": s.spell_id,
                "name": (
                    COMBAT_SPELLS[s.spell_id].name if s.spell_id in COMBAT_SPELLS else s.spell_id
                ),
                "cost": s.sustain_cost,
                "targets": list(s.targets),
            }
            for s in req.sustained
        }
    elif isinstance(req, AbilityRequest):
        sp_id = req.facts.get("spell")
        if isinstance(sp_id, str) and sp_id in COMBAT_SPELLS:
            hints["spell_name"] = COMBAT_SPELLS[sp_id].name
    return hints


def full_request(req: object, rules: RuleSet) -> dict[str, Any]:
    """Wire request enriched with precomputed 0ms client hints."""
    return {**wire_request(req), "hints": decision_hints(req, rules)}


# --- structured answers ------------------------------------------------------------------


def encode_answer(kind: str, answer: object) -> dict[str, Any]:
    """Serialize any typed engine answer to a structured JSON dictionary."""
    if kind in ("turn", "off_turn", "react"):
        if isinstance(answer, Attack):
            out_atk: dict[str, Any] = {"action": "attack", "target": answer.target}
            if answer.slip_path:
                out_atk["slip_path"] = [[x, y] for x, y in answer.slip_path]
            return out_atk
        if isinstance(answer, Shoot):
            out_sh: dict[str, Any] = {"action": "shoot", "target": answer.target}
            if answer.hand:
                out_sh["hand"] = answer.hand
            if answer.slip_path:
                out_sh["slip_path"] = [[x, y] for x, y in answer.slip_path]
            return out_sh
        if isinstance(answer, SandInTheEyes):
            out_sand: dict[str, Any] = {"action": "sand", "target": answer.target}
            if answer.slip_path:
                out_sand["slip_path"] = [[x, y] for x, y in answer.slip_path]
            return out_sand
        if isinstance(answer, CastSpell):
            out_sp: dict[str, Any] = {"action": "cast_spell", "spell": answer.spell}
            if answer.targets:
                out_sp["targets"] = list(answer.targets)
            if answer.center is not None:
                out_sp["center"] = [answer.center[0], answer.center[1]]
            if answer.direction is not None:
                out_sp["direction"] = [answer.direction[0], answer.direction[1]]
            if answer.line_target is not None:
                out_sp["line_target"] = [answer.line_target[0], answer.line_target[1]]
            if answer.wall_cells:
                out_sp["wall_cells"] = [[x, y] for x, y in answer.wall_cells]
            if answer.steps != 1:
                out_sp["steps"] = answer.steps
            if answer.aims != 0:
                out_sp["aims"] = answer.aims
            if answer.split_targets:
                out_sp["split_targets"] = list(answer.split_targets)
            if answer.stat_ray != 0:
                out_sp["stat_ray"] = answer.stat_ray
            if answer.evoker_protect:
                out_sp["evoker_protect"] = list(answer.evoker_protect)
            if answer.echo_target is not None:
                out_sp["echo_target"] = answer.echo_target
            return out_sp
        if isinstance(answer, DropSustain):
            return {"action": "drop_sustain", "sustain_id": answer.sustain_id}
        if isinstance(answer, AttackBarrier):
            out_ab: dict[str, Any] = {
                "action": "attack_barrier",
                "barrier_id": answer.barrier_id,
                "steps": answer.steps,
                "ranged": answer.ranged,
                "aims": answer.aims,
            }
            if answer.hand:
                out_ab["hand"] = answer.hand
            return out_ab
        if isinstance(answer, ShiftHold):
            return {
                "action": "shift_hold",
                "source": answer.source,
                "transfers": {str(k): int(v) for k, v in answer.transfers.items() if v},
            }
        if isinstance(answer, Move):
            out_mv: dict[str, Any] = {"action": "move", "path": [[x, y] for x, y in answer.path]}
            if answer.drop_prone:
                out_mv["drop_prone"] = True
            return out_mv
        if isinstance(answer, DropProne):
            return {"action": "drop_prone"}
        if isinstance(answer, StandUp):
            return {"action": "stand_up"}
        if isinstance(answer, Draw):
            return {"action": "draw", "loadout": answer.loadout}
        if isinstance(answer, UseAbility):
            return {"action": "ability", "name": answer.name}
        if isinstance(answer, HelpDying):
            return {"action": "help", "target": answer.target}
        if isinstance(answer, Holds):
            out_oh: dict[str, Any] = {
                "action": "hold",
                "tokens": {str(k): int(v) for k, v in answer.tokens.items() if v},
            }
            if answer.reach > 0:
                out_oh["reach"] = answer.reach
            return out_oh
        if isinstance(answer, Flee):
            return {"action": "flee"}
        if isinstance(answer, Surrender):
            return {"action": "surrender"}
        if isinstance(answer, EndTurn):
            return {"action": "end"}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "steps":
        if isinstance(answer, CommitChoice):
            out_c: dict[str, Any] = {"steps": answer.steps}
            if answer.sweep_cells:
                out_c["sweep_cells"] = [[x, y] for x, y in answer.sweep_cells]
            return out_c
        if isinstance(answer, int) and not isinstance(answer, bool):
            return {"steps": answer}
    elif kind == "aim":
        if isinstance(answer, AimChoice):
            out_a: dict[str, Any] = {"aims": answer.aims}
            if answer.use_hold:
                out_a["use_hold"] = True
            return out_a
        if isinstance(answer, int) and not isinstance(answer, bool):
            return {"aims": answer}
    elif kind == "blocks" and isinstance(answer, Blocks):
        return {"perfect": answer.perfect, "grazing": answer.grazing}
    elif kind == "holds" and isinstance(answer, Holds):
        out_h: dict[str, Any] = {
            "tokens": {str(k): int(v) for k, v in answer.tokens.items() if v}
        }
        if answer.reach > 0:
            out_h["reach"] = answer.reach
        return out_h
    elif kind == "avoid" and isinstance(answer, Avoid):
        out_av: dict[str, Any] = {"enemies": list(answer.enemies)}
        if answer.hp_pay > 0:
            out_av["hp_pay"] = answer.hp_pay
        return out_av
    elif kind == "take_oa" and isinstance(answer, OATake):
        out_oa: dict[str, Any] = {"weapon": answer.weapon, "steps": answer.steps}
        if answer.use_held is not None:
            out_oa["use_held"] = answer.use_held
        return out_oa
    elif kind == "react_draw":
        if isinstance(answer, Draw):
            return {"action": "draw", "loadout": answer.loadout}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "ability":
        if isinstance(answer, UseAbility):
            return {"action": "use", "name": answer.name}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "force_move":
        if isinstance(answer, ForceMove):
            return {"action": "force_move", "dest": [answer.dest[0], answer.dest[1]]}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "sustain_keep" and isinstance(answer, SustainKeep):
        return {"drop": list(answer.drop)}
    elif kind == "unshaken" and isinstance(answer, UnshakenKeep):
        out_u: dict[str, Any] = {
            "holds": {str(k): int(v) for k, v in answer.holds.items() if v},
            "reach": answer.reach,
            "sustains": list(answer.sustains),
        }
        return out_u
    raise RulesError(f"cannot encode {answer!r} for decision kind {kind!r}")


def _int(val: object, label: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise RulesError(f"{label} must be an integer, not {val!r}")
    return val


def _str(val: object, label: str) -> str:
    if not isinstance(val, str) or not val:
        raise RulesError(f"{label} must be a non-empty string, not {val!r}")
    return val


def _cell(val: object, label: str) -> Cell:
    if isinstance(val, list | tuple) and len(val) == 2:
        return (_int(val[0], f"{label}[0]"), _int(val[1], f"{label}[1]"))
    raise RulesError(f"{label} must be [x, y], not {val!r}")


def _decode_move(
    obs: Observation,
    moves: MoveOptions | None,
    payload: Mapping[str, Any],
    rules: RuleSet,
) -> Move:
    if moves is None:
        raise RulesError("movement is not available right now")
    drop_prone = bool(payload.get("drop_prone", False))
    if "path" in payload and payload["path"] is not None:
        raw = payload["path"]
        if not isinstance(raw, list) or not raw:
            raise RulesError("move path must be a non-empty list of [x, y] squares")
        return Move(tuple(_cell(c, "path") for c in raw), drop_prone=drop_prone)
    if "dest" in payload and payload["dest"] is not None:
        dest = _cell(payload["dest"], "dest")
        if dest not in moves.destinations:
            raise RulesError(f"cannot reach square {dest}")
        route = Board(obs, rules).route(moves, [dest], moves.max_squares)
        if route is None:
            raise RulesError(f"no legal path to {dest}")
        return Move(route.path, drop_prone=drop_prone)
    raise RulesError("move answer needs either 'path' or 'dest'")


def _decode_slip_path(
    req: OffTurnMove, payload: Mapping[str, Any], rules: RuleSet
) -> tuple[Cell, ...]:
    if "slip_path" in payload and payload["slip_path"] is not None:
        raw_sp = payload["slip_path"]
        if not isinstance(raw_sp, list) or not raw_sp:
            raise RulesError("slip_path must be a non-empty list of [x, y] squares")
        return tuple(_cell(c, "slip_path") for c in raw_sp)
    if "slip_dest" in payload and payload["slip_dest"] is not None:
        if req.opportunist_slip is None:
            raise RulesError("opportunist slip is not available right now")
        dest = _cell(payload["slip_dest"], "slip_dest")
        if dest not in req.opportunist_slip.destinations:
            raise RulesError(f"cannot slip to square {dest}")
        route = Board(req.observation, rules).route(
            req.opportunist_slip, [dest], req.opportunist_slip.max_squares
        )
        if route is None:
            raise RulesError(f"no legal slip path to {dest}")
        return route.path
    return ()


def decode_answer(req: object, payload: Mapping[str, Any], rules: RuleSet) -> Any:
    """Decode a structured JSON answer into the typed object expected by `Broker`."""
    if not isinstance(payload, Mapping):
        raise RulesError(f"answer payload must be an object, not {type(payload).__name__}")
    if isinstance(req, TurnCommand):
        action = _str(payload.get("action"), "action")
        if action == "attack":
            return Attack(_str(payload.get("target"), "target"))
        if action == "shoot":
            return Shoot(_str(payload.get("target"), "target"), hand=str(payload.get("hand") or ""))
        if action == "sand":
            return SandInTheEyes(_str(payload.get("target"), "target"))
        if action == "cast_spell":
            spell_id = _str(payload.get("spell"), "spell")
            raw_tgts = payload.get("targets") or []
            if not isinstance(raw_tgts, list):
                raise RulesError("cast_spell 'targets' must be a list")
            targets = tuple(str(t) for t in raw_tgts)
            center = (
                _cell(payload["center"], "center")
                if payload.get("center") is not None
                else None
            )
            direction = (
                _cell(payload["direction"], "direction")
                if payload.get("direction") is not None
                else None
            )
            line_target = (
                _cell(payload["line_target"], "line_target")
                if payload.get("line_target") is not None
                else None
            )
            raw_wall = payload.get("wall_cells") or []
            if not isinstance(raw_wall, list):
                raise RulesError("cast_spell 'wall_cells' must be a list of [x, y] squares")
            wall_cells = tuple(_cell(c, "wall_cells") for c in raw_wall)
            steps = _int(payload.get("steps", 1), "steps")
            aims = _int(payload.get("aims", 0), "aims")
            raw_split = payload.get("split_targets") or []
            if not isinstance(raw_split, list):
                raise RulesError("cast_spell 'split_targets' must be a list")
            split_targets = tuple(str(t) for t in raw_split)
            stat_ray = _int(payload.get("stat_ray", 0), "stat_ray")
            raw_prot = payload.get("evoker_protect") or []
            if not isinstance(raw_prot, list):
                raise RulesError("cast_spell 'evoker_protect' must be a list")
            evoker_protect = tuple(str(t) for t in raw_prot)
            echo_target = (
                _str(payload["echo_target"], "echo_target")
                if payload.get("echo_target") is not None
                else None
            )
            return CastSpell(
                spell=spell_id,
                targets=targets,
                center=center,
                direction=direction,
                line_target=line_target,
                wall_cells=wall_cells,
                steps=steps,
                aims=aims,
                split_targets=split_targets,
                stat_ray=stat_ray,
                evoker_protect=evoker_protect,
                echo_target=echo_target,
            )
        if action == "drop_sustain":
            return DropSustain(_str(payload.get("sustain_id"), "sustain_id"))
        if action == "attack_barrier":
            return AttackBarrier(
                barrier_id=_str(payload.get("barrier_id"), "barrier_id"),
                steps=_int(payload.get("steps", 1), "steps"),
                ranged=bool(payload.get("ranged", False)),
                aims=_int(payload.get("aims", 0), "aims"),
                hand=str(payload.get("hand") or ""),
            )
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "drop_prone":
            return DropProne()
        if action == "stand_up":
            return StandUp()
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "ability":
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "help":
            return HelpDying(_str(payload.get("target"), "target"))
        if action == "flee":
            return Flee()
        if action == "surrender":
            return Surrender()
        if action == "end":
            return EndTurn()
        raise RulesError(f"unknown turn action {action!r}")

    if isinstance(req, Commitment):
        steps = _int(payload.get("steps"), "steps")
        raw_sweep = payload.get("sweep_cells")
        if raw_sweep:
            if not isinstance(raw_sweep, list):
                raise RulesError("sweep_cells must be a list of [x, y] squares")
            cells = tuple(_cell(c, "sweep_cells") for c in raw_sweep)
            return CommitChoice(steps, cells)
        return steps

    if isinstance(req, AimRequest):
        aims = _int(payload.get("aims"), "aims")
        use_hold = bool(payload.get("use_hold", False))
        return AimChoice(aims, use_hold=True) if use_hold else aims

    if isinstance(req, BlocksRequest):
        return Blocks(
            _int(payload.get("perfect"), "perfect"),
            _int(payload.get("grazing"), "grazing"),
        )

    if isinstance(req, OffTurnMove):
        action = _str(payload.get("action"), "action")
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "drop_prone":
            return DropProne()
        if action == "stand_up":
            return StandUp()
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "ability":
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "attack":
            target_id = _str(payload.get("target"), "target")
            return Attack(target_id, slip_path=_decode_slip_path(req, payload, rules))
        if action == "shoot":
            target_id = _str(payload.get("target"), "target")
            return Shoot(
                target_id,
                hand=str(payload.get("hand") or ""),
                slip_path=_decode_slip_path(req, payload, rules),
            )
        if action == "sand":
            target_id = _str(payload.get("target"), "target")
            return SandInTheEyes(target_id, slip_path=_decode_slip_path(req, payload, rules))
        if action == "cast_spell":
            spell_id = _str(payload.get("spell"), "spell")
            raw_tgts = payload.get("targets") or []
            if not isinstance(raw_tgts, list):
                raise RulesError("cast_spell 'targets' must be a list")
            targets = tuple(str(t) for t in raw_tgts)
            center = (
                _cell(payload["center"], "center")
                if payload.get("center") is not None
                else None
            )
            return CastSpell(spell=spell_id, targets=targets, center=center)
        if action == "shift_hold":
            source = _str(payload.get("source"), "source")
            raw_tr = payload.get("transfers", {})
            if not isinstance(raw_tr, Mapping):
                raise RulesError("shift_hold 'transfers' must be a map of enemy id -> integer")
            transfers = {str(k): _int(v, f"transfers[{k!r}]") for k, v in raw_tr.items()}
            return ShiftHold(source, {k: v for k, v in transfers.items() if v != 0})
        if action in ("hold", "holds"):
            raw_tok = payload.get("tokens", {})
            if not isinstance(raw_tok, Mapping):
                raise RulesError("holds 'tokens' must be a map of enemy id -> integer")
            tokens = {str(k): _int(v, f"tokens[{k!r}]") for k, v in raw_tok.items()}
            reach = _int(payload.get("reach", 0), "reach") if "reach" in payload else 0
            return Holds({k: v for k, v in tokens.items() if v != 0}, reach=reach)
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown off-turn action {action!r}")

    if isinstance(req, HoldRequest):
        reach = _int(payload.get("reach", 0), "reach")
        raw = payload.get("tokens", {})
        if not isinstance(raw, Mapping):
            raise RulesError("holds 'tokens' must be a map of enemy id -> integer")
        tokens = {str(k): _int(v, f"tokens[{k!r}]") for k, v in raw.items()}
        return Holds({k: v for k, v in tokens.items() if v != 0}, reach=reach)

    if isinstance(req, AvoidOA):
        raw = payload.get("enemies", [])
        if not isinstance(raw, list):
            raise RulesError("avoid 'enemies' must be a list of enemy ids")
        chosen = {str(e) for e in raw}
        # Normalize to request order while still catching invalid ids via Broker.
        unknown = [str(e) for e in raw if str(e) not in req.enemies]
        ordered = tuple(e for e in req.enemies if e in chosen) + tuple(unknown)
        hp_pay = _int(payload.get("hp_pay", 0), "hp_pay")
        return Avoid(ordered, hp_pay=hp_pay)

    if isinstance(req, TakeOA):
        steps = _int(payload.get("steps", 0), "steps")
        if steps == 0:
            return OATake()
        default_weapon = req.options[0].weapon if req.options else "main"
        weapon = str(payload.get("weapon") or default_weapon)
        raw_held = payload.get("use_held")
        use_held = _int(raw_held, "use_held") if raw_held is not None else None
        return OATake(weapon, steps, use_held=use_held)

    if isinstance(req, DiveRequest):
        action = _str(payload.get("action"), "action")
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "drop_prone":
            return DropProne()
        if action == "stand_up":
            return StandUp()
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown react action {action!r}")

    if isinstance(req, ReactDrawRequest):
        action = _str(payload.get("action"), "action")
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown react_draw action {action!r}")

    if isinstance(req, AbilityRequest):
        action = _str(payload.get("action"), "action")
        if action in ("use", "ability"):
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown ability action {action!r}")

    if isinstance(req, ForcedMoveRequest):
        action = _str(payload.get("action"), "action")
        if action == "force_move":
            return ForceMove(_cell(payload.get("dest"), "dest"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown force_move action {action!r}")

    if isinstance(req, SustainKeepRequest):
        raw_drop = payload.get("drop", [])
        if not isinstance(raw_drop, list):
            raise RulesError("sustain_keep 'drop' must be a list of sustain ids")
        return SustainKeep(tuple(str(s) for s in raw_drop))

    if isinstance(req, UnshakenRequest):
        raw_holds = payload.get("holds", {})
        if not isinstance(raw_holds, Mapping):
            raise RulesError("unshaken 'holds' must be a map of target id -> integer")
        holds = {str(k): _int(v, f"holds[{k!r}]") for k, v in raw_holds.items()}
        reach = _int(payload.get("reach", 0), "reach")
        raw_sus = payload.get("sustains", [])
        if not isinstance(raw_sus, list):
            raise RulesError("unshaken 'sustains' must be a list of sustain ids")
        return UnshakenKeep(
            holds={k: v for k, v in holds.items() if v > 0},
            reach=reach,
            sustains=tuple(str(s) for s in raw_sus),
        )

    raise RulesError(f"unsupported request type {type(req).__name__}")


def _scaled_melee_roll_expr(weapon: WeaponProfile, steps: int) -> tuple[str, int, str]:
    """Return `(dice_expr, flat_total, full_expr)` for a `steps`-step melee attack."""
    dice_parts = [f"{d.count * steps}d{d.size}" for d in weapon.damage.dice]
    dice_expr = " + ".join(dice_parts) if dice_parts else "0"
    flat_total = weapon.damage.flat * steps
    if not dice_parts:
        return "0", flat_total, str(flat_total)
    if flat_total > 0:
        return dice_expr, flat_total, f"{dice_expr} + {flat_total}"
    if flat_total < 0:
        return dice_expr, flat_total, f"{dice_expr} - {abs(flat_total)}"
    return dice_expr, 0, dice_expr


def _ranged_attack_table(
    wp: WeaponProfile,
    slot: str,
    lo: LoadoutProfile,
    rules: RuleSet,
    pricing: Pricing,
    *,
    is_thrown: bool,
) -> dict[str, Any]:
    """Precomputed Escalation-0 ranged/thrown aim table and range bands for a Tabletop sheet."""
    attrs = lo.attributes
    aim_sz = rules.ranged.aim_dice()
    free_aim = rules.ranged.free_aims()
    dice_sides = [d.size for d in wp.damage.dice for _ in range(d.count)]
    aims_rows: list[dict[str, Any]] = []
    for a in range(5):
        q = pricing.ranged_attack(wp.base, a, FRESH, extra=lo.armor_action_extra)
        total_aim = free_aim + a
        aim_str = f" + {total_aim}d{aim_sz}" if total_aim > 0 else ""
        roll_expr = f"{wp.damage}{aim_str}"
        aims_rows.append(
            {
                "aims": a,
                "total_aim_dice": total_aim,
                "roll_expr": roll_expr,
                "step_cost": q.parts[-1] if q.parts else q.total,
                "total_cost": q.total,
            }
        )
    bands: list[dict[str, Any]] = []
    if is_thrown or rules.ranged.uses_band_width():
        bw = wp.band_width
        pen_step = rules.ranged.range_penalty(2, 1) if bw > 0 else 0
        if bw > 0:
            for k in range(1, 6):
                lo_sq = (k - 1) * bw + 1
                hi_sq = k * bw
                bands.append(
                    {
                        "band": f"Band {k}",
                        "range": f"{lo_sq}–{hi_sq} sq",
                        "penalty": -(k - 1) * pen_step,
                    }
                )
    else:
        names = ("Short", "Medium", "Long")
        prev_r = 0
        for name, rmax in zip(names, wp.ranges, strict=False):
            bands.append(
                {
                    "band": name,
                    "range": f"{prev_r + 1}–{rmax} sq",
                    "penalty": 0,
                }
            )
            prev_r = rmax
    return {
        "slot": slot,
        "name": wp.name,
        "is_thrown": is_thrown,
        "base_cost": wp.base,
        "effective_base": wp.base + lo.armor_action_extra,
        "damage_expr": str(wp.damage),
        "dice_sides": dice_sides,
        "aim_die_size": aim_sz,
        "free_aim_dice": free_aim,
        "precise": wp.precise,
        "precise_min": attrs.FIN if wp.precise else None,
        "crit_range": _crit_text(wp, rules),
        "piercing": wp.piercing,
        "band_width": wp.band_width,
        "bands": bands,
        "aims": aims_rows,
    }


def _melee_attack_table(
    wp: WeaponProfile,
    slot: str,
    lo: LoadoutProfile,
    rules: RuleSet,
    pricing: Pricing,
) -> dict[str, Any]:
    """Precomputed Escalation-0 melee step table and OA costs for a Tabletop sheet."""
    attrs = lo.attributes
    dice_sides = [d.size for d in wp.damage.dice for _ in range(d.count)]
    step_rows: list[dict[str, Any]] = []
    for k in range(1, 6):
        q = pricing.melee_attack(
            wp.base, k, FRESH, light=wp.light, extra=lo.armor_action_extra
        )
        dice_expr, flat_total, roll_expr = _scaled_melee_roll_expr(wp, k)
        step_rows.append(
            {
                "steps": k,
                "dice_expr": dice_expr,
                "flat_total": flat_total,
                "roll_expr": roll_expr,
                "step_cost": q.parts[-1] if q.parts else q.total,
                "total_cost": q.total,
            }
        )
    held_only = bool(
        slot == "unarmed"
        and rules.defenses.unarmed_oa_needs_hold()
        and not lo.unarmed_oa_free
    )
    oa_cap = (
        lo.unarmed_oa_cap
        if (slot == "unarmed" and lo.unarmed_oa_cap is not None)
        else pricing.oa_cap(attrs.FIN, wp.base)
    )
    oa_steps: list[dict[str, Any]] = []
    for k in range(1, 4):
        oq = pricing.opportunity_attack(wp.base, k, FRESH, cap=None, extra=0)
        oa_steps.append(
            {
                "steps": k,
                "step_cost": oq.parts[-1] if oq.parts else oq.total,
                "total_cost": oq.total,
            }
        )
    return {
        "slot": slot,
        "name": wp.name,
        "grip": wp.grip,
        "base_cost": wp.base,
        "effective_base": wp.base + lo.armor_action_extra,
        "reach": wp.reach,
        "crit_range": _crit_text(wp, rules),
        "piercing": wp.piercing,
        "light": wp.light,
        "quick_draw": wp.quick_draw,
        "single_roll_expr": str(wp.damage),
        "dice_sides": dice_sides,
        "flat_per_step": wp.damage.flat,
        "steps": step_rows,
        "oa": {
            "cap": 0 if held_only else oa_cap,
            "held_only": held_only,
            "steps": oa_steps,
        },
    }


def tabletop_sheet(
    profile: CombatProfile,
    rules: RuleSet,
    table: EquipmentTable | None = None,
) -> dict[str, Any]:
    """Build a prefilled printed-style Character Sheet reference from `sim/` for Tabletop Sandbox.

    Every cost, defense block amount, attack modifier, crit range, range band, and quick action
    is computed directly from `derive()`, `Pricing`, and `RuleSet` at Escalation 0 so JS never
    duplicates combat formulas while players still run all arithmetic manually at the table.
    """
    pricing = Pricing(rules)
    main = profile.main
    attrs = main.attributes
    prone_extra = (
        rules.movement.prone_stamina_extra() if rules.movement.allows_prone() else 0
    )
    uses_shock = rules.dying.uses_shock()
    lvl_bonus = round_half_up(Fraction(profile.level, 5))
    stam_base = rules.resources.max_stamina(0, 0)
    stam_formula = (
        f"{stam_base} + max(0, HP) + {lvl_bonus}"
        if lvl_bonus
        else f"{stam_base} + max(0, HP)"
    )

    dummy_view = CombatantView(
        id=profile.build,
        team="tabletop",
        profile=profile,
        gear=main,
        hp=profile.hp_max,
        max_stamina=profile.stamina_max,
        stamina=profile.start_stamina,
        stamina_exact=True,
        status="active",
        trackers=FRESH,
        pos=None,
        holds={},
        reach_hold=0,
        parked=0,
        free_move_left=main.movement,
        banked=0,
        prone=False,
    )
    abilities = _ability_details(dummy_view, rules)

    loadouts_out: dict[str, dict[str, Any]] = {}
    for lo in profile.loadouts:
        perfect_rows: list[dict[str, Any]] = []
        for n in range(1, 9):
            q_norm = pricing.blocks(n, 0, extra=0)
            q_prone = pricing.blocks(n, 0, extra=prone_extra) if prone_extra else q_norm
            perfect_rows.append(
                {
                    "n": n,
                    "step_cost": q_norm.parts[-1] if q_norm.parts else q_norm.total,
                    "total_cost": q_norm.total,
                    "prone_total_cost": q_prone.total,
                    "melee_blocked": n * lo.melee_defense,
                    "ranged_blocked": n * lo.ranged_defense,
                    "mental_blocked": n * lo.mental_defense,
                }
            )
        poised_cost = (
            rules.resources.poised_guard_block_cost(lo.armor, lo.shield is not None)
            if "monk_core" in profile.abilities
            else None
        )

        melee_list: list[dict[str, Any]] = []
        ranged_list: list[dict[str, Any]] = []
        if lo.weapon is not None:
            if lo.weapon.ranged:
                ranged_list.append(
                    _ranged_attack_table(
                        lo.weapon, "main", lo, rules, pricing, is_thrown=False
                    )
                )
            else:
                melee_list.append(_melee_attack_table(lo.weapon, "main", lo, rules, pricing))
                if lo.weapon.thrown is not None and rules.ranged.allows_thrown():
                    ranged_list.append(
                        _ranged_attack_table(
                            lo.weapon.thrown, "main", lo, rules, pricing, is_thrown=True
                        )
                    )
        if lo.off_hand_weapon is not None:
            if not lo.off_hand_weapon.ranged:
                melee_list.append(
                    _melee_attack_table(lo.off_hand_weapon, "off_hand", lo, rules, pricing)
                )
            if lo.off_hand_weapon.thrown is not None and rules.ranged.allows_thrown():
                ranged_list.append(
                    _ranged_attack_table(
                        lo.off_hand_weapon.thrown,
                        "off_hand",
                        lo,
                        rules,
                        pricing,
                        is_thrown=True,
                    )
                )
        if lo.unarmed is not None:
            melee_list.append(_melee_attack_table(lo.unarmed, "unarmed", lo, rules, pricing))

        dash_cost = pricing.off_turn_purchase(
            FRESH, extra=lo.armor_action_extra + lo.armor_dash_extra
        ).total
        help_cost = pricing.help_dying(FRESH, extra=lo.armor_action_extra).total
        quick_draw_cost = (
            rules.ranged.draw_cost(True) + lo.armor_action_extra
            if rules.ranged.uses_modern_draw()
            else rules.ranged.draw_cost(True)
        )
        loadouts_out[lo.name] = {
            "name": lo.name,
            "armor_name": lo.armor_name,
            "armor_dr": lo.armor,
            "armor_action_extra": lo.armor_action_extra,
            "armor_dash_extra": lo.armor_dash_extra,
            "shield_name": lo.shield,
            "weapon_name": lo.weapon.name if lo.weapon is not None else None,
            "weapon_reach": lo.weapon.reach if lo.weapon is not None else 1,
            "weapon_ranged": bool(lo.weapon is not None and lo.weapon.ranged),
            "off_hand_name": (
                lo.off_hand_weapon.name
                if lo.off_hand_weapon is not None
                else lo.shield
            ),
            "melee_defense": lo.melee_defense,
            "ranged_defense": lo.ranged_defense,
            "mental_defense": lo.mental_defense,
            "mental_armor": lo.mental_armor,
            "hold_resilience": lo.hold_resilience,
            "spell_armor_tax": lo.spell_armor_tax,
            "casting_free_hands": lo.casting_free_hands,
            "movement_free": lo.movement,
            "dash_squares": lo.extra_squares_per_purchase,
            "dash_cost": dash_cost,
            "prone_extra": prone_extra,
            "blocks": {
                "melee_defense": lo.melee_defense,
                "ranged_defense": lo.ranged_defense,
                "mental_defense": lo.mental_defense,
                "mental_armor": lo.mental_armor,
                "armor_dr": lo.armor,
                "prone_extra": prone_extra,
                "perfect": perfect_rows,
                "grazing": {
                    "cost": 1,
                    "prone_cost": 1 + prone_extra,
                    "melee_blocked": lo.melee_defense,
                    "ranged_blocked": lo.ranged_defense,
                    "mental_blocked": lo.mental_defense,
                    "leak": 1,
                    "armor_soak": lo.armor,
                },
                "poised_guard_cost": poised_cost,
            },
            "melee_attacks": melee_list,
            "ranged_attacks": ranged_list,
            "quick_actions": {
                "dash_cost": dash_cost,
                "dash_squares": lo.extra_squares_per_purchase,
                "draw_quick_cost": quick_draw_cost,
                "equip_shield_cost": rules.ranged.shield_equip_cost() + lo.armor_action_extra,
                "remove_shield_cost": rules.ranged.shield_remove_cost() + lo.armor_action_extra,
                "help_dying_cost": help_cost,
                "avoid_oa_base": rules.opportunity.avoid_part(None),
            },
        }

    spells_sheet: list[dict[str, Any]] = []
    for sp_prof in profile.spells:
        sp = COMBAT_SPELLS.get(sp_prof.id)
        if sp is None:
            continue
        acts = 1 if sp.variable_steps else sp.actions
        q0 = pricing.spell_cast(
            acts,
            sp.base_per_action,
            FRESH,
            armor_shortfall=main.armor_action_extra,
            armor_spell_tax=main.spell_armor_tax,
            sustain=sp.sustain,
            waived_escalation=(
                odd_count(main.attributes.INT)
                if (sp.school == "abjuration" and "abjuration_specialist" in profile.abilities)
                else 0
            ),
        )
        dice_expr = " + ".join(f"{d.count}d{d.size}" for d in sp.dice) if sp.dice else ""
        flat_tot = sp.flat + (sp_prof.stat_value if sp.adds_stat else 0)
        formula = f"{dice_expr} + {flat_tot}" if (dice_expr and flat_tot) else (dice_expr or "—")
        dice_sides = [d.size for d in sp.dice for _ in range(d.count)]
        if sp.uses_aim:
            free_aims = rules.ranged.free_aims()
            aim_size = rules.ranged.aim_dice()
            if free_aims:
                formula = f"{formula} (+{free_aims}d{aim_size} aim)"
                dice_sides.extend([aim_size] * free_aims)
        spells_sheet.append(
            {
                "id": sp.id,
                "name": sp.name,
                "school": sp.school,
                "hands": sp.hands,
                "actions": sp.actions,
                "variable_steps": sp.variable_steps,
                "uses_aim": sp.uses_aim,
                "cost_esc0": q0.total,
                "sustain": sp.sustain,
                "defense": sp.defense,
                "formula": formula,
                "dice_sides": dice_sides,
                "summary": sp.summary,
            }
        )

    return {
        "build": profile.build,
        "level": profile.level,
        "ruleset": rules.name,
        "attributes": {
            k: {
                "value": v,
                "odd": odd_count(v),
                "even": even_count(v),
            }
            for k, v in attrs.as_dict().items()
        },
        "hp_max": profile.hp_max,
        "hp_death": None if uses_shock else -profile.hp_max,
        "uses_shock": uses_shock,
        "stamina_max_full": profile.stamina_max,
        "stamina_formula": stam_formula,
        "recovery": profile.recovery,
        "initiative_mod": main.initiative_bonus,
        "initiative_tiebreak": attrs.AGI + attrs.CUN,
        "dying_roll": f"2d12 + {attrs.STR}",
        "help_dying_roll": f"2d12 + {attrs.INT}",
        "mental_defense": main.mental_defense,
        "mental_armor": main.mental_armor,
        "hold_resilience": main.hold_resilience,
        "default_loadout": main.name,
        "loadout_names": [lo.name for lo in profile.loadouts],
        "loadouts": loadouts_out,
        "abilities": abilities,
        "spells": spells_sheet,
    }
