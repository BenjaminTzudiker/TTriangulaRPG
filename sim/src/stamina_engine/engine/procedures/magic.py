"""Packet v0.14.0 spellcasting, Sustain, Mental Defense, AoE, and barrier procedures
(Packet: Magic, Spells, Mental Defense, Attack Procedure, Ranged Attacks, Cover)."""

from __future__ import annotations

from dataclasses import replace

from stamina_engine.abilities import framework as abilities
from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    AttackBarrier,
    CastSpell,
    DiveRequest,
    ForcedMoveRequest,
    ForceMove,
    Move,
    MoveOptions,
    SpellOption,
    UseAbility,
)
from stamina_engine.core.dice import Dice, roll
from stamina_engine.core.errors import Unaffordable
from stamina_engine.core.mathx import odd_count
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.events import (
    AttackRolled,
    Dived,
    MentalResolved,
    MentalRolled,
    RangePenalized,
    SpellCancelled,
    SpellDeclared,
)
from stamina_engine.engine.procedures.melee import (
    armor_and_crits,
    declare_blocks,
    lose_hp,
    offer_interpose_and_intercept,
    offer_shield_wall,
)
from stamina_engine.engine.procedures.movement import move, move_options
from stamina_engine.engine.procedures.opportunity import (
    OAContext,
    can_make_oa,
    opportunity_attack,
)
from stamina_engine.engine.procedures.ranged import (
    blocks_in_melee,
    point_blank,
    point_blank_oas,
    react_draw,
    shot_defense,
)
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance, neighbours
from stamina_engine.grid.los import can_see, cover
from stamina_engine.grid.threat import primary_melee_weapon, ranged_weapon_for
from stamina_engine.model.derive import SpellProfile, aimed_spell_weapon_profile
from stamina_engine.model.state import CombatantState
from stamina_engine.rules.exchange import AttackRoll, StepRoll, resolve, roll_attack, roll_shot
from stamina_engine.rules.pricing import Quote, Track, sustain_surcharge_for_count
from stamina_engine.spells.catalog import (
    COMBAT_SPELLS,
    CombatSpellDef,
    is_active_combat_spell,
    precast_mode_for,
)
from stamina_engine.spells.effects import (
    active_spirit_guardians,
    aura_damage_reduction,
    bless_damage_bonus,
    effective_armor,
    effective_defense_bonuses,
)
from stamina_engine.spells.geometry import (
    CONE_DIRECTIONS,
    area_3x3,
    burst_1,
    cone_3,
    line_6,
)

cites = (
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Mental Defense",
    "Packet: Will",
    "Packet: Attack Procedure",
    "Packet: Ranged Attacks",
    "Packet: Aim",
    "Packet: Range Bands",
    "Packet: Cover",
    "Packet: Blocking",
    "Packet: Critical Hits",
    "Packet: Opportunity Attacks",
    "Packet: Forced Movement",
)


def _marginal_sustain_surcharge(b: Battle, caster: CombatantState) -> int:
    step = b.rules.resources.sustain_escalation_step()
    new_sur = sustain_surcharge_for_count(len(caster.sustained) + 1, step)
    return max(0, new_sur - caster.sustain_surcharge)


def _abj_free_esc_remaining(caster: CombatantState) -> int:
    """Abjuration Specialist (Packet 0.14.0): remaining non-escalating Abjuration spell
    actions since your last turn ended (or start of fight); resets at end of your turn."""
    if "abjuration_specialist" not in caster.profile.abilities:
        return 0
    return max(0, odd_count(caster.gear.attributes.INT) - caster.abj_free_esc_used)


def _abj_waived(caster: CombatantState, sp: CombatSpellDef, total_actions: int) -> int:
    if sp.school != "abjuration":
        return 0
    return min(total_actions, _abj_free_esc_remaining(caster))


def _spell_quote(
    b: Battle,
    caster: CombatantState,
    sp: CombatSpellDef,
    *,
    steps: int = 1,
    aims: int = 0,
    sustain: int | None = None,
    on_turn: bool = True,
) -> Quote | None:
    actions = steps if sp.variable_steps else sp.actions
    eff_aims = aims if sp.uses_aim else 0
    sust = sp.sustain if sustain is None else sustain
    adv = not (on_turn and sp.free_escalation_once_turn and not caster.misty_step_free_used)
    waived = 0 if not adv else _abj_waived(caster, sp, actions + eff_aims)
    try:
        return b.pricing.spell_cast(
            actions,
            sp.base_per_action,
            caster.trackers,
            caster.stamina,
            armor_shortfall=caster.gear.armor_action_extra + caster.bind_action_extra,
            armor_spell_tax=caster.gear.spell_armor_tax,
            sustain=sust,
            advance_escalation=adv,
            waived_escalation=waived,
            aims=eff_aims,
        )
    except Unaffordable:
        return None


def _purchases(target: CombatantState, squares: int) -> int:
    per = max(1, target.gear.squares_per_purchase)
    return -(-squares // per)


def _spell_range(caster: CombatantState, sp: CombatSpellDef) -> int:
    if sp.range_wil_full:
        return sp.range_value + caster.gear.attributes.WIL
    if sp.range_wil_rider:
        return sp.range_value + odd_count(caster.gear.attributes.WIL)
    return sp.range_value


def _find_existing_bind(caster: CombatantState, target_id: str) -> str | None:
    for s in caster.sustained:
        if s.spell_id == "bind_person" and target_id in s.targets:
            return s.id
    return None


def _bind_tier_label(score: int) -> str:
    if score >= 10:
        return f"Paralyzed (Bind {score}/12)"
    if score >= 5:
        return f"Restrained (Bind {score}/12)"
    if score >= 1:
        return f"Slowed (Bind {score}/12)"
    return "resisted"


def _empty_visible_cells(b: Battle, caster: CombatantState, max_dist: int) -> tuple[Cell, ...]:
    if b.field is None or caster.pos is None:
        return ()
    barriers = b.state.barrier_cells()
    occupied = frozenset(
        o.pos
        for o in b.state.combatants
        if o.pos is not None and (o.active or b.rules.grid.bodies_block_stop())
    )
    ox, oy = caster.pos
    out: list[Cell] = []
    for y in range(max(0, oy - max_dist), min(b.field.height, oy + max_dist + 1)):
        for x in range(max(0, ox - max_dist), min(b.field.width, ox + max_dist + 1)):
            cell = (x, y)
            if (
                cell != caster.pos
                and b.field.walkable(cell)
                and cell not in occupied
                and cell not in barriers
                and distance(caster.pos, cell, b.rules.grid) <= max_dist
                and can_see(b.field, b.rules.grid, caster.pos, cell, barriers=barriers)
            ):
                out.append(cell)
    return tuple(out)


def _can_see_cell(b: Battle, origin: Cell | None, dest: Cell | None) -> bool:
    if b.field is None or origin is None or dest is None:
        return True
    if origin == dest:
        return True
    return can_see(b.field, b.rules.grid, origin, dest, barriers=b.state.barrier_cells())


def _in_range(b: Battle, a: CombatantState, target: CombatantState, max_dist: int) -> bool:
    if a.id == target.id:
        return True
    if b.field is None:
        return True
    if a.pos is None or target.pos is None:
        return False
    return distance(a.pos, target.pos, b.rules.grid) <= max_dist and _can_see_cell(
        b, a.pos, target.pos
    )


def _cell_in_range(b: Battle, a: CombatantState, cell: Cell, max_dist: int) -> bool:
    if b.field is None:
        return True
    if a.pos is None:
        return False
    return distance(a.pos, cell, b.rules.grid) <= max_dist and _can_see_cell(b, a.pos, cell)


def _has_any_valid_wall(b: Battle, caster: CombatantState) -> bool:
    if b.field is None or caster.pos is None:
        return False
    barriers = b.state.barrier_cells()
    occupied = frozenset(c.pos for c in b.state.combatants if c.active and c.pos is not None)
    ox, oy = caster.pos
    valid_cells: list[Cell] = []
    for y in range(max(0, oy - 5), min(b.field.height, oy + 6)):
        for x in range(max(0, ox - 5), min(b.field.width, ox + 6)):
            cell = (x, y)
            if (
                b.field.walkable(cell)
                and cell not in occupied
                and cell not in barriers
                and distance(caster.pos, cell, b.rules.grid) <= 5
                and can_see(b.field, b.rules.grid, caster.pos, cell, barriers=barriers)
            ):
                valid_cells.append(cell)
    cell_set = set(valid_cells)
    for c1 in valid_cells:
        n1 = [c for c in cell_set if c != c1 and distance(c1, c, b.rules.grid) == 1]
        for c2 in n1:
            for c3 in cell_set:
                if c3 not in (c1, c2) and (
                    distance(c1, c3, b.rules.grid) == 1 or distance(c2, c3, b.rules.grid) == 1
                ):
                    return True
    return False


def spell_options(
    b: Battle, caster: CombatantState, *, on_turn: bool = True
) -> tuple[SpellOption, ...]:
    """Legal combat spells for `caster` right now."""
    if (
        not b.rules.resources.allows_spells()
        or not caster.active
        or caster.is_paralyzed
        or not caster.profile.spells
    ):
        return ()
    barriers = b.state.barrier_cells()
    out: list[SpellOption] = []
    cat_ver = b.rules.resources.spell_catalog_version()
    step = b.rules.resources.sustain_escalation_step()
    marg_sur = _marginal_sustain_surcharge(b, caster)
    has_ech = (
        "enchantment_specialist" in caster.profile.abilities
        and caster.gear.attributes.INT >= 1
    )
    for sprof in caster.profile.spells:
        if not is_active_combat_spell(sprof.id, cat_ver):
            continue
        sp = COMBAT_SPELLS[sprof.id]
        if sp.timing != "turn":
            continue
        if caster.gear.casting_free_hands < sp.hands:
            continue
        base_sust = (sp.sustain + marg_sur) if sp.sustain > 0 else 0
        # Bind Person can reuse an existing sustain on an already-bound target.
        quote = (
            _spell_quote(b, caster, sp, sustain=0, on_turn=on_turn)
            if sp.id == "bind_person"
            else _spell_quote(b, caster, sp, sustain=base_sust, on_turn=on_turn)
        )
        if quote is None:
            continue
        abj_rem = _abj_free_esc_remaining(caster) if sp.school == "abjuration" else 0
        max_steps = (
            b.pricing.max_spell_steps(
                sp.base_per_action,
                caster.stamina,
                caster.trackers,
                armor_shortfall=caster.gear.armor_action_extra + caster.bind_action_extra,
                armor_spell_tax=caster.gear.spell_armor_tax,
                waived_escalation=abj_rem,
            )
            if sp.variable_steps
            else sp.actions
        )
        max_aims = (
            max(
                0,
                b.pricing.max_spell_aims(
                    sp.actions,
                    sp.base_per_action,
                    caster.stamina,
                    caster.trackers,
                    armor_shortfall=caster.gear.armor_action_extra + caster.bind_action_extra,
                    armor_spell_tax=caster.gear.spell_armor_tax,
                    sustain=base_sust,
                    waived_escalation=abj_rem,
                ),
            )
            if sp.uses_aim
            else 0
        )
        targets: tuple[str, ...] = ()
        centers: tuple[Cell, ...] = ()
        directions: tuple[Cell, ...] = ()
        line_targets: tuple[Cell, ...] = ()
        wall_ok = False
        max_targets = 1
        opt_sustain = base_sust
        can_echo = False
        echo_range = 0
        echo_sustain_extra = 0
        if sp.teleport_range > 0:
            centers = _empty_visible_cells(b, caster, sp.teleport_range)
            if not centers:
                continue
        elif sp.aoe_kind == "pillar1":
            centers = _empty_visible_cells(b, caster, sp.range_value)
            if not centers:
                continue
        elif sp.aoe_kind == "3x3":
            if b.field is None:
                centers = ((0, 0),)
            elif caster.pos is not None:
                centers = tuple(
                    cell
                    for cell in b.field.cells()
                    if cell not in barriers
                    and can_see(b.field, b.rules.grid, caster.pos, cell, barriers=barriers)
                )
            if not centers:
                continue
        elif sp.aoe_kind == "cone3":
            if b.field is None:
                directions = ((1, 0),)
            elif caster.pos is not None:
                directions = tuple(
                    d
                    for d in CONE_DIRECTIONS
                    if cone_3(b.field, caster.pos, d, b.rules.grid, barriers=barriers)
                )
            if not directions:
                continue
        elif sp.aoe_kind == "line6":
            if b.field is None:
                line_targets = ((1, 0),)
            elif caster.pos is not None:
                ox, oy = caster.pos
                cands: list[Cell] = []
                for y in range(max(0, oy - 6), min(b.field.height, oy + 7)):
                    for x in range(max(0, ox - 6), min(b.field.width, ox + 7)):
                        c = (x, y)
                        if (
                            c != caster.pos
                            and distance(caster.pos, c, b.rules.grid) <= 6
                            and line_6(b.field, caster.pos, c, b.rules.grid, barriers=barriers)
                        ):
                            cands.append(c)
                line_targets = tuple(cands)
            if not line_targets:
                continue
        elif sp.aoe_kind == "wall3":
            wall_ok = _has_any_valid_wall(b, caster)
            if not wall_ok:
                continue
        elif sp.aoe_kind in ("burst1", "aura2"):
            # Castable whenever active (Burst 1 around self, Aura 2 around self).
            pass
        elif sp.id == "mage_ward":
            if cat_ver == "v0_14_0":
                targets = (caster.id,)
            else:
                has_abj = "abjuration_specialist" in caster.profile.abilities
                max_r = max(1, caster.gear.attributes.INT) if has_abj else 1
                targets = tuple(
                    o.id
                    for o in b.state.combatants
                    if o.active and o.team == caster.team and _in_range(b, caster, o, max_r)
                )
            if not targets:
                continue
        elif sp.id in ("warding_shell", "guiding_ward"):
            targets = tuple(
                o.id
                for o in b.state.combatants
                if o.active and o.team == caster.team and _in_range(b, caster, o, sp.range_value)
            )
            if not targets:
                continue
        elif sp.id == "bolster_resolve":
            targets = tuple(
                o.id
                for o in b.state.combatants
                if o.active
                and o.team == caster.team
                and o.id != caster.id
                and _in_range(b, caster, o, sp.range_value)
            )
            if not targets:
                continue
        elif sp.id == "bless":
            targets = tuple(
                o.id
                for o in b.state.combatants
                if o.active and o.team == caster.team and _in_range(b, caster, o, sp.range_value)
            )
            if not targets:
                continue
            max_extra_by_stat = odd_count(sprof.stat_value)
            max_extra_by_stam = max(
                0, (caster.stamina - quote.total - sp.sustain) // sp.sustain_extra_per_target
            )
            max_targets = 1 + min(max_extra_by_stat, max_extra_by_stam, len(targets) - 1)
        elif sp.range_kind == "melee":
            targets = tuple(
                o.id
                for o in b.state.enemies_of(caster)
                if o.active and _in_range(b, caster, o, sp.range_value)
            )
            if not targets:
                continue
        elif sp.range_kind == "band":
            targets = tuple(
                o.id
                for o in b.state.enemies_of(caster)
                if o.active and _can_see_cell(b, caster.pos, o.pos)
            )
            if not targets:
                continue
            if sp.split_rays > 0:
                max_targets = sp.split_rays
        elif sp.id == "bind_person":
            eff_r = _spell_range(caster, sp)
            all_in_range = [
                o.id
                for o in b.state.enemies_of(caster)
                if o.active and _in_range(b, caster, o, eff_r)
            ]
            can_new = caster.stamina >= quote.total + base_sust
            targets = tuple(
                tid
                for tid in all_in_range
                if can_new or _find_existing_bind(caster, tid) is not None
            )
            if not targets:
                continue
            if all(_find_existing_bind(caster, tid) is not None for tid in targets):
                opt_sustain = 0
            else:
                opt_sustain = base_sust
        else:
            targets = tuple(
                o.id
                for o in b.state.enemies_of(caster)
                if o.active and _in_range(b, caster, o, _spell_range(caster, sp))
            )
            if not targets:
                continue
        if (
            on_turn
            and has_ech
            and sp.school == "enchantment"
            and sp.aoe_kind is None
            and len(targets) >= 2
        ):
            erange = caster.gear.attributes.INT
            has_pair = False
            for i, a_id in enumerate(targets):
                pa = b.state.get(a_id).pos
                for b_id in targets[i + 1 :]:
                    pb = b.state.get(b_id).pos
                    if (
                        b.field is None
                        or pa is None
                        or pb is None
                        or distance(pa, pb, b.rules.grid) <= erange
                    ):
                        has_pair = True
                        break
                if has_pair:
                    break
            if has_pair:
                if sp.id == "bind_person":
                    # Worst-case extra sustain for a 2nd fresh target beyond the 1st fresh target.
                    next_cnt = len(caster.sustained) + (2 if opt_sustain > 0 else 1)
                    prev_cnt = len(caster.sustained) + (1 if opt_sustain > 0 else 0)
                    extra_sur = max(
                        0,
                        sustain_surcharge_for_count(next_cnt, step)
                        - sustain_surcharge_for_count(prev_cnt, step),
                    )
                    echo_sustain_extra = sp.sustain + extra_sur
                if caster.stamina >= quote.total + 2 + opt_sustain + echo_sustain_extra:
                    can_echo = True
                    echo_range = erange
        out.append(
            SpellOption(
                spell=sp.id,
                name=sp.name,
                school=sp.school,
                quote=quote,
                sustain=opt_sustain,
                max_steps=max_steps,
                targets=targets,
                centers=centers,
                directions=directions,
                line_targets=line_targets,
                wall_valid=wall_ok,
                max_targets=max_targets,
                can_echo=can_echo,
                echo_range=echo_range,
                echo_sustain_extra=echo_sustain_extra,
                max_aims=max_aims,
            )
        )
    return tuple(out)


def dash_conjuration_options(b: Battle, caster: CombatantState) -> tuple[SpellOption, ...]:
    """Conjuration Specialist (Wizard T1 Keystone): once between turns in a dash phase, cast
    a Conjuration spell whose spent stamina cost (excluding Sustain held stamina) is <= 2 + INT."""
    if (
        not b.rules.resources.allows_spells()
        or not caster.active
        or caster.is_paralyzed
        or caster.conjuration_opp_used
        or "conjuration_specialist" not in caster.profile.abilities
    ):
        return ()
    cap = 2 + caster.gear.attributes.INT
    return tuple(
        opt
        for opt in spell_options(b, caster, on_turn=False)
        if opt.school == "conjuration" and opt.quote.total <= cap
    )


def barrier_targets(b: Battle, c: CombatantState) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Active Force Wall barriers `c` can attack in melee or shoot at range."""
    if not b.state.barriers or not c.active or b.field is None or c.pos is None:
        return (), ()
    melee_ids: list[str] = []
    ranged_ids: list[str] = []
    mw = primary_melee_weapon(c.gear)
    can_melee = (
        mw is not None
        and not mw.ranged
        and b.pricing.melee_attack(
            mw.base,
            1,
            c.trackers,
            light=mw.light,
            extra=c.gear.armor_action_extra + c.bind_action_extra,
        ).total
        <= c.stamina
    )
    rw_info = ranged_weapon_for(c.gear)
    can_ranged = (
        rw_info is not None
        and b.pricing.ranged_attack(
            rw_info[0].base,
            0,
            c.trackers,
            extra=c.gear.armor_action_extra + c.bind_action_extra,
        ).total
        <= c.stamina
    )
    for bar in b.state.barriers:
        if bar.hp <= 0:
            continue
        if (
            can_melee
            and mw is not None
            and any(distance(c.pos, cell, b.rules.grid) <= mw.reach for cell in bar.cells)
        ):
            melee_ids.append(bar.id)
        if can_ranged and rw_info is not None:
            barriers_other = b.state.barrier_cells() - set(bar.cells)
            if any(
                can_see(b.field, b.rules.grid, c.pos, cell, barriers=barriers_other)
                for cell in bar.cells
            ):
                ranged_ids.append(bar.id)
    return tuple(melee_ids), tuple(ranged_ids)


def attack_barrier(b: Battle, attacker: CombatantState, cmd: AttackBarrier) -> None:
    """Resolve a melee or ranged weapon attack against a Force Wall (24 HP, Armor 3, 0 Def,
    immune to critical hits)."""
    bar = b.state.barrier_by_id(cmd.barrier_id)
    if bar is None or bar.hp <= 0:
        return
    with b.context.frame(f"attack_barrier {attacker.id} -> {bar.id}"):
        bless = bless_damage_bonus(b.state, attacker)
        if cmd.ranged:
            rw_info = ranged_weapon_for(attacker.gear, cmd.hand)
            if rw_info is None:
                return
            weapon, hand_tag = rw_info
            quote = b.pricing.ranged_attack(
                weapon.base,
                cmd.aims,
                attacker.trackers,
                attacker.stamina,
                extra=attacker.gear.armor_action_extra + attacker.bind_action_extra,
            )
            b.ops.spend(attacker, quote, "shot")
            b.ops.use_weapon(attacker, bow=(hand_tag == "bow"))
            if hand_tag in ("main", "off"):
                b.ops.throw_weapon(attacker, weapon.name, hand_tag)
            dist = (
                min(distance(attacker.pos, cell, b.rules.grid) for cell in bar.cells)
                if (b.field is not None and attacker.pos is not None)
                else 1
            )
            band = b.rules.ranged.band(dist, weapon.ranges, weapon.band_width)
            shot = roll_shot(
                weapon,
                cmd.aims,
                attacker.gear.attributes.FIN,
                band,
                b.rules,
                b.dice.dice("attack"),
                pinpoint_aim="pinpoint_aim" in attacker.profile.abilities,
            )
            pen = b.rules.ranged.range_penalty(dist, weapon.band_width)
            total = max(0, shot.total - pen) + bless
            # Barriers are immune to critical hits (no crit doubling or crit armor-ignore).
            pierce = weapon.piercing
            dmg = total
            if shot.limit is not None:
                eff_arm = max(0, bar.armor - pierce)
                after_arm = min(max(0, dmg - eff_arm), shot.limit)
                dmg = after_arm + eff_arm
            b.ops.damage_barrier(attacker.id, bar.id, dmg, piercing=pierce)
        else:
            mw = primary_melee_weapon(attacker.gear)
            if mw is None or mw.ranged:
                return
            quote = b.pricing.melee_attack(
                mw.base,
                cmd.steps,
                attacker.trackers,
                attacker.stamina,
                light=mw.light,
                extra=attacker.gear.armor_action_extra + attacker.bind_action_extra,
            )
            b.ops.spend(attacker, quote, "attack")
            b.ops.use_weapon(attacker)
            atk = roll_attack(mw, cmd.steps, b.rules.crit, b.dice.dice("attack"))
            total = atk.total + bless
            # Barriers are immune to critical hits; innate weapon Piercing & Heavy Impact apply.
            pierce = mw.piercing
            if mw.base == 3 and "heavy_impact" in attacker.profile.abilities:
                str_val = attacker.gear.attributes.STR
                thr = 1 if str_val >= 5 else (2 if str_val >= 3 else 3)
                if cmd.steps >= thr:
                    pierce += 1
            b.ops.damage_barrier(attacker.id, bar.id, total, piercing=pierce)


def offer_arcane_shield(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    *,
    use_melee: bool,
) -> int:
    """Step-4 reaction (Arcane Shield T1 / Projected Shield T2): +2 Melee or Ranged Def vs this
    attack (at most once per attack across both spells). Polls `target` first (Arcane Shield if
    known, else Projected Shield), then eligible allies in initiative order."""
    if not b.rules.resources.allows_spells() or b.outcome is not None or not target.active:
        return 0
    if attack.total <= 0:
        return 0
    cat_ver = b.rules.resources.spell_catalog_version()
    sp_arc = COMBAT_SPELLS["arcane_shield"]
    sp_proj = COMBAT_SPELLS["projected_shield"]
    arc_active = is_active_combat_spell("arcane_shield", cat_ver)
    proj_active = is_active_combat_spell("projected_shield", cat_ver)
    candidates: list[tuple[CombatantState, CombatSpellDef]] = []
    if not target.is_paralyzed:
        if (
            arc_active
            and target.profile.spell("arcane_shield") is not None
            and target.gear.casting_free_hands >= sp_arc.hands
        ):
            candidates.append((target, sp_arc))
        elif (
            proj_active
            and target.profile.spell("projected_shield") is not None
            and target.gear.casting_free_hands >= sp_proj.hands
        ):
            candidates.append((target, sp_proj))
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    for aid in order:
        ally = b.state.get(aid)
        if ally.id == target.id or ally.team != target.team or not ally.active or ally.is_paralyzed:
            continue
        if (
            cat_ver == "all"
            and arc_active
            and "abjuration_specialist" in ally.profile.abilities
            and ally.profile.spell("arcane_shield") is not None
            and ally.gear.casting_free_hands >= sp_arc.hands
            and _in_range(b, ally, target, ally.gear.attributes.INT)
        ):
            candidates.append((ally, sp_arc))
        elif (
            proj_active
            and ally.profile.spell("projected_shield") is not None
            and ally.gear.casting_free_hands >= sp_proj.hands
            and _in_range(b, ally, target, _spell_range(ally, sp_proj))
        ):
            candidates.append((ally, sp_proj))
    for caster, sp in candidates:
        quote = _spell_quote(b, caster, sp, on_turn=(b.state.turn_of == caster.id))
        if quote is None:
            continue
        opt_name = sp.id if caster.id == target.id else f"{sp.id}:{target.id}"
        req = AbilityRequest(
            caster.id,
            b.observe(caster.id),
            b.context.path(),
            "arcane_shield",
            (AbilityOption(opt_name, quote, 0),),
            {
                "spell": sp.id,
                "attacker": attacker.id,
                "target": target.id,
                "damage": attack.total,
                "crit_dice": attack.crit_dice,
                "use_melee": int(use_melee),
                "bonus": 2,
            },
        )
        ans = b.broker.ability(req)
        if isinstance(ans, UseAbility):
            waived = _abj_waived(caster, sp, sp.actions)
            b.ops.spend(caster, quote, "spell")
            if waived > 0:
                b.ops.mark_abj_free_esc(caster, waived)
            b.ops.emit(
                SpellDeclared(caster.id, sp.id, (target.id,), sp.actions, quote.total, 0)
            )
            b.ops.ability_used(caster, opt_name, "arcane_shield", 0)
            return 2
    return 0


def _aoe_affected_ids(
    b: Battle,
    caster: CombatantState,
    cmd: CastSpell,
    sp: CombatSpellDef,
) -> tuple[str, ...]:
    """Active creatures currently inside the declared AoE (for Spellbreak range & counts)."""
    if b.field is None or caster.pos is None:
        return tuple(o.id for o in b.state.enemies_of(caster) if o.active)
    barriers = b.state.barrier_cells()
    if sp.aoe_kind == "3x3":
        if cmd.center is None:
            return ()
        cells = area_3x3(b.field, cmd.center, barriers=barriers)
    elif sp.aoe_kind == "burst1":
        cells = burst_1(b.field, caster.pos, barriers=barriers)
    elif sp.aoe_kind == "cone3":
        if cmd.direction is None:
            return ()
        cells = cone_3(b.field, caster.pos, cmd.direction, b.rules.grid, barriers=barriers)
    elif sp.aoe_kind == "line6":
        if cmd.line_target is None:
            return ()
        cells = line_6(b.field, caster.pos, cmd.line_target, b.rules.grid, barriers=barriers)
    else:
        return ()
    cells_set = frozenset(cells)
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    return tuple(
        cid
        for cid in order
        if b.state.get(cid).active
        and b.state.get(cid).pos in cells_set
        and (sp.hits_allies or b.state.get(cid).team != caster.team)
    )


def offer_spellbreak(
    b: Battle,
    caster: CombatantState,
    spell_id: str,
    targets: tuple[str, ...],
    *,
    center: Cell | None = None,
) -> int:
    """Reaction (Spellbreak, Wizard Abjuration T2): when a visible enemy declares an offensive
    spell and either the caster or any target / AoE center is within Range 6 (with LOS), an
    Abjurer may spend a 4-base action (+esc) to grant +2 Def to all targets."""
    if (
        not b.rules.resources.allows_spells()
        or not is_active_combat_spell("spellbreak", b.rules.resources.spell_catalog_version())
        or b.outcome is not None
    ):
        return 0
    sp = COMBAT_SPELLS["spellbreak"]
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    for cid in order:
        reactor = b.state.get(cid)
        if (
            not reactor.active
            or reactor.team == caster.team
            or reactor.profile.spell("spellbreak") is None
            or reactor.gear.casting_free_hands < sp.hands
        ):
            continue
        if not _can_see_cell(b, reactor.pos, caster.pos):
            continue
        in_range = (
            _in_range(b, reactor, caster, sp.range_value)
            or any(
                _in_range(b, reactor, b.state.get(tid), sp.range_value)
                for tid in targets
            )
            or (center is not None and _cell_in_range(b, reactor, center, sp.range_value))
        )
        if not in_range:
            continue
        quote = _spell_quote(b, reactor, sp)
        if quote is None:
            continue
        ally_cnt = sum(1 for tid in targets if b.state.get(tid).team == reactor.team)
        req = AbilityRequest(
            reactor.id,
            b.observe(reactor.id),
            b.context.path(),
            "spellbreak",
            (AbilityOption("spellbreak", quote, 0),),
            {
                "caster": caster.id,
                "spell": spell_id,
                "target_count": len(targets),
                "ally_target_count": ally_cnt,
                "bonus": 2,
            },
        )
        ans = b.broker.ability(req)
        if isinstance(ans, UseAbility):
            waived = _abj_waived(reactor, sp, sp.actions)
            b.ops.spend(reactor, quote, "spell")
            if waived > 0:
                b.ops.mark_abj_free_esc(reactor, waived)
            b.ops.emit(SpellDeclared(reactor.id, "spellbreak", targets, 1, quote.total, 0))
            b.ops.ability_used(reactor, "spellbreak", "spellbreak", 0)
            return 2
    return 0


def _roll_spell_dice(
    b: Battle,
    dice: tuple[Dice, ...],
    flat: int,
    widen: int,
    *,
    allow_crit: bool,
) -> AttackRoll:
    faces: list[int] = []
    crits = 0
    source = b.dice.dice("attack")
    for d in dice:
        rolled = roll(d, source)
        faces.extend(rolled)
        if allow_crit:
            crits += sum(1 for f in rolled if b.rules.crit.is_crit(f, d.size, widen))
    total = max(0, sum(faces) + flat)
    return AttackRoll((StepRoll(tuple(faces), total, crits),))


def _dive_reaction_for_spell(
    b: Battle,
    caster: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    *,
    aoe_cells: frozenset[Cell] | None = None,
    cover_origin: Cell | None = None,
    ignores_cover: bool = False,
    declared_melee: bool = False,
) -> tuple[bool, int, int]:
    """1-dash dive reaction against a ranged/AoE spell. Returns `(dived, cover_level, moved_sq)`."""
    if b.field is None or not target.active or target.pos is None or caster.pos is None:
        return False, 0, 0
    origin = cover_origin or caster.pos
    barriers = b.state.barrier_cells()
    skip_ids = (caster.id, target.id) if aoe_cells is None else ()
    creatures = tuple(
        c.pos for c in b.state.combatants if c.active and c.pos is not None and c.id not in skip_ids
    )
    cur_cov = (
        0
        if ignores_cover
        else int(cover(b.field, b.rules.grid, origin, target.pos, creatures, barriers=barriers))
    )
    cap = b.rules.ranged.reaction_purchase_cap()
    max_sq = cap * target.gear.squares_per_purchase if cap else None
    moves: MoveOptions | None = move_options(b, target, on_turn=False, max_squares=max_sq)
    if moves is None:
        return False, cur_cov, 0
    cov_by_dest: dict[Cell, int] = {}
    def_by_dest: dict[Cell, int] = {}
    md_spell_bonus, rd_spell_bonus, _ = effective_defense_bonuses(
        b.state, b.field, b.rules.grid, target
    )
    rx_base = b.rules.ranged.reaction_defense()
    if rx_base and "clean_escape" in target.profile.abilities:
        rx_base += 1
    if aoe_cells is not None and not b.rules.ranged.aoe_dive_gives_reaction_bonus():
        rx_base = 0
    if aoe_cells is None:
        stand_melee = blocks_in_melee(b, caster, target, declared_melee, 0, target.pos)
        stand_def = shot_defense(b, caster, target, cur_cov, False, stand_melee) + (
            md_spell_bonus if stand_melee else rd_spell_bonus
        )
    else:
        stand_def = (
            target.gear.ranged_defense + rd_spell_bonus + b.rules.ranged.cover_bonus(cur_cov)
        )
    for cell in moves.destinations:
        if aoe_cells is not None and cell not in aoe_cells:
            c_lvl = 2  # Diving out of an AoE grants three-quarters cover (+2).
        elif ignores_cover:
            c_lvl = 0
        else:
            raw_c = int(cover(b.field, b.rules.grid, origin, cell, creatures, barriers=barriers))
            c_lvl = b.rules.ranged.dive_cover(raw_c)
            if c_lvl == 0 and "duck_and_roll" in target.profile.abilities:
                c_lvl = 1
        cov_by_dest[cell] = c_lvl
        if aoe_cells is None:
            n_sq = moves.destinations[cell]
            cell_melee = blocks_in_melee(
                b, caster, target, declared_melee, _purchases(target, n_sq), cell
            )
            def_by_dest[cell] = shot_defense(b, caster, target, c_lvl, True, cell_melee) + (
                md_spell_bonus if cell_melee else rd_spell_bonus
            )
        else:
            def_by_dest[cell] = (
                target.gear.ranged_defense
                + rd_spell_bonus
                + b.rules.ranged.cover_bonus(c_lvl)
                + rx_base
            )
    req = DiveRequest(
        target.id,
        b.observe(target.id),
        b.context.path(),
        caster.id,
        attack.total,
        attack.crit_dice,
        cur_cov,
        moves,
        cov_by_dest,
        defense=stand_def,
        damage_after={cell: attack.total for cell in moves.destinations},
        defense_after=def_by_dest,
        armor=effective_armor(b.state, target),
        limit=attack.limit,
    )
    ans = b.broker.dive(req)
    if isinstance(ans, Move):
        moved_sq = move(b, target, ans.path, on_turn=False)
        if moved_sq <= 0:
            return False, cur_cov, 0
        if target.pos is not None:
            if aoe_cells is not None and target.pos not in aoe_cells:
                final_cov = 2
            elif ignores_cover:
                final_cov = 0
            else:
                raw_c = int(
                    cover(b.field, b.rules.grid, origin, target.pos, creatures, barriers=barriers)
                )
                final_cov = b.rules.ranged.dive_cover(raw_c)
                if final_cov == 0 and "duck_and_roll" in target.profile.abilities:
                    final_cov = 1
            b.ops.emit(Dived(target.id, final_cov))
            return True, final_cov, moved_sq
    return False, cur_cov, 0


def _resolve_damage_spell_on_target(
    b: Battle,
    caster: CombatantState,
    target: CombatantState,
    sp: CombatSpellDef,
    attack: AttackRoll,
    *,
    use_melee: bool = False,
    allow_dive: bool = True,
    aoe_cells: frozenset[Cell] | None = None,
    cover_origin: Cell | None = None,
    evoker_bonus: int = 0,
    spellbreak_bonus: int = 0,
) -> int:
    """Resolve a rolled damage spell against one creature (dive, Step-4 reactions, Aura -2,
    blocks, armor/crits, HP loss, and one-shot mark cleanup). Returns HP damage dealt."""
    if not target.active or b.outcome is not None:
        return 0
    dived = False
    cov_level = 0
    moved_sq = 0
    declared_melee = (
        point_blank(b, target, caster) if (not use_melee and aoe_cells is None) else False
    )
    if not use_melee:
        if allow_dive:
            dived, cov_level, moved_sq = _dive_reaction_for_spell(
                b,
                caster,
                target,
                attack,
                aoe_cells=aoe_cells,
                cover_origin=cover_origin,
                ignores_cover=sp.ignores_cover,
                declared_melee=declared_melee,
            )
        elif not sp.ignores_cover and b.field is not None and target.pos is not None:
            origin = cover_origin or caster.pos
            if origin is not None:
                skip_ids = (caster.id, target.id) if aoe_cells is None else ()
                creatures = tuple(
                    c.pos
                    for c in b.state.combatants
                    if c.active and c.pos is not None and c.id not in skip_ids
                )
                cov_level = int(
                    cover(
                        b.field,
                        b.rules.grid,
                        origin,
                        target.pos,
                        creatures,
                        barriers=b.state.barrier_cells(),
                    )
                )
    if not target.active or b.outcome is not None:
        return 0
    # Step 4: reaction draw, Interpose, Shield Wall, Arcane Shield.
    react_draw(b, caster, target, attack, ranged=not use_melee)
    if not target.active or b.outcome is not None:
        return 0
    in_melee_now = (
        not use_melee
        and aoe_cells is None
        and blocks_in_melee(b, caster, target, declared_melee, _purchases(target, moved_sq))
    )
    eff_melee = use_melee or in_melee_now
    ignore_cov_now = sp.ignores_cover and not (dived and aoe_cells is not None)
    cov_bonus = 0 if (use_melee or ignore_cov_now) else b.rules.ranged.cover_bonus(cov_level)
    md_delta, rd_delta, _ = effective_defense_bonuses(b.state, b.field, b.rules.grid, target)
    interpose_bonus = offer_interpose_and_intercept(
        b, caster, target, attack, use_melee=eff_melee
    )
    attack = offer_shield_wall(
        b, caster, target, attack, use_melee=eff_melee, cover_bonus=cov_bonus
    )
    arcane_bonus = offer_arcane_shield(b, caster, target, attack, use_melee=eff_melee)
    # Aura of Protection: -2 to first incoming attack/spell damage each round before blocks.
    aura_red = aura_damage_reduction(b.state, b.field, b.rules.grid, target)
    if aura_red > 0 and attack.total > 0:
        b.ops.mark_aura_prot_used(target)
        attack = replace(attack, penalty=attack.penalty + aura_red)
    rx_bonus = 0
    if dived and not use_melee and (
        aoe_cells is None or b.rules.ranged.aoe_dive_gives_reaction_bonus()
    ):
        rx_bonus = b.rules.ranged.reaction_defense()
        if rx_bonus and "clean_escape" in target.profile.abilities:
            rx_bonus += 1
    if use_melee:
        defense = max(
            0,
            target.gear.melee_defense
            + md_delta
            + interpose_bonus
            + arcane_bonus
            + spellbreak_bonus,
        )
    elif in_melee_now:
        defense = max(
            0,
            shot_defense(b, caster, target, 0 if ignore_cov_now else cov_level, dived, True)
            + md_delta
            + interpose_bonus
            + arcane_bonus
            + evoker_bonus
            + spellbreak_bonus,
        )
    else:
        defense = max(
            0,
            target.gear.ranged_defense
            + rd_delta
            + cov_bonus
            + rx_bonus
            + interpose_bonus
            + arcane_bonus
            + evoker_bonus
            + spellbreak_bonus,
        )
    eff_arm = max(0, effective_armor(b.state, target) - sp.piercing)
    blocks = declare_blocks(
        b,
        caster,
        target,
        attack,
        defense=defense,
        ranged=not use_melee,
        cover=cov_bonus,
        armor=eff_arm,
        limit=attack.limit,
        defense_kind="melee" if eff_melee else "ranged",
        spell=sp.id,
    )
    outcome = armor_and_crits(
        b, caster, target, attack, blocks, defense=defense, pierce=sp.piercing
    )
    # Consume one-shot defense marks after the attack resolves.
    b.ops.consume_guiding_ward(target)
    b.ops.consume_guiding_bolt_mark(target)
    b.ops.consume_dazzling_rebuke_next(target)
    if outcome.injury > 0:
        lose_hp(b, target, outcome)
    return outcome.injury


def _push_away_1sq(
    b: Battle,
    caster: CombatantState,
    target: CombatantState,
    origin: Cell,
    ability_name: str,
) -> None:
    """Push `target` 1 square away from `origin` (Thunderwave / Shatterburst), honoring Stand
    Your Ground."""
    if b.field is None or not target.active or target.pos is None or b.outcome is not None:
        return
    before = distance(origin, target.pos, b.rules.grid)
    barriers = b.state.barrier_cells()
    occupied = frozenset(
        o.pos
        for o in b.state.combatants
        if o.pos is not None and (o.active or b.rules.grid.bodies_block_stop())
    )
    dests = tuple(
        cell
        for cell in neighbours(b.field, target.pos, b.rules.grid)
        if cell not in occupied
        and cell not in barriers
        and distance(origin, cell, b.rules.grid) > before
    )
    if not dests:
        return
    # Offer Stand Your Ground (2 non-action stamina) if target has it.
    if (
        "stand_your_ground" in target.profile.abilities
        and abilities.window(
            b, target, "resist_forced_move", {"by": caster.id, "squares": 1}
        )
        == "stand_your_ground"
    ):
        return
    if len(dests) == 1:
        b.ops.force_move(target, dests[0], caster.id, allow_closer=True)
        return
    ans = b.broker.forced_move(
        ForcedMoveRequest(
            caster.id,
            b.observe(caster.id),
            b.context.path(),
            target.id,
            target.pos,
            dests,
            ability=ability_name,
            allow_pass=False,
        )
    )
    if isinstance(ans, ForceMove):
        b.ops.force_move(target, ans.dest, caster.id, allow_closer=True)


def _resolve_teleport(
    b: Battle,
    caster: CombatantState,
    dest: Cell,
    *,
    on_turn: bool,
) -> None:
    """Teleport (Flicker, Misty Step): ignore standard movement/spell OAs, but enemies within
    reach holding stamina on you must be paid off (held stamina only, no +1 base) or may make
    an OA before you vanish."""
    if b.field is None or caster.pos is None or not caster.active:
        return
    frm = caster.pos
    if b.rules.opportunity.attacks_allowed() and b.rules.opportunity.holds_on():
        from stamina_engine.abilities.candidates_tree import effective_hold_on
        from stamina_engine.engine.procedures.movement import avoid
        from stamina_engine.engine.procedures.opportunity import reach_cap

        holders: list[str] = []
        extras: list[int] = []
        caps: list[int | None] = []
        oa_ctx = OAContext()
        for eid in b.arena.threatening(b.state, caster, frm):
            foe = b.state.get(eid)
            tok = effective_hold_on(b, foe, caster, in_reach=True)
            if tok > 0 and can_make_oa(b, foe, caster, frm, oa_ctx):
                holders.append(eid)
                extras.append(tok)
                caps.append(reach_cap(b, foe, frm))
        if holders:
            if b.rules.off_turn.order_mode() == "ascending_initiative":
                holders.reverse()
                extras.reverse()
                caps.reverse()
            paid = avoid(
                b,
                caster,
                frm,
                tuple(holders),
                tuple(caps),
                on_turn=on_turn,
                extras=tuple(extras),
                hold_only=True,
            )
            for eid in paid:
                foe = b.state.get(eid)
                if caster.id in foe.holds and "hard_to_shake" not in foe.profile.abilities:
                    b.ops.end_hold(foe, caster.id, "paid")
            for eid in holders:
                if eid in paid:
                    continue
                if b.outcome is not None or not caster.active:
                    return
                foe = b.state.get(eid)
                if foe.active:
                    opportunity_attack(b, foe, caster, frm, oa_ctx, is_movement=False)
                if (
                    caster.id in foe.holds
                    and "hard_to_shake" not in foe.profile.abilities
                ):
                    b.ops.end_hold(foe, caster.id, "triggered")
    if b.outcome is not None or not caster.active:
        return
    b.ops.teleport_to(caster, dest)


def _resolve_mental_spell(
    b: Battle,
    caster: CombatantState,
    targets: tuple[CombatantState, ...],
    sp: CombatSpellDef,
    sprof: SpellProfile,
    *,
    spellbreak_bonus: int = 0,
) -> None:
    """Resolve Rebuke, Compel Step, Bind Person, or Dazzling Rebuke against Mental Defense
    (crits widened by odd CUN). Rolls once and resolves each target separately (Phantasmal Echo)."""
    active_targets = tuple(t for t in targets if t.active)
    if not active_targets or b.outcome is not None:
        return
    allow_crit = b.rules.crit.allows_mental_crits()
    roll_ = _roll_spell_dice(
        b,
        sp.dice,
        sp.flat + sprof.stat_value,
        sprof.crit_widen if allow_crit else 0,
        allow_crit=allow_crit,
    )
    cat_ver = b.rules.resources.spell_catalog_version()
    for target in active_targets:
        if not target.active or b.outcome is not None:
            continue
        b.ops.emit(
            MentalRolled(
                caster.id, sp.id, target.id, roll_.steps[0].faces, roll_.total, roll_.crit_dice
            )
        )
        _, _, mental_delta = effective_defense_bonuses(b.state, b.field, b.rules.grid, target)
        defense = max(0, target.gear.mental_defense + mental_delta + spellbreak_bonus)
        mental_armor = target.gear.mental_armor
        blocks = declare_blocks(
            b,
            caster,
            target,
            roll_,
            defense=defense,
            ranged=False,
            cover=0,
            armor=mental_armor,
            limit=None,
            defense_kind="mental",
            mental_thresholds=sp.mental_thresholds,
            spell=sp.id,
        )
        outcome = resolve(
            roll_.total, roll_.crit_dice, defense, mental_armor, blocks, b.rules, None
        )
        # Consume one-shot marks that also apply to Mental Defense.
        b.ops.consume_guiding_ward(target)
        b.ops.consume_guiding_bolt_mark(target)
        unblocked = outcome.injury  # residual total after blocks & mental armor (no HP lost!)
        if unblocked <= 0:
            b.ops.emit(MentalResolved(caster.id, sp.id, target.id, 0, 0, "resisted"))
            continue
        if sp.id == "bind_person":
            existing_sid = _find_existing_bind(caster, target.id)
            if existing_sid is not None:
                new_score = min(12, target.bind_score + unblocked)
                b.ops.apply_bind(caster.id, existing_sid, target, new_score)
                if new_score >= 10:
                    b.ops.break_holds_by_spell(target, "bind_person")
                b.ops.emit(
                    MentalResolved(
                        caster.id,
                        sp.id,
                        target.id,
                        unblocked,
                        new_score,
                        _bind_tier_label(new_score),
                    )
                )
            elif target.bind is not None and unblocked <= target.bind.score:
                b.ops.emit(
                    MentalResolved(
                        caster.id,
                        sp.id,
                        target.id,
                        unblocked,
                        target.bind.score,
                        "already bound stronger",
                    )
                )
            else:
                if target.bind is not None:
                    other = b.state.get(target.bind.caster_id)
                    b.ops.end_sustain(other, target.bind.sustain_id, "replaced", to_ready=False)
                # Ensure caster can still pay sustain + marginal surcharge after any echo/blocks.
                need = sp.sustain + _marginal_sustain_surcharge(b, caster)
                if caster.active and caster.stamina >= need:
                    entry = b.ops.sustain_spell(
                        caster, sp.id, sp.sustain, (target.id,), sprof.stat_value
                    )
                    new_score = min(12, unblocked)
                    b.ops.apply_bind(caster.id, entry.id, target, new_score)
                    if new_score >= 10:
                        b.ops.break_holds_by_spell(target, "bind_person")
                    b.ops.emit(
                        MentalResolved(
                            caster.id,
                            sp.id,
                            target.id,
                            unblocked,
                            new_score,
                            _bind_tier_label(new_score),
                        )
                    )
                else:
                    b.ops.emit(
                        MentalResolved(
                            caster.id, sp.id, target.id, unblocked, 0, "insufficient sustain"
                        )
                    )
            continue
        if cat_ver == "v0_14_0":
            threshold = 4 if unblocked >= 4 else (2 if unblocked >= 2 else 1)
        else:
            threshold = 5 if unblocked >= 5 else (3 if unblocked >= 3 else 1)
        if sp.id == "rebuke":
            if cat_ver == "v0_14_0":
                if threshold == 1:
                    b.ops.add_escalation(target, 1, source="rebuke", by=caster.id)
                    eff = "+1 escalation"
                elif threshold == 2:
                    b.ops.add_escalation(target, 2, source="rebuke", by=caster.id)
                    b.ops.break_holds_by_spell(target, "rebuke")
                    eff = "+2 escalation, holds broken"
                else:
                    b.ops.add_escalation(target, 3, source="rebuke", by=caster.id)
                    b.ops.break_holds_by_spell(target, "rebuke")
                    eff = "+3 escalation, holds broken"
            else:
                if threshold == 1:
                    b.ops.add_escalation(target, 1, source="rebuke", by=caster.id)
                    eff = "+1 escalation"
                elif threshold == 3:
                    b.ops.add_escalation(target, 2, source="rebuke", by=caster.id)
                    b.ops.break_holds_by_spell(target, "rebuke")
                    eff = "+2 escalation, holds broken"
                else:
                    b.ops.add_escalation(target, 2, source="rebuke", by=caster.id)
                    b.ops.break_holds_by_spell(target, "rebuke")
                    b.ops.apply_rebuke_no_free_move(caster.id, target)
                    eff = "+2 escalation, holds broken, no Free Movement next turn"
            b.ops.emit(MentalResolved(caster.id, sp.id, target.id, unblocked, threshold, eff))
        elif sp.id == "dazzling_rebuke":
            b.ops.break_holds_by_spell(target, "dazzling_rebuke")
            if threshold == 1:
                eff = "holds broken"
            elif threshold == 3:
                b.ops.apply_dazzling_rebuke(caster.id, target, persistent=False)
                eff = "holds broken, -1 MD/RD next attack"
            else:
                b.ops.apply_dazzling_rebuke(caster.id, target, persistent=True)
                eff = "holds broken, -1 MD/RD until end of next turn"
            b.ops.emit(MentalResolved(caster.id, sp.id, target.id, unblocked, threshold, eff))
        elif sp.id == "compel_step":
            if threshold == 1:
                eff = "forced move 1 sq"
                _apply_compel_step(b, caster, target, squares=1, provoke_oa=False)
            elif threshold in (2, 3):
                eff = "forced move 2 sq"
                _apply_compel_step(b, caster, target, squares=2, provoke_oa=False)
            else:
                eff = "forced 1-sq OA-provoking step"
                _apply_compel_step(b, caster, target, squares=1, provoke_oa=True)
            b.ops.emit(MentalResolved(caster.id, sp.id, target.id, unblocked, threshold, eff))


def _apply_compel_step(
    b: Battle,
    caster: CombatantState,
    target: CombatantState,
    *,
    squares: int,
    provoke_oa: bool,
) -> None:
    if b.field is None or not target.active or target.pos is None:
        return
    barriers = b.state.barrier_cells()
    for _ in range(squares):
        if not target.active or target.pos is None or b.outcome is not None:
            return
        occupied = frozenset(
            o.pos
            for o in b.state.combatants
            if o.pos is not None and (o.active or b.rules.grid.bodies_block_stop())
        )
        dests = tuple(
            cell
            for cell in neighbours(b.field, target.pos, b.rules.grid, barriers)
            if cell not in occupied and cell not in barriers
        )
        if not dests:
            return
        if (
            not provoke_oa
            and "stand_your_ground" in target.profile.abilities
            and abilities.window(
                b, target, "resist_forced_move", {"by": caster.id, "squares": 1}
            )
            == "stand_your_ground"
        ):
            return
        ans = b.broker.forced_move(
            ForcedMoveRequest(
                caster.id,
                b.observe(caster.id),
                b.context.path(),
                target.id,
                target.pos,
                dests,
                ability="compel_step",
                allow_pass=False,
                provokes_oa=provoke_oa,
            )
        )
        if isinstance(ans, ForceMove):
            if provoke_oa:
                # Provoke OAs from enemies threatening target's square before stepping.
                frm = target.pos
                threateners = b.arena.threatening(b.state, target, frm)
                oa_ctx = OAContext()
                for tid in threateners:
                    if not target.active or b.outcome is not None:
                        return
                    foe = b.state.get(tid)
                    if can_make_oa(b, foe, target, frm, oa_ctx):
                        opportunity_attack(b, foe, target, frm, oa_ctx)
                if not target.active or b.outcome is not None:
                    return
            b.ops.force_move(target, ans.dest, caster.id, allow_closer=True)


def cast_spell(
    b: Battle, caster: CombatantState, cmd: CastSpell, *, on_turn: bool = True
) -> None:
    """Execute a validated CastSpell command (Packet 0.14.0)."""
    sprof = caster.profile.spell(cmd.spell)
    if sprof is None or not caster.active:
        return
    sp = COMBAT_SPELLS[cmd.spell]
    aims = cmd.aims if sp.uses_aim else 0
    steps = cmd.steps if sp.variable_steps else sp.actions
    extra_sustain = (
        (len(cmd.targets) - 1) * sp.sustain_extra_per_target
        if sp.id == "bless" and len(cmd.targets) > 1
        else 0
    )
    echo_cost = 2 if cmd.echo_target is not None else 0
    step = b.rules.resources.sustain_escalation_step()
    if sp.id == "bind_person":
        raw_tgts = (cmd.targets[0], cmd.echo_target) if cmd.echo_target else (cmd.targets[0],)
        new_binds = sum(1 for tid in raw_tgts if _find_existing_bind(caster, tid) is None)
        next_sur = sustain_surcharge_for_count(len(caster.sustained) + new_binds, step)
        total_sustain = new_binds * sp.sustain + max(0, next_sur - caster.sustain_surcharge)
    elif sp.sustain > 0:
        marg_sur = _marginal_sustain_surcharge(b, caster)
        total_sustain = sp.sustain + extra_sustain + marg_sur
    else:
        total_sustain = 0
    spend_sustain = sp.sustain + extra_sustain
    adv = not (on_turn and sp.free_escalation_once_turn and not caster.misty_step_free_used)
    start_loadout = caster.loadout
    with b.context.frame(f"spell {caster.id} {sp.id}"):
        # Step 1: Point-blank OAs at declaration for ranged & 2H spells before paying!
        if sp.provokes_oa and b.field is not None and caster.pos is not None:
            point_blank_oas(b, caster)
            if not caster.active or b.outcome is not None:
                b.ops.emit(SpellCancelled(caster.id, sp.id, "downed by point-blank OA"))
                return
            if caster.gear.casting_free_hands < sp.hands or (
                sp.range_kind == "band" and caster.loadout != start_loadout
            ):
                b.ops.emit(SpellCancelled(caster.id, sp.id, "drew a weapon"))
                return
            if (
                _spell_quote(
                    b,
                    caster,
                    sp,
                    steps=steps,
                    aims=aims,
                    sustain=total_sustain + echo_cost,
                    on_turn=on_turn,
                )
                is None
            ):
                b.ops.emit(SpellCancelled(caster.id, sp.id, "unaffordable after point-blank OA"))
                return
        # Step 2: Pay spent stamina (+ optional Phantasmal Echo +2; Sustain checked against ready).
        waived = 0 if not adv else _abj_waived(caster, sp, steps + aims)
        quote = b.pricing.spell_cast(
            steps,
            sp.base_per_action,
            caster.trackers,
            caster.stamina,
            armor_shortfall=caster.gear.armor_action_extra + caster.bind_action_extra,
            armor_spell_tax=caster.gear.spell_armor_tax,
            sustain=total_sustain + echo_cost,
            advance_escalation=adv,
            waived_escalation=waived,
            aims=aims,
        )
        b.ops.spend(caster, quote, "spell")
        if waived > 0:
            b.ops.mark_abj_free_esc(caster, waived)
        if echo_cost > 0:
            b.ops.spend(caster, Quote((echo_cost,), Track.NONE), "phantasmal_echo")
        if on_turn and sp.free_escalation_once_turn and not caster.misty_step_free_used:
            b.ops.mark_misty_step_free(caster)
        b.ops.use_weapon(caster)  # casting counts as acting/using hands (closes free draws)
        decl_targets: tuple[str, ...]
        if cmd.echo_target is not None:
            decl_targets = (cmd.targets[0], cmd.echo_target)
        else:
            decl_targets = cmd.split_targets if cmd.split_targets else cmd.targets
        b.ops.emit(
            SpellDeclared(
                caster.id,
                sp.id,
                decl_targets,
                steps + aims,
                quote.total + echo_cost,
                spend_sustain,
                cmd.center,
                aims=aims,
            )
        )
        # Step 3: Spellbreak reaction window (for offensive/targeted spells with a Defense).
        sb_targets = (
            _aoe_affected_ids(b, caster, cmd, sp)
            if sp.aoe_kind in ("3x3", "burst1", "cone3", "line6")
            else decl_targets
        )
        spellbreak_bonus = (
            offer_spellbreak(b, caster, sp.id, sb_targets, center=cmd.center)
            if sp.defense != "none"
            else 0
        )
        if b.outcome is not None:
            return
        # Step 4: Dispatch by spell effect!
        if sp.teleport_range > 0:
            assert cmd.center is not None
            _resolve_teleport(b, caster, cmd.center, on_turn=on_turn)
            return
        if sp.id == "stone_pillar":
            assert cmd.center is not None
            b.ops.sustain_spell(
                caster,
                sp.id,
                spend_sustain,
                (),
                sprof.stat_value,
                barrier_cells=(cmd.center,),
                barrier_hp=sp.barrier_hp,
                barrier_armor=sp.barrier_armor,
            )
            return
        if sp.id == "mage_ward":
            tid = cmd.targets[0]
            abj_ally = (
                b.rules.resources.spell_catalog_version() == "all"
                and tid != caster.id
                and "abjuration_specialist" in caster.profile.abilities
            )
            b.ops.sustain_spell(
                caster,
                sp.id,
                spend_sustain,
                (tid,),
                sprof.stat_value,
                abjurer_ally_ward=abj_ally,
            )
            return
        if sp.id == "warding_shell":
            b.ops.sustain_spell(caster, sp.id, spend_sustain, cmd.targets, sprof.stat_value)
            return
        if sp.id == "bless":
            b.ops.sustain_spell(caster, sp.id, spend_sustain, cmd.targets, sprof.stat_value)
            return
        if sp.id == "force_wall":
            b.ops.sustain_spell(
                caster,
                sp.id,
                spend_sustain,
                (),
                sprof.stat_value,
                barrier_cells=cmd.wall_cells,
                barrier_hp=sp.barrier_hp,
                barrier_armor=sp.barrier_armor,
            )
            return
        if sp.id in ("aura_of_protection", "spirit_guardians"):
            b.ops.sustain_spell(caster, sp.id, spend_sustain, (), sprof.stat_value)
            return
        if sp.id == "guiding_ward":
            b.ops.apply_guiding_ward(caster.id, b.state.get(cmd.targets[0]))
            return
        if sp.id == "bolster_resolve":
            b.ops.apply_bolster_resolve(caster.id, b.state.get(cmd.targets[0]))
            return
        if sp.defense == "mental":
            tgts = tuple(b.state.get(tid) for tid in decl_targets)
            _resolve_mental_spell(
                b,
                caster,
                tgts,
                sp,
                sprof,
                spellbreak_bonus=spellbreak_bonus,
            )
            return
        bless = bless_damage_bonus(b.state, caster)
        # Single-target Aim-based ranged spells (Fire Bolt).
        if sp.uses_aim:
            target = b.state.get(cmd.targets[0])
            wp = aimed_spell_weapon_profile(sp, sprof, bless)
            dist = (
                distance(caster.pos, target.pos, b.rules.grid)
                if (b.field is not None and caster.pos is not None and target.pos is not None)
                else 1
            )
            band = b.rules.ranged.band(dist, (), sprof.band_width)
            rolled = roll_shot(
                wp,
                aims,
                caster.gear.attributes.FIN,
                band,
                b.rules,
                b.dice.dice("attack"),
                pinpoint_aim=("pinpoint_aim" in caster.profile.abilities and sp.aoe_kind is None),
            )
            pen = _band_penalty(b, caster, target.pos, sprof.band_width)
            atk = replace(rolled, penalty=rolled.penalty + pen) if pen > 0 else rolled
            faces = tuple(f for st in atk.steps for f in st.faces)
            b.ops.emit(AttackRolled(caster.id, faces, atk.total, atk.crit_dice))
            _resolve_damage_spell_on_target(
                b,
                caster,
                target,
                sp,
                atk,
                use_melee=False,
                allow_dive=True,
                spellbreak_bonus=spellbreak_bonus,
            )
            return
        # Single-target variable-step ranged spells (Acid Bolt).
        if sp.variable_steps:
            target = b.state.get(cmd.targets[0])
            dice = tuple(Dice(d.count * steps, d.size) for d in sp.dice)
            flat = sp.flat * steps + sprof.stat_value + bless
            pen = _band_penalty(b, caster, target.pos, sprof.band_width)
            atk = _roll_spell_dice(b, dice, flat, sprof.crit_widen, allow_crit=True)
            if pen > 0:
                atk = replace(atk, penalty=pen)
            b.ops.emit(AttackRolled(caster.id, atk.steps[0].faces, atk.total, atk.crit_dice))
            _resolve_damage_spell_on_target(
                b,
                caster,
                target,
                sp,
                atk,
                use_melee=False,
                allow_dive=True,
                spellbreak_bonus=spellbreak_bonus,
            )
            return
        # Scorching Ray: concentrated or split across 3 rays.
        if sp.id == "scorching_ray":
            if cmd.split_targets:
                for idx, tid in enumerate(cmd.split_targets):
                    if b.outcome is not None:
                        break
                    target = b.state.get(tid)
                    if not target.active:
                        continue
                    stat_add = sprof.stat_value if idx == cmd.stat_ray else 0
                    bless_add = bless if idx == 0 else 0
                    pen = _band_penalty(b, caster, target.pos, sprof.band_width)
                    atk = _roll_spell_dice(
                        b,
                        (Dice(1, 6),),
                        1 + stat_add + bless_add,
                        sprof.crit_widen,
                        allow_crit=True,
                    )
                    if pen > 0:
                        atk = replace(atk, penalty=pen)
                    b.ops.emit(
                        AttackRolled(caster.id, atk.steps[0].faces, atk.total, atk.crit_dice)
                    )
                    _resolve_damage_spell_on_target(
                        b,
                        caster,
                        target,
                        sp,
                        atk,
                        use_melee=False,
                        allow_dive=True,
                        spellbreak_bonus=spellbreak_bonus,
                    )
                return
            target = b.state.get(cmd.targets[0])
            pen = _band_penalty(b, caster, target.pos, sprof.band_width)
            atk = _roll_spell_dice(
                b, sp.dice, sp.flat + sprof.stat_value + bless, sprof.crit_widen, allow_crit=True
            )
            if pen > 0:
                atk = replace(atk, penalty=pen)
            b.ops.emit(AttackRolled(caster.id, atk.steps[0].faces, atk.total, atk.crit_dice))
            _resolve_damage_spell_on_target(
                b,
                caster,
                target,
                sp,
                atk,
                use_melee=False,
                allow_dive=True,
                spellbreak_bonus=spellbreak_bonus,
            )
            return
        # Single-target fixed-action damage spells (Sacred Flame, Radiant Smite, Guiding Bolt).
        if sp.aoe_kind is None:
            target = b.state.get(cmd.targets[0])
            use_melee = sp.defense == "melee"
            pen = 0 if use_melee else _band_penalty(b, caster, target.pos, sprof.band_width)
            atk = _roll_spell_dice(
                b, sp.dice, sp.flat + sprof.stat_value + bless, sprof.crit_widen, allow_crit=True
            )
            if pen > 0:
                atk = replace(atk, penalty=pen)
            b.ops.emit(AttackRolled(caster.id, atk.steps[0].faces, atk.total, atk.crit_dice))
            injury = _resolve_damage_spell_on_target(
                b,
                caster,
                target,
                sp,
                atk,
                use_melee=use_melee,
                allow_dive=not use_melee,
                spellbreak_bonus=spellbreak_bonus,
            )
            if sp.id == "guiding_bolt" and injury >= 1 and target.active:
                b.ops.apply_guiding_bolt_mark(caster.id, target)
            return
        # AoE Evocation spells: Burning Hands, Thunderwave, Lightning Line, Fireball,
        # Shatterburst, Flashfire.
        _resolve_aoe_spell(b, caster, cmd, sp, sprof, bless, spellbreak_bonus)


def _band_penalty(b: Battle, caster: CombatantState, dest: Cell | None, band_width: int) -> int:
    if band_width <= 0 or b.field is None or caster.pos is None or dest is None:
        return 0
    dist = distance(caster.pos, dest, b.rules.grid)
    pen = b.rules.ranged.range_penalty(dist, band_width)
    if pen > 0:
        band = b.rules.ranged.band(dist, (), band_width)
        b.ops.emit(RangePenalized(caster.id, f"{dest[0]},{dest[1]}", dist, band, pen))
    return pen


def _resolve_aoe_spell(
    b: Battle,
    caster: CombatantState,
    cmd: CastSpell,
    sp: CombatSpellDef,
    sprof: SpellProfile,
    bless: int,
    spellbreak_bonus: int,
) -> None:
    barriers = b.state.barrier_cells()
    if b.field is None or caster.pos is None:
        affected = [o for o in b.state.enemies_of(caster) if o.active]
        cells_set: frozenset[Cell] | None = None
        cover_origin: Cell | None = None
        push_origin: Cell | None = None
        pen = 0
    else:
        if sp.aoe_kind == "3x3":
            assert cmd.center is not None
            cells = area_3x3(b.field, cmd.center, barriers=barriers)
            cover_origin = cmd.center
            push_origin = cmd.center
            pen = _band_penalty(b, caster, cmd.center, sprof.band_width)
        elif sp.aoe_kind == "burst1":
            cells = burst_1(b.field, caster.pos, barriers=barriers)
            cover_origin = caster.pos
            push_origin = caster.pos
            pen = 0
        elif sp.aoe_kind == "cone3":
            assert cmd.direction is not None
            cells = cone_3(b.field, caster.pos, cmd.direction, b.rules.grid, barriers=barriers)
            cover_origin = caster.pos
            push_origin = caster.pos
            pen = 0
        else:  # line6
            assert cmd.line_target is not None
            cells = line_6(b.field, caster.pos, cmd.line_target, b.rules.grid, barriers=barriers)
            cover_origin = caster.pos
            push_origin = caster.pos
            pen = 0
        cells_set = frozenset(cells)
        order = b.state.order or tuple(c.id for c in b.state.combatants)
        affected = [
            b.state.get(cid)
            for cid in order
            if b.state.get(cid).active
            and b.state.get(cid).pos in cells_set
            and (sp.hits_allies or b.state.get(cid).team != caster.team)
        ]
    aoe_widen = sprof.crit_widen if b.rules.crit.allows_aoe_damage_widen() else 0
    atk = _roll_spell_dice(
        b, sp.dice, sp.flat + sprof.stat_value + bless, aoe_widen, allow_crit=True
    )
    if pen > 0:
        atk = replace(atk, penalty=pen)
    has_evoker = sp.school == "evocation" and "evocation_specialist" in caster.profile.abilities
    evoker_set = set(cmd.evoker_protect) if has_evoker else set()
    for target in affected:
        if b.outcome is not None or not target.active:
            continue
        is_prot = has_evoker and target.id in evoker_set
        atk_t = (
            replace(atk, steps=tuple(StepRoll(st.faces, st.total, 0) for st in atk.steps))
            if is_prot
            else atk
        )
        b.ops.emit(AttackRolled(caster.id, atk_t.steps[0].faces, atk_t.total, atk_t.crit_dice))
        ev_bonus = caster.gear.attributes.INT if is_prot else 0
        injury = _resolve_damage_spell_on_target(
            b,
            caster,
            target,
            sp,
            atk_t,
            use_melee=False,
            allow_dive=True,
            aoe_cells=cells_set,
            cover_origin=cover_origin,
            evoker_bonus=ev_bonus,
            spellbreak_bonus=spellbreak_bonus,
        )
        if sp.push_on_hp_loss > 0 and injury >= 1 and target.active and push_origin is not None:
            _push_away_1sq(b, caster, target, push_origin, sp.id)


def trigger_spirit_guardians(b: Battle, target: CombatantState) -> None:
    """Trigger any active enemy Spirit Guardians (Aura 2) overlapping `target` once per turn
    (at start of target's turn, or first time on its turn it enters within 2 sq)."""
    if not b.rules.resources.allows_spells() or not target.active or b.outcome is not None:
        return
    sp = COMBAT_SPELLS["spirit_guardians"]
    for caster, sustain in active_spirit_guardians(b.state, b.field, b.rules.grid, target):
        if b.outcome is not None or not target.active:
            return
        if sustain.id in target.spirit_guardians_hit_turn:
            continue
        b.ops.mark_spirit_guardians_hit(target, sustain.id)
        sprof = caster.profile.spell("spirit_guardians")
        widen = sprof.crit_widen if sprof is not None else 0
        bless = bless_damage_bonus(b.state, caster)
        atk = _roll_spell_dice(
            b, sp.dice, sp.flat + sustain.stat_value + bless, widen, allow_crit=True
        )
        with b.context.frame(f"spirit_guardians {caster.id} -> {target.id}"):
            b.ops.emit(AttackRolled(caster.id, atk.steps[0].faces, atk.total, atk.crit_dice))
            _resolve_damage_spell_on_target(
                b,
                caster,
                target,
                sp,
                atk,
                use_melee=False,
                allow_dive=False,
            )


def apply_precast_spells(b: Battle) -> None:
    """Activate optional `Entrant.precast_spells` sustained wards before round 1 (deducting
    Sustain + multi-sustain surcharge from starting ready stamina at escalation 0; Packet 0.14.0:
    Magic). Entries accept `"spell_id"` or `"spell_id:target_id"` for ally-targetable wards."""
    if not b.rules.resources.allows_spells():
        return
    for entrant in b.entrants:
        if not entrant.precast_spells:
            continue
        caster = b.state.get(entrant.id)
        cat_ver = b.rules.resources.spell_catalog_version()
        for raw_entry in entrant.precast_spells:
            sid, _, raw_target = raw_entry.partition(":")
            mode = precast_mode_for(sid, cat_ver)
            if mode == "none":
                continue
            sp = COMBAT_SPELLS[sid]
            sprof = caster.profile.spell(sid)
            if sprof is None:
                continue
            marg_sur = _marginal_sustain_surcharge(b, caster)
            targets: tuple[str, ...] = ()
            cost = sp.sustain
            abj_ally = False
            if mode == "self":
                targets = (caster.id,)
            elif mode == "ally":
                if raw_target:
                    tgt = next((o for o in b.state.combatants if o.id == raw_target), None)
                    if tgt is None or not tgt.active or tgt.team != caster.team:
                        continue
                    targets = (tgt.id,)
                else:
                    targets = (caster.id,)
                abj_ally = (
                    sp.id == "mage_ward"
                    and cat_ver == "all"
                    and targets[0] != caster.id
                    and "abjuration_specialist" in caster.profile.abilities
                )
            elif sp.id == "bless":
                allies = [
                    o.id
                    for o in b.state.combatants
                    if o.active and o.team == caster.team and _in_range(b, caster, o, 4)
                ]
                if raw_target and raw_target in allies:
                    allies = [raw_target, *(aid for aid in allies if aid != raw_target)]
                max_n = 1 + min(
                    odd_count(sprof.stat_value),
                    max(
                        0,
                        (caster.stamina - sp.sustain - marg_sur) // sp.sustain_extra_per_target,
                    ),
                )
                chosen = tuple(allies[:max_n]) if allies else (caster.id,)
                targets = chosen
                cost = sp.sustain + (len(chosen) - 1) * sp.sustain_extra_per_target
            elif sp.id in ("aura_of_protection", "spirit_guardians"):
                targets = ()
            else:
                continue
            if any(s.spell_id == sp.id and s.targets == targets for s in caster.sustained):
                continue
            if caster.stamina < cost + marg_sur:
                continue
            b.ops.sustain_spell(
                caster,
                sp.id,
                cost,
                targets,
                sprof.stat_value,
                abjurer_ally_ward=abj_ally,
            )
