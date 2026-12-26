"""Ranged attacks and drawing weapons (Packet: Ranged Attacks, Procedure, Aim, Range Bands,
Cover, Drawing Weapons; Opportunity Attacks: shooting in melee).

A shot, following the packet's steps (readings in the Assumptions register):
1. Declare the target: an enemy the weapon can reach (v0.9: within long range; linear
   bands: any, if the wielder's band width is above 0) that isn't in total cover. Note who
   threatens the shooter now, for the point-blank OAs.
2. Pay the shot and buy aim steps (Pricing: a flat shot cost, or from 0.10.0 an action).
3. Roll: the weapon's damage, any free aim dice and each aim step. v0.9: too few aims for
   the range band and it misses.
4. The target may react with one off-turn move (dive for cover, close in, back away), of
   at most ranged.reaction_purchases purchases if capped; OAs that move provokes resolve
   first. Total cover at the end counts as three-quarters.
5. The range penalty (linear bands), from the target's square after its reaction or at
   declaration (ranged.range_measured). The target blocks with Ranged Defense (plus
   ranged.reaction_bonus if it moved) or, if the shooter is within its reach, Melee
   Defense; cover adds to either. Reach is judged after the reaction or at declaration
   (ranged.defense_timing; ranged.swap_single_purchase).
6. Armor less Piercing and critical dice, the aim limit, the crit effect, injury.
7. If the shooter is within any enemy's reach, every enemy threatening it may make an
   opportunity attack, lowest initiative first (from 0.10.0, only those that also
   threatened it at step 1); these can't be avoided by paying (as written).

From packet 0.11.4 (opportunity.point_blank_eligible = "at_declaration") step 7 moves to
step 1: the enemies threatening the shooter when it declares the target make their
opportunity attacks at once, before it pays anything, and the shooter may then cancel.
From packet 0.12.1 (ranged.draw_in_reactions = true), the shooter may draw a weapon in
step 4 of those opportunity attacks, which cancels the shot ("drew a weapon"); otherwise it
cancels only when it can no longer afford the shot or is incapacitated (agents never cancel
by choice).
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from stamina_engine.abilities.candidates_tree import effective_hold_on, spend_effective_hold
from stamina_engine.agents.decisions import (
    AimChoice,
    AimRequest,
    DiveRequest,
    Draw,
    DrawOption,
    DropProne,
    Move,
    MoveOptions,
    ReactDrawRequest,
    StandUp,
)
from stamina_engine.core.errors import Unaffordable
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.events import (
    AttackRolled,
    Dived,
    OpportunityProvoked,
    RangePenalized,
    ShotCancelled,
    ShotDeclared,
    ShotMissed,
)
from stamina_engine.engine.procedures.melee import (
    armor_and_crits,
    declare_blocks,
    faced_armor,
    lose_hp,
    offer_interpose_and_intercept,
    offer_shield_wall,
)
from stamina_engine.engine.procedures.movement import (
    avoid,
    move,
    move_options,
    stand_up,
    stand_up_cost,
)
from stamina_engine.engine.procedures.opportunity import OAContext, opportunity_attack, reach_cap
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.los import Cover, cover
from stamina_engine.grid.threat import body, ranged_weapon_for, threatened_by
from stamina_engine.model.derive import WeaponProfile
from stamina_engine.model.state import CombatantState
from stamina_engine.rules.exchange import AttackRoll, roll_shot
from stamina_engine.rules.pricing import Quote

cites = (
    "Packet: Ranged Attacks",
    "Packet: Procedure",
    "Packet: Aim",
    "Packet: Range Bands",
    "Packet: Cover",
    "Packet: Ranged Defense",
    "Packet: Weapon Properties",
    "Packet: Triggers",
    "Packet: Drawing Weapons",
    "Ledger RG-1",
    "Ledger RG-2",
    "Ledger RG-3",
    "Ledger RG-4",
    "Ledger MV-3",
)


def _others(b: Battle, *skip: CombatantState) -> list[Cell]:
    ids = {c.id for c in skip}
    return [c.pos for c in b.state.combatants if c.pos is not None and c.id not in ids]


def cover_from(
    b: Battle, shooter: CombatantState, target: CombatantState, at: Cell | None = None
) -> Cover:
    assert b.field is not None and shooter.pos is not None
    spot = at if at is not None else target.pos
    assert spot is not None
    return cover(
        b.field,
        b.rules.grid,
        shooter.pos,
        spot,
        _others(b, shooter, target),
        barriers=b.state.barrier_cells(),
    )


def _affordable_ranged_options(
    b: Battle, c: CombatantState, max_spend: int | None = None
) -> list[tuple[WeaponProfile, str]]:
    """All ranged or thrown weapon profiles `c` currently holds and can afford a 0-aim shot with."""
    gear = c.gear
    candidates: list[tuple[WeaponProfile, str]] = []
    if gear.weapon is not None and gear.weapon.ranged:
        candidates.append((gear.weapon, "bow"))
    else:
        main_t = gear.weapon.thrown if gear.weapon is not None else None
        off_t = gear.off_hand_weapon.thrown if gear.off_hand_weapon is not None else None
        if main_t is not None and off_t is not None and main_t.name == off_t.name:
            candidates.append((off_t, "off"))
        else:
            if main_t is not None:
                candidates.append((main_t, "main"))
            if off_t is not None:
                candidates.append((off_t, "off"))
    limit = c.stamina if max_spend is None else min(c.stamina, max_spend)
    prone_extra = b.rules.movement.prone_stamina_extra() if c.prone else 0
    extra = gear.armor_action_extra + c.bind_action_extra + prone_extra
    return [
        (w, hand)
        for w, hand in candidates
        if b.pricing.ranged_attack(w.base, 0, c.trackers, extra=extra).total <= limit
    ]


def shot_targets(
    b: Battle, c: CombatantState, max_spend: int | None = None
) -> tuple[str, ...]:
    """Enemies its ranged or thrown weapon can target now, if the shot itself is affordable."""
    if b.field is None or c.pos is None:
        return ()
    weapons = _affordable_ranged_options(b, c, max_spend=max_spend)
    if not weapons:
        return ()
    out = []
    for o in b.state.enemies_of(c):
        if not o.active or o.pos is None:
            continue
        dist = distance(c.pos, o.pos, b.rules.grid)
        if any(
            b.rules.ranged.band(dist, w.ranges, w.band_width) != "beyond" for w, _ in weapons
        ) and cover_from(b, c, o) < Cover.TOTAL:
            out.append(o.id)
    return tuple(out)


def point_blank(
    b: Battle, target: CombatantState, shooter: CombatantState, at: Cell | None = None
) -> bool:
    """Is the shooter within the target's melee reach (with the target at `at`, if given)?"""
    spot = at if at is not None else target.pos
    if b.field is None or spot is None or shooter.pos is None:
        return False
    me = body(target.id, target.team, spot, target.gear, target.active)
    return shooter.pos in threatened_by(
        b.field, b.rules.grid, me, barriers=b.state.barrier_cells()
    )


def blocks_in_melee(
    b: Battle,
    shooter: CombatantState,
    target: CombatantState,
    declared: bool,
    purchases: int,
    at: Cell | None = None,
) -> bool:
    """Does the target block with Melee Defense (Packet: Ranged Defense, point-blank
    shots)? declared: whether the shooter was within its reach when the shot was declared;
    purchases: the off-turn purchases its reaction took. Judged after the reaction (with the
    target at `at`, if given) unless ranged.defense_timing says at declaration; under
    ranged.swap_single_purchase, a swap that took more than one purchase doesn't count."""
    r = b.rules.ranged
    if not r.defense_after_reaction():
        return declared
    now = point_blank(b, target, shooter, at)
    if now != declared and purchases > 1 and r.swap_needs_single_purchase():
        return declared
    return now


def shot_defense(
    b: Battle,
    shooter: CombatantState,
    target: CombatantState,
    level: int,
    moved: bool,
    melee: bool,
    *,
    prone: bool | None = None,
) -> int:
    """The defense a shot faces, cover included (Packet: Defenses, Cover): Melee Defense if
    melee (see blocks_in_melee), else Ranged Defense, plus the reaction bonus if the target
    dived in reaction to this shot and +1 Ranged Defense while Prone (Packet 0.13.0). Under
    ranged.prone_dive_stack = false the two bonuses don't stack: the larger applies."""
    r = b.rules.ranged
    gear = target.gear
    if melee:
        base = gear.melee_defense
    else:
        is_prone = target.prone if prone is None else prone
        prone_bonus = b.rules.movement.prone_ranged_defense() if is_prone else 0
        base_dive = r.reaction_defense()
        if base_dive > 0 and "clean_escape" in target.profile.abilities:
            base_dive += 1
        dive_bonus = base_dive if moved else 0
        if r.prone_stacks_with_dive():
            situational = dive_bonus + prone_bonus
        else:
            situational = max(dive_bonus, prone_bonus)
        base = gear.ranged_defense + situational
    return base + r.cover_bonus(level)


def _purchases(target: CombatantState, squares: int) -> int:
    """Off-turn purchases a reaction of this many squares takes."""
    per = max(1, target.gear.squares_per_purchase)
    return -(-squares // per)


def shoot(
    b: Battle,
    shooter: CombatantState,
    target: CombatantState,
    max_spend: int | None = None,
    on_commit: Callable[[int], None] | None = None,
    hand: str = "",
    before_roll: Callable[[], bool] | None = None,
    firing_from: Cell | None = None,
) -> bool:
    picked = ranged_weapon_for(shooter.gear, hand)
    if picked is not None and not hand:
        limit0 = shooter.stamina if max_spend is None else min(shooter.stamina, max_spend)
        prone0 = b.rules.movement.prone_stamina_extra() if shooter.prone else 0
        extra0 = shooter.gear.armor_action_extra + shooter.bind_action_extra + prone0
        min_cost = b.pricing.ranged_attack(picked[0].base, 0, shooter.trackers, extra=extra0).total
        if min_cost > limit0:
            alt = ranged_weapon_for(shooter.gear, "off")
            if alt is not None:
                picked = alt
    assert picked is not None and shooter.pos is not None and target.pos is not None
    weapon, hand_used = picked
    assert weapon.ranged
    r = b.rules.ranged
    grid = b.rules.grid
    declared: tuple[str, ...] | None = None
    with b.context.frame(f"shot {shooter.id}->{target.id}"):
        shot_origin = firing_from if firing_from is not None else shooter.pos
        at_declaration = distance(shot_origin, target.pos, grid)
        band = r.band(at_declaration, weapon.ranges, weapon.band_width)
        assert b.field is not None
        level = (
            cover(b.field, grid, shot_origin, target.pos, _others(b, shooter, target))
            if firing_from is not None
            else cover_from(b, shooter, target)
        )
        required = r.required_aims(band)
        if b.rules.opportunity.point_blank_needs_declared() and before_roll is None:
            declared = b.arena.threatening(b.state, shooter, shooter.pos)
        melee_at_declaration = point_blank(b, target, shooter) if firing_from is None else False
        start_loadout = shooter.loadout
        start_thrown = (shooter.main_thrown, shooter.off_thrown)
        if b.rules.opportunity.point_blank_first() and before_roll is None:
            point_blank_oas(b, shooter)
            if b.outcome is not None or not shooter.active:
                b.ops.emit(ShotCancelled(shooter.id, target.id, "incapacitated"))
                return False
            still_picked = ranged_weapon_for(shooter.gear, hand)
            if (
                shooter.loadout != start_loadout
                or (shooter.main_thrown, shooter.off_thrown) != start_thrown
                or still_picked is None
                or still_picked[0].name != weapon.name
            ):
                b.ops.emit(ShotCancelled(shooter.id, target.id, "drew a weapon"))
                return False
            limit_now = (
                shooter.stamina if max_spend is None else min(shooter.stamina, max_spend)
            )
            prone_extra = b.rules.movement.prone_stamina_extra() if shooter.prone else 0
            if (
                b.pricing.ranged_attack(
                    weapon.base,
                    0,
                    shooter.trackers,
                    extra=shooter.gear.armor_action_extra + shooter.bind_action_extra + prone_extra,
                ).total
                > limit_now
            ):
                b.ops.emit(ShotCancelled(shooter.id, target.id, "can't afford the shot"))
                return False
        limit = shooter.stamina if max_spend is None else min(shooter.stamina, max_spend)
        prone_extra = b.rules.movement.prone_stamina_extra() if shooter.prone else 0
        shot_extra = shooter.gear.armor_action_extra + shooter.bind_action_extra + prone_extra
        quotes: list[Quote] = []
        while True:
            q = b.pricing.ranged_attack(
                weapon.base,
                len(quotes),
                shooter.trackers,
                extra=shot_extra,
            )
            if q.total > limit:
                break
            quotes.append(q)
        # Steady Aim (Rogue T1 / Fighter T2): spend held stamina on target for non-escalating aims.
        # Packet 0.13.5 restricts Steady Aim to shots made on your turn.
        steady_allowed = (
            "steady_aim" in shooter.profile.abilities
            and b.rules.opportunity.holds_on()
            and (
                not b.rules.resources.steady_aim_on_turn_only()
                or b.state.turn_of == shooter.id
            )
        )
        steady_held = effective_hold_on(b, shooter, target) if steady_allowed else 0
        after_shot_esc = shooter.trackers.actions_this_turn + (1 if r.shot_is_action() else 0)
        steady_unit = b.pricing.aim_step(after_shot_esc, extra=shot_extra) if steady_held else 0
        max_held_aims = steady_held // steady_unit if steady_unit > 0 else 0
        steady_quotes: list[Quote] = []
        steady_held_spent: list[int] = []
        if max_held_aims > 0:
            k = 0
            while True:
                h_aims = min(k, max_held_aims)
                h_spent = h_aims * steady_unit
                r_aims = k - h_aims
                rq = b.pricing.ranged_attack(
                    weapon.base, r_aims, shooter.trackers, extra=shot_extra
                )
                if rq.total > shooter.stamina:
                    break
                if max_spend is not None and rq.total + h_spent > max_spend:
                    break
                steady_quotes.append(rq)
                steady_held_spent.append(h_spent)
                k += 1
        request = AimRequest(
            shooter.id,
            b.observe(shooter.id),
            b.context.path(),
            target.id,
            band,
            int(level),
            required,
            tuple(quotes),
            r.range_penalty(at_declaration, weapon.band_width),
            steady_aim_held=steady_held if steady_quotes else 0,
            steady_aim_unit=steady_unit if steady_quotes else 0,
            steady_aim_quotes=tuple(steady_quotes),
            steady_aim_held_spent=tuple(steady_held_spent),
            hand=hand_used,
            thrown=weapon.is_thrown,
            weapon_name=weapon.name,
        )
        aim_choice = b.broker.aim(request)
        aims = aim_choice.aims if isinstance(aim_choice, AimChoice) else aim_choice
        use_hold = aim_choice.use_hold if isinstance(aim_choice, AimChoice) else False
        if use_hold and steady_quotes:
            paid_quote = steady_quotes[aims]
            held_spent = steady_held_spent[aims]
        else:
            paid_quote = quotes[aims]
            held_spent = 0
        if on_commit is not None:
            on_commit(paid_quote.total + held_spent)
        b.ops.emit(ShotDeclared(shooter.id, target.id, aims, band, int(level)))
        if held_spent:
            spend_effective_hold(b, shooter, target.id, held_spent)
        b.ops.spend(shooter, paid_quote, "shot")
        if b.state.turn_of == shooter.id or b.rules.ranged.uses_modern_draw():
            b.ops.use_weapon(shooter, bow=True)
        if before_roll is not None:
            if not before_roll():
                if b.outcome is None:
                    b.ops.emit(ShotMissed(shooter.id, target.id, "slip stopped"))
                return True
            assert shooter.pos is not None and target.pos is not None
            at_declaration = distance(shooter.pos, target.pos, grid)
            band = r.band(at_declaration, weapon.ranges, weapon.band_width)
            level = cover_from(b, shooter, target)
            required = r.required_aims(band)
            melee_at_declaration = point_blank(b, target, shooter)
            if band == "beyond" or level >= Cover.TOTAL:
                b.ops.emit(ShotMissed(shooter.id, target.id, "blocked after slip"))
                return True
            if b.rules.opportunity.point_blank_needs_declared():
                declared = b.arena.threatening(b.state, shooter, shooter.pos)
            if b.rules.opportunity.point_blank_first():
                pre_lo = shooter.loadout
                pre_th = (shooter.main_thrown, shooter.off_thrown)
                point_blank_oas(b, shooter)
                if b.outcome is not None or not shooter.active:
                    b.ops.emit(ShotCancelled(shooter.id, target.id, "incapacitated"))
                    return True
                if shooter.loadout != pre_lo or (shooter.main_thrown, shooter.off_thrown) != pre_th:
                    b.ops.emit(ShotCancelled(shooter.id, target.id, "drew a weapon"))
                    return True
        if weapon.is_thrown:
            b.ops.throw_weapon(shooter, weapon.name, hand_used)
        if aims < required:
            b.ops.emit(ShotMissed(shooter.id, target.id, f"{band} range needs {required} aims"))
        else:
            fin = shooter.gear.attributes.FIN
            rolled = roll_shot(
                weapon,
                aims,
                fin,
                band,
                b.rules,
                b.dice.dice(f"attack:{shooter.id}"),
                pinpoint_aim=("pinpoint_aim" in shooter.profile.abilities),
            )
            origin = shooter.pos

            def at(cell: Cell | None) -> AttackRoll:
                """The roll with the range penalty for the target at cell (None: where it
                is now), or at declaration if range isn't measured after the reaction."""
                spot = cell if cell is not None else target.pos
                assert spot is not None
                d = distance(origin, spot, grid) if r.measures_after_reaction() else at_declaration
                return replace(
                    rolled, penalty=rolled.penalty + r.range_penalty(d, weapon.band_width)
                )

            attack = at(None)
            faces = tuple(f for s in attack.steps for f in s.faces)
            b.ops.emit(AttackRolled(shooter.id, faces, attack.total, attack.crit_dice))
            level, squares, dived = dive(
                b, shooter, target, attack, level, at, melee_at_declaration, weapon=weapon
            )
            if b.outcome is None:
                attack = at(None)
                react_draw(b, shooter, target, attack, ranged=True)
                if r.uses_band_width():
                    assert target.pos is not None
                    d = (
                        distance(origin, target.pos, grid)
                        if r.measures_after_reaction()
                        else at_declaration
                    )
                    b.ops.emit(
                        RangePenalized(
                            shooter.id,
                            target.id,
                            d,
                            r.band(d, weapon.ranges, weapon.band_width),
                            attack.penalty,
                        )
                    )
                melee = blocks_in_melee(
                    b, shooter, target, melee_at_declaration, _purchases(target, squares)
                )
                from stamina_engine.engine.procedures.magic import offer_arcane_shield
                from stamina_engine.spells.effects import (
                    aura_damage_reduction,
                    bless_damage_bonus,
                    effective_armor,
                    effective_defense_bonuses,
                )

                bless_dmg = bless_damage_bonus(b.state, shooter)
                if bless_dmg:
                    attack = replace(attack, penalty=attack.penalty - bless_dmg)
                interpose_bonus = offer_interpose_and_intercept(
                    b, shooter, target, attack, use_melee=melee
                )
                bonus = r.cover_bonus(int(level))
                sw_attack = offer_shield_wall(
                    b, shooter, target, attack, use_melee=melee, cover_bonus=bonus
                )
                arcane_bonus = offer_arcane_shield(
                    b, shooter, target, sw_attack, use_melee=melee
                )
                aura_red = aura_damage_reduction(b.state, b.field, b.rules.grid, target)
                if aura_red > 0 and sw_attack.total > 0:
                    b.ops.mark_aura_prot_used(target)
                    sw_attack = replace(sw_attack, penalty=sw_attack.penalty + aura_red)
                md_sp, rd_sp, _ = effective_defense_bonuses(
                    b.state, b.field, b.rules.grid, target
                )
                spell_def = md_sp if melee else rd_sp
                defense = max(
                    0,
                    shot_defense(b, shooter, target, int(level), dived, melee)
                    + interpose_bonus
                    + arcane_bonus
                    + spell_def,
                )
                faced = max(0, effective_armor(b.state, target) - weapon.piercing)
                blocks = declare_blocks(
                    b,
                    shooter,
                    target,
                    sw_attack,
                    defense,
                    True,
                    bonus,
                    faced,
                    sw_attack.limit,
                    defense_kind="melee" if melee else "ranged",
                )
                outcome = armor_and_crits(
                    b, shooter, target, sw_attack, blocks, defense, pierce=weapon.piercing
                )
                b.ops.consume_guiding_ward(target)
                b.ops.consume_guiding_bolt_mark(target)
                b.ops.consume_dazzling_rebuke_next(target)
                lose_hp(b, target, outcome)
    if b.outcome is None and shooter.active and not b.rules.opportunity.point_blank_first():
        point_blank_oas(b, shooter, declared)
    if (
        weapon.is_thrown
        and b.outcome is None
        and shooter.active
        and "quick_throw" in shooter.profile.abilities
    ):
        quick_throw_draw(b, shooter, target)
    return True


def _dive_cover_level(target: CombatantState, raw: int, dived: bool) -> int:
    """Duck and Roll (Rogue T3): diving into open ground counts as half cover (+1 defense)."""
    if dived and raw == int(Cover.NONE) and "duck_and_roll" in target.profile.abilities:
        return int(Cover.HALF)
    return raw


def dive(
    b: Battle,
    shooter: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    level: Cover,
    at: Callable[[Cell | None], AttackRoll],
    declared_melee: bool = False,
    weapon: WeaponProfile | None = None,
) -> tuple[Cover, int, bool]:
    """Step 4: the target may react with off-turn movement (at most ranged.reaction_purchases
    purchases, if capped), or (Packet 0.13.0) spend 1 dash to drop prone in place, or spend
    2 movement squares via dashes to stand up. Returns (cover, movement_squares_spent, dived)."""
    if not target.active or b.field is None or target.pos is None:
        return level, 0, False
    r = b.rules.ranged
    cap = r.reaction_purchase_cap()
    most = None if cap is None else cap * max(1, target.gear.squares_per_purchase)
    moves = move_options(b, target, on_turn=False, max_squares=most)
    dive_prone_cost: int | None = None
    if (
        r.allows_dive_prone()
        and b.rules.movement.allows_prone()
        and not target.prone
        and (cap is None or cap >= 1)
    ):
        dash_extra = (
            target.gear.armor_action_extra + target.gear.armor_dash_extra + target.bind_action_extra
        )
        try:
            dive_prone_cost = b.pricing.off_turn_purchase(
                target.trackers, stamina=target.stamina, extra=dash_extra
            ).total
        except Unaffordable:
            dive_prone_cost = None
    can_dive_prone = dive_prone_cost is not None
    stand_cost = stand_up_cost(b, target, on_turn=False, max_squares=most)
    if moves is None and not can_dive_prone and stand_cost is None:
        return level, 0, False
    if moves is None:
        moves = MoveOptions(target.pos, False, 0, (0,), {}, frozenset(), frozenset())
    after = {
        d: _dive_cover_level(target, r.dive_cover(int(cover_from(b, shooter, target, d))), True)
        for d in moves.destinations
    }
    shot_weapon = weapon if weapon is not None else shooter.gear.weapon
    assert shot_weapon is not None
    rich = r.measures_after_reaction() or r.reaction_defense() > 0
    step_cost = b.rules.movement.prone_move_multiplier() if target.prone else 1

    def melee(d: Cell | None, squares: int) -> bool:
        return blocks_in_melee(
            b, shooter, target, declared_melee, _purchases(target, squares * step_cost), d
        )

    request = DiveRequest(
        target.id,
        b.observe(target.id),
        b.context.path(),
        shooter.id,
        attack.total,
        attack.crit_dice,
        int(level),
        moves,
        after,
        shot_defense(b, shooter, target, int(level), False, melee(None, 0)) if rich else None,
        {d: at(d).total for d in moves.destinations} if rich else {},
        (
            {
                d: shot_defense(b, shooter, target, after[d], True, melee(d, n))
                for d, n in moves.destinations.items()
            }
            if rich
            else {}
        ),
        faced_armor(target, shot_weapon) if rich else None,
        attack.limit,
        can_dive_prone,
        dive_prone_cost,
        stand_cost,
    )
    answer = b.broker.dive(request)
    if isinstance(answer, DropProne):
        dash_extra = (
            target.gear.armor_action_extra + target.gear.armor_dash_extra + target.bind_action_extra
        )
        with b.context.frame(f"dive {target.id}"):
            quote = b.pricing.off_turn_purchase(target.trackers, extra=dash_extra)
            b.ops.spend(target, quote, "off_turn_move")
            b.ops.set_prone(target, True)
        eff = Cover(_dive_cover_level(target, int(level), True))
        b.ops.emit(Dived(target.id, int(eff)))
        return eff, 0, True
    if isinstance(answer, StandUp):
        with b.context.frame(f"dive {target.id}"):
            stand_up(b, target, on_turn=False)
        return level, b.rules.movement.prone_stand_squares(), False
    if not isinstance(answer, Move) or not answer.path:
        return level, 0, False
    with b.context.frame(f"dive {target.id}"):
        moved_sq = move(b, target, answer.path, on_turn=False, drop_prone=answer.drop_prone)
    if moved_sq <= 0:
        return level, 0, False
    new = Cover(_dive_cover_level(target, r.dive_cover(int(cover_from(b, shooter, target))), True))
    b.ops.emit(Dived(target.id, int(new)))
    return new, moved_sq * step_cost, True


def point_blank_oas(
    b: Battle, shooter: CombatantState, declared: tuple[str, ...] | None = None
) -> None:
    """Shooting within an enemy's reach provokes from every enemy threatening the shooter,
    once the shot has resolved; with declared given (0.10.0), only from those that also
    threatened it when the shot was declared."""
    if not b.rules.opportunity.attacks_allowed() or shooter.pos is None:
        return
    threatening = b.arena.threatening(b.state, shooter, shooter.pos)
    if declared is not None:
        threatening = tuple(e for e in threatening if e in declared)
    if not threatening:
        return
    if b.rules.off_turn.order_mode() == "ascending_initiative":
        threatening = tuple(reversed(threatening))
    square = shooter.pos
    with b.context.frame(f"point-blank {shooter.id}"):
        b.ops.emit(OpportunityProvoked(shooter.id, square, threatening))
        caps = tuple(reach_cap(b, b.state.get(e), square) for e in threatening)
        paid: tuple[str, ...] = ()
        if b.rules.opportunity.point_blank_avoid():
            paid = avoid(b, shooter, square, threatening, caps, True)
        oa = OAContext()
        for eid, cap in zip(threatening, caps, strict=True):
            oa.left_within(eid, cap, paid=eid in paid)
        for eid in threatening:
            if eid in paid:
                continue
            if b.outcome is not None or not shooter.active:
                return
            enemy = b.state.get(eid)
            if enemy.active:
                opportunity_attack(b, enemy, shooter, square, oa)


# --- drawing weapons ------------------------------------------------------------------


def draw_options(b: Battle, c: CombatantState, on_turn: bool) -> tuple[DrawOption, ...]:
    if not c.active or c.is_paralyzed:
        return ()
    out = []
    current = c.gear
    br = "battle_ready" in c.profile.abilities
    qh = "quick_hands" in c.profile.abilities
    b_extra = c.bind_action_extra
    for lo in c.profile.loadouts:
        q = b.pricing.draw(
            current,
            lo,
            on_turn=on_turn,
            used_weapon=c.used_weapon,
            bow_hands=c.bow_hands,
            trackers=c.trackers,
            battle_ready=br,
            quick_hands=qh,
            duelist_locked=c.duelist_extra_used if on_turn else False,
        )
        if q is not None and q.advances and b_extra:
            q = Quote(tuple(p + b_extra for p in q.parts), q.track, q.free_parts)
        if q is not None and q.total <= c.stamina:
            out.append(DrawOption(lo.name, q))
    return tuple(out)


def draw(b: Battle, c: CombatantState, loadout: str, on_turn: bool) -> None:
    cur = c.gear
    new = c.profile.loadout(loadout)
    q = b.pricing.draw(
        cur,
        new,
        on_turn=on_turn,
        used_weapon=c.used_weapon,
        bow_hands=c.bow_hands,
        trackers=c.trackers,
        battle_ready="battle_ready" in c.profile.abilities,
        quick_hands="quick_hands" in c.profile.abilities,
        duelist_locked=c.duelist_extra_used if on_turn else False,
    )
    assert q is not None
    if q.advances and c.bind_action_extra:
        q = Quote(
            tuple(p + c.bind_action_extra for p in q.parts), q.track, q.free_parts
        )
    if q.total or q.advances:
        b.ops.spend(c, q, "draw")
    b.ops.draw(c, loadout, q.total)


def react_draw(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    ranged: bool,
) -> bool:
    """Step 4 (Reactions): draw a weapon after seeing the roll, before blocking (0.12.1)."""
    if not b.rules.ranged.allows_reaction_draw() or not target.active or target.is_paralyzed:
        return False
    draws = draw_options(b, target, on_turn=False)
    if not draws:
        return False
    req = ReactDrawRequest(
        target.id,
        b.observe(target.id),
        b.context.path(),
        attacker.id,
        attack.total,
        attack.crit_dice,
        ranged,
        draws,
    )
    answer = b.broker.react_draw(req)
    if isinstance(answer, Draw):
        draw(b, target, answer.loadout, on_turn=False)
        return True
    return False


def quick_throw_draw_options(b: Battle, c: CombatantState) -> tuple[DrawOption, ...]:
    """Quick Throw (Fighter T1 / Rogue T1): loadouts reachable by drawing 1 weapon into a free
    hand immediately after throwing, with 0 stamina and no action (armor & shield unchanged)."""
    if not c.active:
        return ()
    cur = c.gear
    cur_counts = Counter(w.name for w in (cur.weapon, cur.off_hand_weapon) if w is not None)
    out: list[DrawOption] = []
    for lo in c.profile.loadouts:
        if lo.armor_name != cur.armor_name or lo.shield != cur.shield:
            continue
        new_counts = Counter(w.name for w in (lo.weapon, lo.off_hand_weapon) if w is not None)
        if not all(new_counts[k] >= v for k, v in cur_counts.items()):
            continue
        if (
            cur.weapon is not None
            and lo.weapon is not None
            and cur.weapon.name == lo.weapon.name
            and cur.weapon.grip != lo.weapon.grip
        ):
            continue
        if sum((new_counts - cur_counts).values()) != 1:
            continue
        out.append(DrawOption(lo.name, Quote(())))
    return tuple(out)


def quick_throw_draw(b: Battle, shooter: CombatantState, target: CombatantState) -> bool:
    """Quick Throw (Fighter T1 / Rogue T1): immediately after throwing a held weapon, offer a
    free weapon draw (0 stamina, not an action) into a free hand."""
    draws = quick_throw_draw_options(b, shooter)
    if not draws:
        return False
    req = ReactDrawRequest(
        shooter.id,
        b.observe(shooter.id),
        b.context.path(),
        target.id,
        0,
        0,
        True,
        draws,
        reason="quick_throw",
    )
    answer = b.broker.react_draw(req)
    if isinstance(answer, Draw):
        b.ops.draw(shooter, answer.loadout, 0)
        b.ops.ability_used(shooter, "quick_throw", "post_throw", 0)
        return True
    return False
