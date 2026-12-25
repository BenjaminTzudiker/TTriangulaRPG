"""Utility-based caster policy for TacticalAgent & ScriptedAgent (Packet v0.14.0).

Evaluates spells using exact mean rolls and the shared block solver (`best_block` /
`best_mental_block`) so Wizard and Cleric agents make sensible tactical decisions across all
25 combat spells, sustains, AoEs, Force Walls, and Step-4 / Spellbreak reactions.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction

from stamina_engine.agents.decisions import (
    AbilityRequest,
    CastSpell,
    CombatantView,
    Draw,
    EndTurn,
    Move,
    MoveOptions,
    Pass,
    SpellOption,
    SustainKeep,
    SustainKeepRequest,
    TurnAnswer,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.grid_view import Board, block_score
from stamina_engine.analysis.ranged import respond as ranged_respond
from stamina_engine.analysis.ranged import shot as ranged_shot_dist
from stamina_engine.core.errors import Unaffordable
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.los import Cover
from stamina_engine.model.derive import aimed_spell_weapon_profile
from stamina_engine.rules.block_solver import best_block, best_mental_block
from stamina_engine.rules.pricing import FRESH, Pricing
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import COMBAT_SPELLS
from stamina_engine.spells.geometry import (
    CONE_DIRECTIONS,
    area_3x3,
    burst_1,
    cone_3,
    line_6,
    wall_cells_valid,
)

cites = ("Packet: Magic", "Packet: Spells", "Packet: Mental Defense")


def is_caster(me: CombatantView) -> bool:
    return bool(me.profile.spells)


def is_frontline_caster(me: CombatantView) -> bool:
    """Martial/caster gishes or battle-clerics carrying a non-dagger melee weapon.
    Pure casters holding a defensive dagger for MD 3 remain backline casters."""
    if set(me.profile.abilities) & {"fighter_core", "rogue_core", "barbarian_core", "monk_core"}:
        return True
    w = me.gear.weapon
    return w is not None and not w.ranged and w.name not in ("unarmed", "dagger")


def _already_sustaining(me: CombatantView, spell_id: str, target_id: str | None = None) -> bool:
    for s in me.sustained:
        if s.spell_id == spell_id and (target_id is None or target_id in s.targets):
            return True
    return False


def _target_has_sustain(obs_views: tuple[CombatantView, ...], spell_id: str, tid: str) -> bool:
    for v in obs_views:
        if v.status != "active":
            continue
        for s in v.sustained:
            if s.spell_id == spell_id and not s.suppressed and tid in s.targets:
                return True
    return False


def _bless_bonus_view(obs_views: tuple[CombatantView, ...], tid: str) -> int:
    best = 0
    for v in obs_views:
        if v.status != "active":
            continue
        for s in v.sustained:
            if s.spell_id == "bless" and not s.suppressed and tid in s.targets:
                best = max(best, max(2, s.stat_value))
    return best


def _eff_armor_view(all_views: tuple[CombatantView, ...], v: CombatantView) -> int:
    arm = v.gear.armor
    if arm < 1 and _target_has_sustain(all_views, "mage_ward", v.id):
        return 1
    return arm


def _eff_def_view(all_views: tuple[CombatantView, ...], v: CombatantView) -> tuple[int, int, int]:
    md = v.gear.melee_defense
    rd = v.gear.ranged_defense
    mental = v.gear.mental_defense
    if _target_has_sustain(all_views, "warding_shell", v.id):
        md += 1
        rd += 1
        mental += 1
    if _target_has_sustain(all_views, "bless", v.id):
        mental += 1
    if v.guiding_ward:
        md += 2
        rd += 2
        mental += 2
    if v.guiding_bolt_marked:
        md -= 1
        rd -= 1
        mental -= 1
    if v.dazzling_rebuke:
        md -= 1
        rd -= 1
    if v.bolster_resolve:
        mental += 1
    return max(0, md), max(0, rd), max(0, mental)


def _damage_value_on(
    mean_dmg_x2: int,
    piercing: int,
    target: CombatantView,
    all_views: tuple[CombatantView, ...],
    rules: RuleSet,
    w: Fraction,
    *,
    use_melee: bool = False,
    cover_bonus: int = 0,
    extra_def: int = 0,
    crit_bonus_x2: int = 0,
) -> Fraction:
    """Expected tactical pressure (w*injury + 1.25*block_stamina + kill bonus) of `mean_dmg_x2/2`.
    Averages floor and ceil so half-integer die means (1d6 = 3.5) aren't truncated down."""
    md, rd, _ = _eff_def_view(all_views, target)
    defense = (md if use_melee else rd + cover_bonus) + extra_def
    armor = max(0, _eff_armor_view(all_views, target) - piercing)
    total_x2 = max(0, mean_dmg_x2 + crit_bonus_x2)
    lo = total_x2 // 2
    hi = (total_x2 + 1) // 2

    def _one(dmg: int) -> Fraction:
        blk = best_block(
            dmg,
            0,
            defense,
            armor,
            target.stamina,
            target.hp,
            rules,
            w,
            ranged=not use_melee,
        )
        down_bonus = 8 * w if blk.incapacitated else Fraction(0)
        return w * blk.injury + Fraction(5, 4) * blk.cost + down_bonus

    if lo == hi:
        return _one(lo)
    return (_one(lo) + _one(hi)) / 2


def _score_best_cast(
    board: Board | None,
    request: TurnCommand,
    rules: RuleSet,
    w: Fraction,
) -> tuple[Fraction, CastSpell] | None:
    """Score all affordable on-turn spells and return `(net_score, CastSpell)` or None."""
    obs = request.observation
    me = obs.me
    all_views = (me, *obs.others)
    enemies = [v for v in obs.enemies() if v.status == "active"]
    allies = [v for v in all_views if v.team == me.team and v.status == "active"]
    if not enemies or not request.spells:
        return None
    pricing = Pricing(rules)
    has_evoker = "evocation_specialist" in me.profile.abilities
    has_rxn = any(s.id in ("arcane_shield", "spellbreak") for s in me.profile.spells)
    # Escalation lingers through off-turn reactions (Arcane Shield / Spellbreak)!
    esc_weight = Fraction(1) if has_rxn else Fraction(1, 2)
    bless_add = _bless_bonus_view(all_views, me.id)
    already_acted = me.trackers is not None and me.trackers.actions_this_turn > 0
    threateners = (
        frozenset(board.threatening(me.pos))
        if (board is not None and me.pos is not None)
        else frozenset()
    )
    oa_pen = (
        sum(
            (board.oa_value(obs.view(tid), me.pos, w) for tid in threateners),
            Fraction(0),
        )
        if (board is not None and me.pos is not None and threateners)
        else Fraction(0)
    )
    best: tuple[Fraction, CastSpell] | None = None

    def _consider(score: Fraction, cmd: CastSpell) -> None:
        nonlocal best
        if score > 0 and (best is None or score > best[0]):
            best = (score, cmd)

    for opt in request.spells:
        sp = COMBAT_SPELLS[opt.spell]
        sprof = me.profile.spell(sp.id)
        if sprof is None:
            continue
        if already_acted and sp.defense == "none":
            continue  # at most one non-offensive buff/ward per turn
        oa_tax = oa_pen if sp.provokes_oa else Fraction(0)
        esc_tax = (
            esc_weight * max(0, opt.quote.advances - 1) if opt.quote.advances > 1 else Fraction(0)
        )
        cost_tax = Fraction(opt.quote.total) + esc_tax + oa_tax
        rem_after = me.stamina - opt.quote.total - opt.sustain

        # --- Teleport spells (Flicker, Misty Step) ---
        if sp.teleport_range > 0:
            if board is None or me.pos is None or not opt.centers:
                continue
            if threateners and rem_after >= 2:
                safest = max(
                    opt.centers,
                    key=lambda cell: (
                        -len(board.threatening(cell)),
                        min(
                            (distance(cell, e.pos, rules.grid) for e in enemies if e.pos),
                            default=0,
                        ),
                    ),
                )
                if not board.threatening(safest):
                    _consider(Fraction(6) - cost_tax, CastSpell(sp.id, center=safest))
            continue

        # --- Stone Pillar (1-sq conjured cover) ---
        if sp.id == "stone_pillar":
            if (
                rem_after < 4
                or board is None
                or me.pos is None
                or threateners
                or _already_sustaining(me, "stone_pillar")
                or not opt.centers
            ):
                continue
            nearest_e = min(
                (e for e in enemies if e.pos is not None),
                key=lambda e: distance(me.pos, e.pos, rules.grid),  # type: ignore[arg-type]
                default=None,
            )
            if nearest_e is not None and nearest_e.pos is not None:
                best_c = min(
                    opt.centers,
                    key=lambda c: abs(distance(me.pos, c, rules.grid) - 2)  # type: ignore[arg-type]
                    + distance(c, nearest_e.pos, rules.grid),  # type: ignore[arg-type]
                )
                _consider(
                    Fraction(8) - cost_tax - Fraction(opt.sustain, 2),
                    CastSpell(sp.id, center=best_c),
                )
            continue

        # --- Sustained buffs / auras ---
        if sp.id == "mage_ward":
            if rem_after < 4:
                continue
            for tid in opt.targets:
                tv = obs.view(tid)
                if _eff_armor_view(all_views, tv) >= 1:
                    continue
                val = Fraction(9 if tv.id == me.id else 7) - cost_tax - Fraction(opt.sustain, 2)
                _consider(val, CastSpell(sp.id, targets=(tid,)))
            continue
        if sp.id == "warding_shell":
            if rem_after < 4:
                continue
            for tid in opt.targets:
                if _target_has_sustain(all_views, "warding_shell", tid):
                    continue
                val = Fraction(10 if tid == me.id else 9) - cost_tax - Fraction(opt.sustain, 2)
                _consider(val, CastSpell(sp.id, targets=(tid,)))
            continue
        if sp.id == "bless":
            if rem_after < 3 or _already_sustaining(me, "bless"):
                continue
            # Prefer allies with weapon attacks / offensive spells who aren't blessed yet.
            cands = [
                obs.view(tid)
                for tid in opt.targets
                if not _target_has_sustain(all_views, "bless", tid)
            ]
            if not cands:
                continue
            cands.sort(key=lambda v: (v.id != me.id, -v.stamina))
            chosen = tuple(v.id for v in cands[: opt.max_targets])
            extra_sust = (len(chosen) - 1) * sp.sustain_extra_per_target
            if me.stamina - opt.quote.total - opt.sustain - extra_sust < 3:
                chosen = (chosen[0],)
                extra_sust = 0
            bless_dmg = max(2, sprof.stat_value)
            val = (
                Fraction((4 + bless_dmg) * len(chosen))
                - cost_tax
                - Fraction(opt.sustain + extra_sust, 2)
            )
            _consider(val, CastSpell(sp.id, targets=chosen))
            continue
        if sp.id == "aura_of_protection":
            if rem_after < 4 or _already_sustaining(me, "aura_of_protection"):
                continue
            near_allies = sum(
                1
                for a in allies
                if board is None
                or (
                    me.pos is not None
                    and a.pos is not None
                    and distance(me.pos, a.pos, rules.grid) <= 2
                )
            )
            if near_allies >= 2 or (near_allies >= 1 and len(allies) == 1):
                val = Fraction(5 + 4 * near_allies) - cost_tax - Fraction(opt.sustain, 2)
                _consider(val, CastSpell(sp.id))
            continue
        if sp.id == "spirit_guardians":
            if rem_after < 4 or _already_sustaining(me, "spirit_guardians"):
                continue
            near_foes = sum(
                1
                for e in enemies
                if board is None
                or (
                    me.pos is not None
                    and e.pos is not None
                    and distance(me.pos, e.pos, rules.grid) <= 4
                )
            )
            if near_foes >= 1:
                val = Fraction(8 + 5 * near_foes) - cost_tax - Fraction(opt.sustain, 2)
                _consider(val, CastSpell(sp.id))
            continue
        if sp.id == "guiding_ward":
            if rem_after < 3:
                continue
            for tid in opt.targets:
                tv = obs.view(tid)
                if tv.guiding_ward:
                    continue
                pressured = tv.hp < tv.profile.hp_max or tv.stamina <= tv.max_stamina // 2
                if pressured:
                    _consider(Fraction(6) - cost_tax, CastSpell(sp.id, targets=(tid,)))
            continue
        if sp.id == "bolster_resolve":
            if rem_after < 3:
                continue
            for tid in opt.targets:
                tv = obs.view(tid)
                if tv.stamina <= tv.max_stamina // 2:
                    _consider(Fraction(5) - cost_tax, CastSpell(sp.id, targets=(tid,)))
            continue
        if sp.id == "force_wall":
            if (
                rem_after < 4
                or board is None
                or me.pos is None
                or threateners
                or _already_sustaining(me, "force_wall")
            ):
                continue
            wall = _pick_force_wall(board, me, enemies, rules)
            if wall is not None:
                val = Fraction(14) - cost_tax - Fraction(opt.sustain, 2)
                _consider(val, CastSpell(sp.id, wall_cells=wall))
            continue

        # --- Mental Defense spells ---
        if sp.defense == "mental":
            mean_m_x2 = sum(d.mean_x2 for d in sp.dice) + 2 * (sp.flat + sprof.stat_value)
            mean_m = (mean_m_x2 + 1) // 2
            for tid in opt.targets:
                tv = obs.view(tid)
                _, _, mdef = _eff_def_view(all_views, tv)
                has_holds = bool(tv.holds) or tv.reach_hold > 0 or bool(tv.sustained)
                blk = best_mental_block(
                    mean_m,
                    mdef,
                    tv.gear.mental_armor,
                    tv.stamina,
                    rules,
                    sp.id,
                    has_holds=has_holds,
                )
                # Value = defender's block stamina + residual mental penalty (armor bypass).
                val = Fraction(5, 4) * blk.score - cost_tax
                if has_holds and sp.id in ("rebuke", "dazzling_rebuke"):
                    val += Fraction(3)
                if _eff_armor_view(all_views, tv) >= 2 and tv.gear.mental_armor == 0:
                    val += Fraction(2)
                if sp.id == "bind_person":
                    if 0 < tv.bind_score < 10:
                        val += Fraction(4)
                    elif tv.bind_score >= 10:
                        continue
                echo_tid: str | None = None
                if opt.can_echo and tv.pos is not None:
                    for t2_id in opt.targets:
                        if t2_id == tid:
                            continue
                        t2v = obs.view(t2_id)
                        if (
                            t2v.pos is not None
                            and distance(tv.pos, t2v.pos, rules.grid) <= opt.echo_range
                        ):
                            if sp.id == "bind_person" and t2v.bind_score >= 10:
                                continue
                            echo_tid = t2_id
                            val += Fraction(4)
                            break
                _consider(val, CastSpell(sp.id, targets=(tid,), echo_target=echo_tid))
            continue

        # --- Aim-based single-target ranged spells (Fire Bolt) ---
        if sp.uses_aim:
            wp = aimed_spell_weapon_profile(sp, sprof, bless_add)
            for tid in opt.targets:
                tv = obs.view(tid)
                in_melee = tv.id in threateners
                cov_b = (
                    0
                    if in_melee
                    else _cover_bonus_for(board, me, tv, rules, ignores_cover=sp.ignores_cover)
                )
                md_t, rd_t, _ = _eff_def_view(all_views, tv)
                defense = md_t if in_melee else rd_t + cov_b
                armor = max(0, _eff_armor_view(all_views, tv) - sp.piercing)
                pen = _band_pen_for(board, me.pos, tv.pos, sprof.band_width, rules)
                for k in range(0, min(opt.max_aims, 3) + 1):
                    q = pricing.spell_cast(
                        sp.actions,
                        sp.base_per_action,
                        me.trackers or FRESH,
                        armor_shortfall=me.gear.armor_action_extra,
                        armor_spell_tax=me.gear.spell_armor_tax,
                        aims=k,
                    )
                    if q.total > me.stamina:
                        break
                    joint = ranged_shot_dist(
                        wp,
                        k,
                        me.gear.attributes.FIN,
                        "band 1",
                        rules,
                        pen,
                        pinpoint_aim=(
                            "pinpoint_aim" in me.profile.abilities and sp.aoe_kind is None
                        ),
                    )
                    resp = ranged_respond(joint, defense, armor, tv.stamina, tv.hp, rules, w)
                    press = w * resp.injury + Fraction(5, 4) * resp.stamina + 8 * w * resp.p_down
                    low_res = me.stamina - q.total < 3 and press < 8 * w
                    reserve_pen = Fraction(3) if low_res else Fraction(0)
                    e_tax = esc_weight * max(0, q.advances - 1) if q.advances > 1 else Fraction(0)
                    val = press - Fraction(q.total) - e_tax - oa_tax - reserve_pen
                    _consider(val, CastSpell(sp.id, targets=(tid,), aims=k))
            continue

        # --- Variable-step single-target spells (Acid Bolt) ---
        if sp.variable_steps:
            for tid in opt.targets:
                tv = obs.view(tid)
                in_melee = tv.id in threateners
                cov_b = (
                    0
                    if in_melee
                    else _cover_bonus_for(board, me, tv, rules, ignores_cover=sp.ignores_cover)
                )
                pen = _band_pen_for(board, me.pos, tv.pos, sprof.band_width, rules)
                for k in range(1, min(opt.max_steps, 4) + 1):
                    q = pricing.spell_cast(
                        k,
                        sp.base_per_action,
                        me.trackers or FRESH,
                        armor_shortfall=me.gear.armor_action_extra,
                        armor_spell_tax=me.gear.spell_armor_tax,
                    )
                    if q.total > me.stamina:
                        break
                    mean_d_x2 = max(
                        0,
                        k * (sum(d.mean_x2 for d in sp.dice) + 2 * sp.flat)
                        + 2 * (sprof.stat_value + bless_add - pen),
                    )
                    press = _damage_value_on(
                        mean_d_x2,
                        sp.piercing,
                        tv,
                        all_views,
                        rules,
                        w,
                        use_melee=in_melee,
                        cover_bonus=cov_b,
                        crit_bonus_x2=k,
                    )
                    low_res = me.stamina - q.total < 3 and press < 8 * w
                    reserve_pen = Fraction(3) if low_res else Fraction(0)
                    e_tax = esc_weight * max(0, q.advances - 1) if q.advances > 1 else Fraction(0)
                    val = press - Fraction(q.total) - e_tax - oa_tax - reserve_pen
                    _consider(val, CastSpell(sp.id, targets=(tid,), steps=k))
            continue

        # --- Scorching Ray ---
        if sp.id == "scorching_ray":
            mean_conc_x2 = (
                sum(d.mean_x2 for d in sp.dice) + 2 * (sp.flat + sprof.stat_value + bless_add)
            )
            for tid in opt.targets:
                tv = obs.view(tid)
                in_melee = tv.id in threateners
                cov_b = 0 if in_melee else _cover_bonus_for(board, me, tv, rules)
                pen = _band_pen_for(board, me.pos, tv.pos, sprof.band_width, rules)
                press = _damage_value_on(
                    max(0, mean_conc_x2 - 2 * pen),
                    0,
                    tv,
                    all_views,
                    rules,
                    w,
                    use_melee=in_melee,
                    cover_bonus=cov_b,
                    crit_bonus_x2=3,
                )
                _consider(press - cost_tax, CastSpell(sp.id, targets=(tid,)))
            continue

        # --- Single-target fixed-action damage spells ---
        if sp.aoe_kind is None:
            mean_d_x2 = (
                sum(d.mean_x2 for d in sp.dice) + 2 * (sp.flat + sprof.stat_value + bless_add)
            )
            n_dice = sum(d.count for d in sp.dice)
            for tid in opt.targets:
                tv = obs.view(tid)
                use_melee = sp.defense == "melee" or tv.id in threateners
                cov_b = (
                    0
                    if use_melee
                    else _cover_bonus_for(board, me, tv, rules, ignores_cover=sp.ignores_cover)
                )
                pen = (
                    0
                    if sp.defense == "melee"
                    else _band_pen_for(board, me.pos, tv.pos, sprof.band_width, rules)
                )
                press = _damage_value_on(
                    max(0, mean_d_x2 - 2 * pen),
                    sp.piercing,
                    tv,
                    all_views,
                    rules,
                    w,
                    use_melee=use_melee,
                    cover_bonus=cov_b,
                    crit_bonus_x2=n_dice,
                )
                if sp.id == "guiding_bolt":
                    press += Fraction(2)
                _consider(press - cost_tax, CastSpell(sp.id, targets=(tid,)))
            continue

        # --- AoE Evocation spells ---
        _score_aoe_option(
            board,
            me,
            all_views,
            enemies,
            allies,
            opt,
            sp.id,
            sprof.stat_value,
            sprof.band_width,
            bless_add,
            has_evoker,
            cost_tax,
            rules,
            w,
            _consider,
        )

    return best


def _cover_bonus_for(
    board: Board | None,
    caster: CombatantView,
    target: CombatantView,
    rules: RuleSet,
    *,
    ignores_cover: bool = False,
) -> int:
    if ignores_cover or board is None or caster.pos is None or target.pos is None:
        return 0
    lvl = int(board.cover_at(caster.pos, target.pos, (caster.id, target.id)))
    return rules.ranged.cover_bonus(lvl)


def _band_pen_for(
    board: Board | None,
    origin: Cell | None,
    dest: Cell | None,
    band_width: int,
    rules: RuleSet,
) -> int:
    if band_width <= 0 or board is None or origin is None or dest is None:
        return 0
    return rules.ranged.range_penalty(distance(origin, dest, rules.grid), band_width)


def _score_aoe_option(
    board: Board | None,
    me: CombatantView,
    all_views: tuple[CombatantView, ...],
    enemies: list[CombatantView],
    allies: list[CombatantView],
    opt: SpellOption,
    spell_id: str,
    stat_val: int,
    band_width: int,
    bless_add: int,
    has_evoker: bool,
    cost_tax: Fraction,
    rules: RuleSet,
    w: Fraction,
    consider: Callable[[Fraction, CastSpell], None],
) -> None:
    sp = COMBAT_SPELLS[spell_id]
    mean_base_x2 = sum(d.mean_x2 for d in sp.dice) + 2 * (sp.flat + stat_val + bless_add)
    n_dice = sum(d.count for d in sp.dice)
    barriers = board.obs.barrier_cells() if board is not None else frozenset()

    def _eval_cells(cells: tuple[Cell, ...], pen: int) -> tuple[Fraction, tuple[str, ...]]:
        cset = set(cells)
        ev_protect: list[str] = []
        net = Fraction(0)
        dmg_x2 = max(0, mean_base_x2 - 2 * pen)
        for v in all_views:
            if v.status != "active" or (board is not None and v.pos not in cset):
                continue
            if v.team != me.team:
                net += _damage_value_on(
                    dmg_x2, sp.piercing, v, all_views, rules, w, crit_bonus_x2=n_dice
                )
            else:
                if has_evoker:
                    ev_protect.append(v.id)
                    ally_hit = _damage_value_on(
                        dmg_x2,
                        sp.piercing,
                        v,
                        all_views,
                        rules,
                        w,
                        extra_def=me.gear.attributes.INT,
                        crit_bonus_x2=n_dice,
                    )
                    net -= ally_hit
                else:
                    net -= Fraction(3, 2) * _damage_value_on(
                        dmg_x2, sp.piercing, v, all_views, rules, w, crit_bonus_x2=n_dice
                    )
        return net - cost_tax, tuple(ev_protect)

    if board is None or me.pos is None:
        # All-adjacent fallback: hits all enemies.
        net = sum(
            (
                _damage_value_on(
                    mean_base_x2, sp.piercing, e, all_views, rules, w, crit_bonus_x2=n_dice
                )
                for e in enemies
            ),
            Fraction(0),
        )
        if sp.aoe_kind == "3x3":
            consider(net - cost_tax, CastSpell(spell_id, center=opt.centers[0]))
        elif sp.aoe_kind == "cone3":
            consider(net - cost_tax, CastSpell(spell_id, direction=opt.directions[0]))
        elif sp.aoe_kind == "line6":
            consider(net - cost_tax, CastSpell(spell_id, line_target=opt.line_targets[0]))
        else:
            consider(net - cost_tax, CastSpell(spell_id))
        return

    if sp.aoe_kind == "burst1":
        cells = burst_1(board.field, me.pos, barriers=barriers)
        val, evp = _eval_cells(cells, 0)
        consider(val, CastSpell(spell_id, evoker_protect=evp))
    elif sp.aoe_kind == "cone3":
        for d in opt.directions:
            cells = cone_3(board.field, me.pos, d, rules.grid, barriers=barriers)
            val, evp = _eval_cells(cells, 0)
            consider(val, CastSpell(spell_id, direction=d, evoker_protect=evp))
    elif sp.aoe_kind == "line6":
        # Aim only toward squares occupied by enemies (fast + exact!).
        lset = set(opt.line_targets)
        aim_cells = {e.pos for e in enemies if e.pos is not None and e.pos in lset}
        for target_cell in sorted(aim_cells):
            cells = line_6(board.field, me.pos, target_cell, rules.grid, barriers=barriers)
            val, evp = _eval_cells(cells, 0)
            consider(val, CastSpell(spell_id, line_target=target_cell, evoker_protect=evp))
    elif sp.aoe_kind == "3x3":
        # Candidate centers: every legal center within 1 square of at least one enemy!
        cset = set(opt.centers)
        cand_centers: set[Cell] = set()
        for e in enemies:
            if e.pos is None:
                continue
            ex, ey = e.pos
            for y in range(ey - 1, ey + 2):
                for x in range(ex - 1, ex + 2):
                    if (x, y) in cset:
                        cand_centers.add((x, y))
        for center in sorted(cand_centers):
            cells = area_3x3(board.field, center, barriers=barriers)
            pen = _band_pen_for(board, me.pos, center, band_width, rules)
            val, evp = _eval_cells(cells, pen)
            consider(val, CastSpell(spell_id, center=center, evoker_protect=evp))


def _pick_force_wall(
    board: Board,
    me: CombatantView,
    enemies: list[CombatantView],
    rules: RuleSet,
) -> tuple[Cell, ...] | None:
    """Pick a 3-square Force Wall perpendicular to the nearest approaching enemy at dist 2..7."""
    assert me.pos is not None
    origin = me.pos
    near = [
        e for e in enemies if e.pos is not None and 2 <= distance(origin, e.pos, rules.grid) <= 7
    ]
    if not near:
        return None
    foe = min(near, key=lambda e: distance(origin, e.pos, rules.grid))  # type: ignore[arg-type]
    assert foe.pos is not None
    mx = (origin[0] + foe.pos[0]) // 2
    my = (origin[1] + foe.pos[1]) // 2
    dx = foe.pos[0] - origin[0]
    dy = foe.pos[1] - origin[1]
    barriers = board.obs.barrier_cells()
    occupied = frozenset(
        v.pos
        for v in (me, *board.obs.others)
        if v.pos is not None and v.status == "active"
    )
    # Try perpendicular wall across midpoint, shifting slightly around corridors/pillars.
    candidates: list[tuple[Cell, Cell, Cell]] = []
    for ox, oy in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0)):
        cx, cy = mx + ox, my + oy
        if abs(dx) >= abs(dy):
            candidates.append(((cx, cy - 1), (cx, cy), (cx, cy + 1)))
        else:
            candidates.append(((cx - 1, cy), (cx, cy), (cx + 1, cy)))
    for cells in candidates:
        if wall_cells_valid(
            board.field, origin, cells, rules.grid, occupied, barriers=barriers
        ):
            return cells
    return None


def _preview_2h_options(
    board: Board | None,
    request: TurnCommand,
    rules: RuleSet,
) -> tuple[SpellOption, ...]:
    """Build lightweight SpellOptions for known 2-handed spells if the caster free-sheathes."""
    obs = request.observation
    me = obs.me
    enemies = [v for v in obs.enemies() if v.status == "active"]
    if not enemies:
        return ()
    pricing = Pricing(rules)
    barriers = obs.barrier_cells()
    out: list[SpellOption] = []
    for sprof in me.profile.spells:
        sp = COMBAT_SPELLS[sprof.id]
        if sp.timing != "turn" or sp.hands != 2:
            continue
        try:
            q = pricing.spell_cast(
                sp.actions,
                sp.base_per_action,
                me.trackers or FRESH,
                me.stamina,
                armor_shortfall=me.gear.armor_action_extra,
                armor_spell_tax=me.gear.spell_armor_tax,
                sustain=sp.sustain,
            )
        except Unaffordable:
            continue
        targets: tuple[str, ...] = ()
        centers: tuple[Cell, ...] = ()
        directions: tuple[Cell, ...] = ()
        line_targets: tuple[Cell, ...] = ()
        wall_ok = False
        if sp.aoe_kind == "3x3":
            if board is None or me.pos is None:
                centers = ((0, 0),)
            else:
                cands: set[Cell] = set()
                for e in enemies:
                    if e.pos is None:
                        continue
                    ex, ey = e.pos
                    for y in range(ey - 1, ey + 2):
                        for x in range(ex - 1, ex + 2):
                            c = (x, y)
                            if (
                                board.field.in_bounds(c)
                                and board.field.walkable(c)
                                and c not in barriers
                                and board.cover_at(me.pos, c, (me.id,)) < Cover.TOTAL
                            ):
                                cands.add(c)
                centers = tuple(sorted(cands))
            if not centers:
                continue
        elif sp.aoe_kind == "cone3":
            directions = CONE_DIRECTIONS
        elif sp.aoe_kind == "line6":
            if board is None or me.pos is None:
                line_targets = ((1, 0),)
            else:
                line_targets = tuple(
                    sorted(
                        {
                            e.pos
                            for e in enemies
                            if e.pos is not None and distance(me.pos, e.pos, rules.grid) <= 6
                        }
                    )
                )
            if not line_targets:
                continue
        elif sp.aoe_kind == "wall3":
            wall_ok = board is not None and me.pos is not None
            if not wall_ok:
                continue
        elif sp.aoe_kind in ("burst1", "aura2"):
            pass
        else:
            targets = tuple(
                e.id
                for e in enemies
                if board is None
                or me.pos is None
                or e.pos is None
                or board.cover_at(me.pos, e.pos, (me.id, e.id)) < Cover.TOTAL
            )
            if not targets:
                continue
        out.append(
            SpellOption(
                sp.id,
                sp.name,
                sp.school,
                q,
                sustain=sp.sustain,
                max_steps=sp.actions,
                targets=targets,
                centers=centers,
                directions=directions,
                line_targets=line_targets,
                wall_valid=wall_ok,
                max_targets=sp.split_rays or 1,
            )
        )
    return tuple(out)


def choose_spell_turn(
    board: Board | None,
    request: TurnCommand,
    rules: RuleSet,
    w: Fraction,
    acted_this_round: bool,
    *,
    allow_free_draw: bool = True,
) -> TurnAnswer | None:
    """Choose a spell, free dagger draw/sheathe, positioning move, or None for martial play."""
    obs = request.observation
    me = obs.me
    if not is_caster(me):
        return None
    frontline = is_frontline_caster(me)
    # After already casting/acting this round: backline casters kite away with free movement.
    if acted_this_round:
        if (
            not frontline
            and board is not None
            and request.moves is not None
            and me.pos is not None
            and (me.free_move_left or 0) > 0
        ):
            step = _caster_kite(board, request.moves, rules)
            if step is not None:
                return step
        return EndTurn() if not frontline else None

    threatened = board is not None and me.pos is not None and bool(board.threatening(me.pos))

    # Free loadout toggles before acting (at most once/turn via `allow_free_draw`):
    # defensive dagger (MD 3) <-> 2-free-hand casting.
    free_2h = (
        next(
            (
                d
                for d in request.draws
                if d.quote.total == 0
                and me.gear.casting_free_hands < 2
                and me.profile.loadout(d.loadout).casting_free_hands >= 2
            ),
            None,
        )
        if allow_free_draw
        else None
    )
    free_def = (
        next(
            (
                d
                for d in request.draws
                if d.quote.total == 0
                and me.gear.casting_free_hands >= 2
                and me.profile.loadout(d.loadout).casting_free_hands >= 1
                and me.profile.loadout(d.loadout).melee_defense > me.gear.melee_defense
            ),
            None,
        )
        if allow_free_draw
        else None
    )

    # Before casting: if pure backline caster is threatened in melee, free-draw dagger (MD 3)
    # before disengaging so any OA meets MD 3!
    if (
        not frontline
        and board is not None
        and me.pos is not None
        and request.moves is not None
        and threatened
    ):
        free = (me.free_move_left or 0) + (me.banked or 0)
        step = _caster_disengage(board, request.moves, rules) if free > 0 else None
        if free_def is not None:
            return Draw(free_def.loadout)
        if step is not None:
            return step

    pick = _score_best_cast(board, request, rules, w)

    # If holding a defensive dagger (1 free hand), not threatened in melee, and a 2H spell clearly
    # beats our best 1H spell, free-sheathe the dagger so the next tick casts the 2H spell!
    if not frontline and not threatened and free_2h is not None:
        opts_2h = _preview_2h_options(board, request, rules)
        if opts_2h:
            pick_2h = _score_best_cast(board, replace(request, spells=opts_2h), rules, w)
            cur_val = pick[0] if pick is not None else Fraction(0)
            if pick_2h is not None and pick_2h[0] > cur_val + Fraction(3, 2):
                return Draw(free_2h.loadout)

    # If empty-handed (MD 2) and NOT about to cast a 2H spell, free-draw the defensive dagger
    # before casting a 1H spell or ending turn so we sit at MD 3 for free!
    if (
        not frontline
        and free_def is not None
        and (pick is None or COMBAT_SPELLS[pick[1].spell].hands <= 1)
    ):
        return Draw(free_def.loadout)

    if pick is not None:
        return pick[1]

    # If no spell scored positively, move into spell range (for pure casters).
    if not frontline and board is not None and me.pos is not None and request.moves is not None:
        origin = me.pos
        enemies = [e for e in board.enemies() if e.pos is not None]
        if enemies:
            nearest = min(
                enemies, key=lambda e: distance(origin, e.pos, rules.grid)  # type: ignore[arg-type]
            )
            assert nearest.pos is not None
            cur_d = distance(origin, nearest.pos, rules.grid)
            if cur_d > 4:
                free = (me.free_move_left or 0) + (me.banked or 0)
                if free > 0:
                    routes = board.routes(request.moves, free)
                    best_step: tuple[tuple[int, int, int], tuple[Cell, ...]] | None = None
                    for c, r in routes.items():
                        d_new = distance(c, nearest.pos, rules.grid)
                        if d_new < cur_d and r.exposure == 0:
                            key = (board.engagers(c, moved=True), d_new, len(r.path))
                            if best_step is None or key < best_step[0]:
                                best_step = (key, r.path)
                    if best_step is not None:
                        return Move(best_step[1])
        return EndTurn()
    return None


def _caster_disengage(board: Board, moves: MoveOptions, rules: RuleSet) -> Move | None:
    me = board.me
    assert me.pos is not None
    enemies = [e.pos for e in board.enemies() if e.pos is not None]
    free = (me.free_move_left or 0) + (me.banked or 0)
    routes = board.routes(moves, min(free, moves.max_squares))
    best: tuple[tuple[int, int, Fraction | int, int], tuple[Cell, ...]] | None = None
    for c, r in routes.items():
        if board.threatening(c) or int(r.total) > 3:
            continue
        min_d = min((distance(c, ep, rules.grid) for ep in enemies), default=0)
        key = (board.engagers(c, moved=True), -min(min_d, 6), r.total, board.shot_exposure(c))
        if best is None or key < best[0]:
            best = (key, r.path)
    return Move(best[1]) if best is not None else None


def _caster_kite(board: Board, moves: MoveOptions, rules: RuleSet) -> Move | None:
    me = board.me
    assert me.pos is not None
    free = (me.free_move_left or 0) + (me.banked or 0)
    if free <= 0:
        return None
    enemies = [e for e in board.enemies() if e.pos is not None]
    if not enemies:
        return None
    cur_eng = board.engagers(me.pos)
    cur_min_d = min(distance(me.pos, e.pos, rules.grid) for e in enemies if e.pos is not None)
    routes = board.routes(moves, min(free, moves.max_squares))
    best: tuple[tuple[int, int, int], tuple[Cell, ...]] | None = None
    for c, r in routes.items():
        if r.exposure > 0 or len(r.path) > free:
            continue
        eng = board.engagers(c, moved=True)
        min_d = min(distance(c, e.pos, rules.grid) for e in enemies if e.pos is not None)
        if eng < cur_eng or (eng == cur_eng and min_d > cur_min_d and cur_min_d < 4):
            key = (eng, -min(min_d, 5), board.shot_exposure(c))
            if best is None or key < best[0]:
                best = (key, r.path)
    return Move(best[1]) if best is not None else None


def choose_spell_reaction(
    request: AbilityRequest, rules: RuleSet, w: Fraction
) -> UseAbility | Pass:
    """Decide whether to cast Arcane Shield (Step 4) or Spellbreak (Reaction)."""
    obs = request.observation
    me = obs.me
    if not request.options:
        return Pass()
    opt = request.options[0]
    if request.window == "arcane_shield":
        dmg = int(request.facts.get("damage", 0))
        crits = int(request.facts.get("crit_dice", 0))
        use_melee = bool(request.facts.get("use_melee", 0))
        tid = str(request.facts.get("target", me.id))
        tv = obs.view(tid)
        all_views = (me, *obs.others)
        md, rd, _ = _eff_def_view(all_views, tv)
        cur_def = md if use_melee else rd
        arm = _eff_armor_view(all_views, tv)
        stay = block_score(
            dmg, crits, cur_def, arm, tv.stamina, tv.hp, rules, w, ranged=not use_melee
        )
        new_stam = (tv.stamina - opt.quote.total) if tid == me.id else tv.stamina
        after = block_score(
            dmg, crits, cur_def + 2, arm, max(0, new_stam), tv.hp, rules, w, ranged=not use_melee
        )
        cost_pen = Fraction(opt.quote.total + opt.quote.advances)
        if stay - after > cost_pen:
            return UseAbility(opt.name)
        return Pass()
    if request.window == "abjuration_ward":
        inj_before = int(request.facts.get("injury_before", 0))
        block_val = int(request.facts.get("block_val", 2))
        avail_pips = int(request.facts.get("avail_pips", 0))
        # Spend spare pips (>=1 remaining per spell) when it saves real HP.
        spare_pips = sum(max(0, s.held - 1) for s in me.sustained)
        for o in reversed(request.options):
            pips = o.quote.total
            n_blk = int(o.name.split(":", 1)[1]) if ":" in o.name else 1
            prevented = min(inj_before, n_blk * block_val)
            if pips <= spare_pips and w * prevented > pips:
                return UseAbility(o.name)
            if (
                pips <= avail_pips
                and prevented >= inj_before
                and int(request.facts.get("target", "") == me.id)
                and me.hp - inj_before <= 0
            ):
                return UseAbility(o.name)
        return Pass()
    if request.window == "spellbreak":
        sp_id = str(request.facts.get("spell", ""))
        t_cnt = int(request.facts.get("target_count", 1))
        ally_cnt = int(request.facts.get("ally_target_count", t_cnt))
        if ally_cnt <= 0:
            return Pass()
        big_spells = {
            "fireball",
            "flashfire",
            "shatterburst",
            "scorching_ray",
            "lightning_line",
            "guiding_bolt",
            "rebuke",
            "dazzling_rebuke",
            "compel_step",
        }
        if (sp_id in big_spells or ally_cnt >= 2) and me.stamina - opt.quote.total >= 3:
            return UseAbility(opt.name)
        return Pass()
    return Pass()


def choose_sustain_keep(request: SustainKeepRequest) -> SustainKeep:
    """Keep active sustains while healthy; drop lowest-priority sustain only if severely
    stamina-starved."""
    me = request.observation.me
    if me.stamina + me.profile.recovery >= 6:
        return SustainKeep()
    # Drop the most expensive sustain if almost out of stamina.
    drop = max(request.sustained, key=lambda s: s.sustain_cost)
    return SustainKeep(drop=(drop.id,))
