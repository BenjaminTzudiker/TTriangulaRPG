"""A melee attack, as the packet's eight steps (Packet: Attack Procedure).

An opportunity attack (M2) is this procedure with off-turn pricing and the OA cap.
"""

from collections.abc import Callable
from dataclasses import replace

from stamina_engine.abilities import framework as abilities
from stamina_engine.abilities.candidates_tree import effective_hold_on
from stamina_engine.abilities.tree import heavy_impact_min_steps
from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    BlocksRequest,
    CommitChoice,
    Commitment,
    DiveRequest,
    ForcedMoveRequest,
    ForceMove,
    Move,
    MoveOptions,
    SustainedView,
    SweepArc,
    UnshakenRequest,
    UseAbility,
)
from stamina_engine.engine.arena import bodies
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.events import (
    AttackAvoided,
    AttackDeclared,
    AttackResolved,
    AttackRolled,
    BlocksDeclared,
    LockedDown,
)
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import (
    distance,
    forced_move_squares,
    neighbours,
    reach_cells,
    step_allowed,
    sweep_arcs,
)
from stamina_engine.grid.pathing import Passage
from stamina_engine.grid.threat import primary_melee_weapon
from stamina_engine.model.derive import WeaponProfile
from stamina_engine.model.state import CombatantState
from stamina_engine.rules.block_solver import block_options
from stamina_engine.rules.exchange import AttackRoll, Blocks, Outcome, resolve, roll_attack
from stamina_engine.rules.pricing import Quote, Track
from stamina_engine.spells.effects import (
    aura_damage_reduction,
    bless_damage_bonus,
    effective_armor,
    effective_defense_bonuses,
    effective_hold_resilience,
)

cites = (
    "Packet: Attack Procedure",
    "Packet: Melee Attacks",
    "Packet: Actions and Escalation",
    "Packet: Blocking",
    "Packet: Armor",
    "Packet: Critical Hits",
    "Packet: Weapon Properties",
    "Ledger CB-1",
    "Ledger CB-2",
    "Ledger CB-3",
    "Ledger CB-4",
    "Ledger CB-6",
    "Ledger CB-7",
)


def heavy_impact_pierce(
    attacker: CombatantState, weapon: WeaponProfile, steps: int, *, is_oa: bool = False
) -> int:
    """Heavy Impact (Fighter T2 / Barbarian T2, Packet 0.13.5): heavy melee attacks committing
    3+ steps (2+ at STR 3+, 1+ at STR 5+, including OAs at STR 5+) gain Piercing 1."""
    if "heavy_impact" not in attacker.profile.abilities or weapon.ranged or weapon.base != 3:
        return 0
    strength = attacker.gear.attributes.STR
    if is_oa:
        return 1 if (strength >= 5 and steps >= 1) else 0
    return 1 if steps >= heavy_impact_min_steps(strength) else 0


def apply_disrupting_strike(
    b: Battle, attacker: CombatantState, target: CombatantState, injury: int, window: str
) -> None:
    """Disrupting Strike (Monk T3, Packet 0.13.5): whenever a melee attack deals >=1 HP damage
    to an enemy, increase that enemy's escalation by +1."""
    if (
        injury >= 1
        and "disrupting_strike" in attacker.profile.abilities
        and target.team != attacker.team
        and target.active
    ):
        b.ops.add_escalation(target, 1, source="disrupting_strike", by=attacker.id)
        b.ops.ability_used(attacker, "disrupting_strike", window, 0)


def offer_bind_the_blade(
    b: Battle, attacker: CombatantState, target: CombatantState, attack: AttackRoll
) -> int:
    """Bind the Blade (Fighter T3, Packet 0.13.5): in Duelist empty-off-hand grip, spend 1 held
    stamina from your hold on a melee attacker in Step 4 for +1 Melee Defense."""
    if (
        b.outcome is not None
        or not target.active
        or "bind_the_blade" not in target.profile.abilities
        or not target.gear.duelist_active
    ):
        return 0
    facts: dict[str, int | str] = {
        "attacker": attacker.id,
        "damage": attack.total,
        "crit_dice": attack.crit_dice,
        "defense": target.gear.melee_defense,
    }
    if abilities.window(b, target, "bind_the_blade", facts) == "bind_the_blade":
        return 1
    return 0


def offer_shield_wall(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    *,
    use_melee: bool,
    cover_bonus: int = 0,
) -> AttackRoll:
    """Shield Wall (Fighter T3, Packet 0.13.5): while using a shield, spend 1 then 2 held
    stamina on an adjacent ally (or one reached via Intercept) for up to 2 non-action perfect
    blocks using your Defense (+ ally cover), without raising the ally's block escalation."""
    if b.outcome is not None or not target.active or attack.total <= 0:
        return attack
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    for aid in order:
        if b.outcome is not None or not target.active:
            return attack
        ally = b.state.get(aid)
        if (
            ally.id == target.id
            or ally.team != target.team
            or not ally.active
            or ally.gear.shield is None
            or "shield_wall" not in ally.profile.abilities
        ):
            continue
        held = ally.holds.get(target.id, 0)
        if held < 1:
            continue
        adjacent = (
            True
            if b.field is None
            else (
                ally.pos is not None
                and target.pos is not None
                and distance(ally.pos, target.pos, b.rules.grid) <= 1
            )
        )
        if not adjacent:
            continue
        sw_def = (
            ally.gear.melee_defense if use_melee else ally.gear.ranged_defense
        ) + cover_bonus
        facts: dict[str, int | str] = {
            "target": target.id,
            "attacker": attacker.id,
            "damage": attack.total,
            "crit_dice": attack.crit_dice,
            "sw_defense": sw_def,
            "use_melee": int(use_melee),
            "held": held,
        }
        used = abilities.window(b, ally, "shield_wall", facts)
        if used in ("shield_wall_1", "shield_wall_2"):
            n = 2 if used == "shield_wall_2" else 1
            return replace(attack, penalty=attack.penalty + n * sw_def)
    return attack


def offer_merciless(
    b: Battle, attacker: CombatantState, wounded_enemies: list[CombatantState]
) -> bool:
    """Merciless (Rogue T3 / Barbarian T3, Packet 0.13.5): once on your turn, after a non-OA
    melee attack deals >=1 HP damage to an enemy in melee reach, make an OA against it,
    immediately ending your turn straight into end-of-turn holds and recovery."""
    if (
        b.outcome is not None
        or b.state.turn_of != attacker.id
        or not attacker.active
        or "merciless" not in attacker.profile.abilities
        or attacker.merciless_ended_turn
    ):
        return False
    from stamina_engine.engine.procedures.opportunity import (
        OAContext,
        can_make_oa,
        opportunity_attack,
    )

    for enemy in wounded_enemies:
        if b.outcome is not None or not attacker.active:
            return False
        if not enemy.active or enemy.team == attacker.team:
            continue
        if b.field is not None and (
            enemy.pos is None
            or attacker.id not in b.arena.threatening(b.state, enemy, enemy.pos)
        ):
            continue
        sq = enemy.pos or (0, 0)
        oa = OAContext()
        if not can_make_oa(b, attacker, enemy, sq, oa):
            continue
        with b.context.frame(f"merciless {attacker.id}"):
            res = opportunity_attack(b, attacker, enemy, sq, oa)
        if res.acted:
            if attacker.active:
                b.ops.mark_merciless_end_turn(attacker)
            return True
    return False


def sand_in_the_eyes_targets(
    b: Battle, c: CombatantState, max_spend: int | None = None
) -> tuple[tuple[str, ...], int | None]:
    """Sand in the Eyes (Rogue T1, Packet 0.13.5): adjacent active enemies not yet hit since
    their last turn ended, when `c` has a free hand and can afford the base-1 action."""
    if (
        not c.active
        or "sand_in_the_eyes" not in c.profile.abilities
        or not c.gear.has_free_hand
    ):
        return (), None
    quote = b.pricing.sand_in_the_eyes(
        c.trackers, extra=c.gear.armor_action_extra + c.bind_action_extra
    )
    limit = c.stamina if max_spend is None else min(c.stamina, max_spend)
    if quote.total > limit:
        return (), None
    out: list[str] = []
    for o in b.state.enemies_of(c):
        if not o.active or o.sand_in_the_eyes_hit:
            continue
        if b.field is None or (
            c.pos is not None
            and o.pos is not None
            and o.pos in reach_cells(b.field, c.pos, 1, b.rules.grid)
        ):
            out.append(o.id)
    return (tuple(out), quote.total) if out else ((), None)


def sand_in_the_eyes(
    b: Battle,
    actor: CombatantState,
    target: CombatantState,
    *,
    on_commit: Callable[[int], None] | None = None,
    before_resolve: Callable[[], bool] | None = None,
) -> bool:
    """Resolve Sand in the Eyes (Rogue T1, Packet 0.13.5). Pays first, runs optional slip,
    then increases target's escalation by +1. Returns True if applied, False if slip failed."""
    quote = b.pricing.sand_in_the_eyes(
        actor.trackers, extra=actor.gear.armor_action_extra + actor.bind_action_extra
    )
    with b.context.frame(f"sand_in_the_eyes {actor.id}->{target.id}"):
        if on_commit is not None:
            on_commit(quote.total)
        b.ops.spend(actor, quote, "ability:sand_in_the_eyes")
        if before_resolve is not None and not before_resolve():
            if b.outcome is None:
                b.ops.emit(AttackAvoided(actor.id, target.id))
            return False
        window = "turn" if b.state.turn_of == actor.id else "off_turn"
        b.ops.add_escalation(target, 1, source="sand_in_the_eyes", by=actor.id)
        b.ops.ability_used(actor, "sand_in_the_eyes", window, 0)
        return True


def melee_attack(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    max_spend: int | None = None,
    on_commit: Callable[[int], None] | None = None,
    allow_withdraw: bool = True,
    before_roll: Callable[[], bool] | None = None,
    circle_guard_slip: bool = False,
) -> bool:
    """Step 1, declaring the target, came with the TurnCommand (or OffTurnMove for Rogue's
    Opportunist). Returns True if the attack was declared and paid, False if withdrawn.

    before_roll runs after the steps are paid and before the roll (Packet 0.13.4 Opportunist:
    the free slip). If it returns False, the attack is lost: the stamina stays spent and
    nothing is rolled."""
    weapon = primary_melee_weapon(attacker.gear)
    assert weapon is not None
    with b.context.frame(f"attack {attacker.id}->{target.id}"):
        declared_ability = abilities.window(b, attacker, "declare_attack", {"target": target.id})
        heavy_extra = 1 if declared_ability == "heavy_swing" else 0
        use_cornered = declared_ability == "cornered"
        prone_extra = b.rules.movement.prone_stamina_extra() if attacker.prone else 0
        measured_tempo_active = (
            b.state.turn_of == attacker.id
            and "measured_tempo" in attacker.profile.abilities
            and attacker.gear.duelist_active
            and not attacker.measured_tempo_used
        )
        many_hands_active = (
            not measured_tempo_active
            and b.state.turn_of == attacker.id
            and "many_hands" in attacker.profile.abilities
            and target.team != attacker.team
            and bool(attacker.attacked_enemies_turn)
            and target.id not in attacker.attacked_enemies_turn
            and attacker.many_hands_used < 2
        )
        circle_guard_active = (
            not measured_tempo_active
            and not many_hands_active
            and "circle_the_guard" in attacker.profile.abilities
            and target.team != attacker.team
            and (
                (
                    b.state.turn_of == attacker.id
                    and not attacker.circle_guard_turn_used
                    and target.id in attacker.circled_enemies_turn
                )
                or (
                    b.state.turn_of is None
                    and not attacker.circle_guard_opp_used
                    and (circle_guard_slip or target.id in attacker.circled_enemies_opp)
                )
            )
        )
        commit_info = declare_steps(
            b,
            attacker,
            target,
            weapon,
            heavy_extra
            + attacker.gear.armor_action_extra
            + attacker.bind_action_extra
            + prone_extra,
            max_spend=max_spend,
            on_commit=on_commit,
            freeze_first_step=(
                measured_tempo_active or many_hands_active or circle_guard_active
            ),
            use_cornered=use_cornered,
            allow_withdraw=allow_withdraw,
        )
        if commit_info is None:
            return False
        steps, max_step_cost, sweep_cells = commit_info
        if measured_tempo_active:
            b.ops.mark_measured_tempo(attacker)
        if circle_guard_active:
            b.ops.mark_circle_guard(attacker, on_turn=(b.state.turn_of == attacker.id))
        if before_roll is not None and not before_roll():
            if b.outcome is None:
                b.ops.emit(AttackAvoided(attacker.id, target.id))
            return True
        if b.state.turn_of == attacker.id and target.team != attacker.team:
            b.ops.record_melee_target(attacker, target.id, used_many_hands=many_hands_active)
        hi_pierce = heavy_impact_pierce(attacker, weapon, steps, is_oa=False)
        attack = roll(b, attacker, weapon, steps)
        bless_dmg = bless_damage_bonus(b.state, attacker)
        if bless_dmg:
            attack = replace(attack, penalty=attack.penalty - bless_dmg)
        step1_attack = AttackRoll((attack.steps[0],), penalty=-bless_dmg) if sweep_cells else attack
        # Collect swept secondary targets before primary resolution mutates positions/status.
        swept_targets: list[CombatantState] = []
        if sweep_cells and b.field is not None:
            seen_ids = {attacker.id, target.id}
            for cell in sweep_cells:
                for occ in b.state.at(cell):
                    if occ.active and occ.id not in seen_ids:
                        seen_ids.add(occ.id)
                        swept_targets.append(occ)
        wounded_all: list[CombatantState] = []
        wounded_enemies: list[CombatantState] = []
        wounded_enemy = False
        slip_bonus = offer_slip_away(b, attacker, target, attack, weapon)
        if (
            b.outcome is None
            and target.active
            and not reactions(b, attacker, target, attack, weapon)
        ):
            from stamina_engine.engine.procedures.magic import offer_arcane_shield

            interpose_bonus = offer_interpose_and_intercept(
                b, attacker, target, attack, use_melee=True
            )
            bind_bonus = offer_bind_the_blade(b, attacker, target, attack)
            sw_attack = offer_shield_wall(b, attacker, target, attack, use_melee=True)
            arcane_bonus = offer_arcane_shield(b, attacker, target, sw_attack, use_melee=True)
            aura_red = aura_damage_reduction(b.state, b.field, b.rules.grid, target)
            if aura_red > 0 and sw_attack.total > 0:
                b.ops.mark_aura_prot_used(target)
                sw_attack = replace(sw_attack, penalty=sw_attack.penalty + aura_red)
            md_spell, _, _ = effective_defense_bonuses(b.state, b.field, b.rules.grid, target)
            defense = max(
                0,
                target.gear.melee_defense
                + slip_bonus
                + interpose_bonus
                + bind_bonus
                + arcane_bonus
                + md_spell,
            )
            faced = max(0, effective_armor(b.state, target) - weapon.piercing - hi_pierce)
            blocks = declare_blocks(
                b, attacker, target, sw_attack, defense=defense, armor=faced
            )
            _apply_off_balance(b, attacker, target, blocks)
            outcome = armor_and_crits(
                b,
                attacker,
                target,
                sw_attack,
                blocks,
                defense=defense,
                pierce=2 * heavy_extra + weapon.piercing + hi_pierce,
            )
            b.ops.consume_guiding_ward(target)
            b.ops.consume_guiding_bolt_mark(target)
            b.ops.consume_dazzling_rebuke_next(target)
            lose_hp(b, target, outcome)
            apply_disrupting_strike(b, attacker, target, outcome.injury, "melee")
            if outcome.injury >= 1:
                wounded_all.append(target)
                if target.team != attacker.team:
                    wounded_enemy = True
                    wounded_enemies.append(target)
            if blocks.perfect and b.outcome is None:
                riposte(b, target, attacker, blocks=blocks, outcome=outcome)
        # Resolve swept creatures against step 1 only (Packet: Sweep).
        for secondary in swept_targets:
            if b.outcome is not None or not secondary.active:
                continue
            with b.context.frame(f"sweep {attacker.id}->{secondary.id}"):
                s_slip = offer_slip_away(b, attacker, secondary, step1_attack, weapon)
                if b.outcome is not None or not secondary.active:
                    continue
                if reactions(b, attacker, secondary, step1_attack, weapon):
                    continue
                from stamina_engine.engine.procedures.magic import offer_arcane_shield

                s_interpose = offer_interpose_and_intercept(
                    b, attacker, secondary, step1_attack, use_melee=True
                )
                s_bind = offer_bind_the_blade(b, attacker, secondary, step1_attack)
                s_sw_attack = offer_shield_wall(
                    b, attacker, secondary, step1_attack, use_melee=True
                )
                s_arcane = offer_arcane_shield(
                    b, attacker, secondary, s_sw_attack, use_melee=True
                )
                s_aura = aura_damage_reduction(b.state, b.field, b.rules.grid, secondary)
                if s_aura > 0 and s_sw_attack.total > 0:
                    b.ops.mark_aura_prot_used(secondary)
                    s_sw_attack = replace(s_sw_attack, penalty=s_sw_attack.penalty + s_aura)
                s_md_spell, _, _ = effective_defense_bonuses(
                    b.state, b.field, b.rules.grid, secondary
                )
                s_def = max(
                    0,
                    secondary.gear.melee_defense
                    + s_slip
                    + s_interpose
                    + s_bind
                    + s_arcane
                    + s_md_spell,
                )
                s_faced = max(0, effective_armor(b.state, secondary) - weapon.piercing - hi_pierce)
                s_blocks = declare_blocks(
                    b,
                    attacker,
                    secondary,
                    s_sw_attack,
                    defense=s_def,
                    armor=s_faced,
                )
                _apply_off_balance(b, attacker, secondary, s_blocks)
                s_out = armor_and_crits(
                    b,
                    attacker,
                    secondary,
                    s_sw_attack,
                    s_blocks,
                    defense=s_def,
                    pierce=2 * heavy_extra + weapon.piercing + hi_pierce,
                )
                b.ops.consume_guiding_ward(secondary)
                b.ops.consume_guiding_bolt_mark(secondary)
                b.ops.consume_dazzling_rebuke_next(secondary)
                lose_hp(b, secondary, s_out)
                apply_disrupting_strike(b, attacker, secondary, s_out.injury, "melee")
                if s_out.injury >= 1:
                    wounded_all.append(secondary)
                    if secondary.team != attacker.team:
                        wounded_enemy = True
                        wounded_enemies.append(secondary)
                if s_blocks.perfect and b.outcome is None:
                    riposte(b, secondary, attacker, blocks=s_blocks, outcome=s_out)
        if (
            b.outcome is None
            and wounded_enemy
            and attacker.active
            and b.state.turn_of == attacker.id
        ):
            abilities.window(
                b,
                attacker,
                "on_melee_wound",
                {
                    "target": target.id,
                    "weapon_base": weapon.base,
                    "max_step_cost": max_step_cost,
                    "injury": 1,
                },
            )
        if b.outcome is None and wounded_all:
            offer_shove(b, attacker, wounded_all)
        ended_merciless = (
            offer_merciless(b, attacker, wounded_enemies)
            if (b.outcome is None and wounded_enemies)
            else False
        )
        if (
            not ended_merciless
            and b.outcome is None
            and attacker.active
            and target.team != attacker.team
        ):
            offer_duelist_footwork(b, attacker, target)
        return True


def _build_sweep_arcs(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    weapon: WeaponProfile,
    min_step_cost: int,
    limit: int,
) -> tuple[SweepArc, ...]:
    """Legal Sweep arcs (Fighter T2 / Barbarian T1) affordable with at least 1 step."""
    if (
        "sweep" not in attacker.profile.abilities
        or weapon.ranged
        or weapon.base != 3
        or attacker.gear.attributes.STR <= 0
        or b.field is None
        or attacker.pos is None
        or target.pos is None
    ):
        return ()
    raw = sweep_arcs(
        b.field, attacker.pos, target.pos, attacker.gear.attributes.STR, b.rules.grid
    )
    out: list[SweepArc] = []
    for cells in raw:
        extra_cost = 2 * len(cells)
        if min_step_cost + extra_cost > limit:
            continue
        hit_ids: list[str] = []
        for cell in cells:
            for occ in b.state.at(cell):
                if occ.active and occ.id not in (attacker.id, target.id):
                    hit_ids.append(occ.id)
        out.append(SweepArc(cells, extra_cost, tuple(hit_ids)))
    return tuple(out)


def declare_steps(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    weapon: WeaponProfile,
    extra: int = 0,
    max_spend: int | None = None,
    on_commit: Callable[[int], None] | None = None,
    freeze_first_step: bool = False,
    use_cornered: bool = False,
    allow_withdraw: bool = True,
) -> tuple[int, int, tuple[Cell, ...]] | None:
    """Step 2: declare every step (and optional Sweep arc) before rolling.
    Returns (total_steps, max_step_cost, sweep_cells) or None if withdrawn."""
    limit = attacker.stamina if max_spend is None else min(attacker.stamina, max_spend)
    quotes: list[Quote] = []
    while True:
        quote = b.pricing.melee_attack(
            weapon.base,
            len(quotes) + 1,
            attacker.trackers,
            light=weapon.light,
            extra=extra,
            freeze_first_step=freeze_first_step,
        )
        if quote.total > limit:
            break
        quotes.append(quote)
    arcs = (
        _build_sweep_arcs(b, attacker, target, weapon, quotes[0].total, limit)
        if quotes
        else ()
    )
    request = Commitment(
        attacker.id,
        b.observe(attacker.id),
        b.context.path(),
        target.id,
        tuple(quotes),
        sweep_arcs=arcs,
        stamina=limit,
        allow_withdraw=allow_withdraw,
    )
    choice = b.broker.commitment(request)
    steps = choice.steps if isinstance(choice, CommitChoice) else choice
    sweep_cells = choice.sweep_cells if isinstance(choice, CommitChoice) else ()
    if steps == 0:
        return None  # declaration withdrawn
    paid_quote = quotes[steps - 1]
    sweep_cost = 2 * len(sweep_cells)
    if on_commit is not None:
        on_commit(paid_quote.total + sweep_cost)
    total_steps = steps + (1 if use_cornered else 0)
    b.ops.emit(AttackDeclared(attacker.id, target.id, total_steps))
    b.ops.spend(attacker, paid_quote, "attack")
    if sweep_cost:
        b.ops.spend(attacker, Quote((sweep_cost,), Track.NONE), "sweep")
    if use_cornered:
        b.ops.mark_cornered(attacker)
        b.ops.spend(attacker, Quote((0,), Track.ON_TURN), "ability:cornered")
    if b.state.turn_of == attacker.id:
        b.ops.use_weapon(attacker)
        b.ops.record_steps(attacker, paid_quote.parts)
    elif b.rules.ranged.uses_modern_draw():
        b.ops.use_weapon(attacker)
    return total_steps, max(paid_quote.parts, default=0), sweep_cells


def roll(b: Battle, attacker: CombatantState, weapon: WeaponProfile, steps: int) -> AttackRoll:
    """Step 3: roll and total; note the critical dice."""
    attack = roll_attack(weapon, steps, b.rules.crit, b.dice.dice(f"attack:{attacker.id}"))
    faces = tuple(f for s in attack.steps for f in s.faces)
    b.ops.emit(AttackRolled(attacker.id, faces, attack.total, attack.crit_dice))
    return attack


def _apply_off_balance(
    b: Battle, attacker: CombatantState, target: CombatantState, blocks: Blocks
) -> None:
    """Off-Balance (Rogue T2, Packet 0.13.4): grazing block on your melee attack disables
    non-hold OA stamina spending until the end of the next turn (1 turn end if in a dash phase,
    2 turn ends if during a turn)."""
    if (
        blocks.grazing > 0
        and "off_balance" in attacker.profile.abilities
        and target.team != attacker.team
        and target.active
    ):
        turns = 1 if b.state.turn_of is None else 2
        b.ops.set_off_balance(target, turns)
        b.ops.ability_used(attacker, "off_balance", "melee", 0)


def offer_slip_away(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    weapon: WeaponProfile,
) -> int:
    """Slip Away (Rogue T2: +1 MD) & Clean Escape (Rogue T3: +2 MD): Step-4 reaction against a
    non-OA melee attack. Take 1 dash ending outside the attacker's melee reach (no OA from the
    attacker unless it holds you) to raise Melee Defense against this attack."""
    if (
        b.outcome is not None
        or not target.active
        or "slip_away" not in target.profile.abilities
        or b.field is None
        or target.pos is None
        or attacker.pos is None
    ):
        return 0
    from stamina_engine.engine.procedures.movement import move, move_options

    max_sq = max(1, target.gear.squares_per_purchase)
    moves = move_options(b, target, on_turn=False, max_squares=max_sq)
    if moves is None:
        return 0
    out_dests = {
        d: n
        for d, n in moves.destinations.items()
        if attacker.id not in b.arena.threatening(b.state, target, d)
    }
    if not out_dests:
        return 0
    filtered = MoveOptions(
        moves.start,
        False,
        moves.max_squares,
        moves.price_by_length,
        out_dests,
        moves.no_entry,
        moves.no_stop,
    )
    md_bonus = 2 if "clean_escape" in target.profile.abilities else 1
    with b.context.frame(f"slip_away {target.id}"):
        req = DiveRequest(
            target.id,
            b.observe(target.id),
            b.context.path(),
            attacker.id,
            attack.total,
            attack.crit_dice,
            0,
            filtered,
            {},
            defense=target.gear.melee_defense,
            damage_after={d: attack.total for d in out_dests},
            defense_after={d: target.gear.melee_defense + md_bonus for d in out_dests},
            armor=faced_armor(target, weapon),
            melee_dive_bonus=md_bonus,
        )
        ans = b.broker.dive(req)
        if not isinstance(ans, Move) or not ans.path:
            return 0
        held = (
            b.rules.opportunity.holds_on()
            and effective_hold_on(b, attacker, target, in_reach=True) > 0
        )
        move(
            b,
            target,
            ans.path,
            on_turn=False,
            drop_prone=ans.drop_prone,
            skip_enemies=frozenset() if held else frozenset({attacker.id}),
        )
        if (
            b.outcome is None
            and target.active
            and target.pos is not None
            and attacker.id not in b.arena.threatening(b.state, target, target.pos)
        ):
            ab = "clean_escape" if md_bonus >= 2 else "slip_away"
            b.ops.ability_used(target, ab, "reactions", 0)
            return md_bonus
    return 0


def offer_duelist_footwork(
    b: Battle, attacker: CombatantState, target: CombatantState
) -> None:
    """Duelist (Fighter T1 / Rogue T1, Packet 0.13.4): once on your turn, immediately after a
    melee attack against an enemy while in a Duelist loadout, spend all remaining free movement
    (enough to enter the square) to move 1 square without provoking from that enemy unless it
    holds you."""
    if (
        b.outcome is not None
        or b.state.turn_of != attacker.id
        or not attacker.active
        or not attacker.gear.duelist_active
        or attacker.duelist_footwork_used
        or b.field is None
        or attacker.pos is None
    ):
        return
    step_cost = b.rules.movement.prone_move_multiplier() if attacker.prone else 1
    if attacker.free_move_left < step_cost:
        return
    barriers = b.state.barrier_cells()
    passage = Passage.for_mover(
        b.rules.grid, attacker.id, attacker.team, bodies(b.state), barriers=barriers
    )
    dests = tuple(
        cell
        for cell in neighbours(b.field, attacker.pos, b.rules.grid, barriers)
        if cell not in passage.no_entry and cell not in passage.no_stop
    )
    if not dests:
        return
    with b.context.frame(f"duelist {attacker.id}"):
        req = ForcedMoveRequest(
            attacker.id,
            b.observe(attacker.id),
            b.context.path(),
            attacker.id,
            attacker.pos,
            dests,
            ability="duelist_footwork",
        )
        ans = b.broker.forced_move(req)
        if not isinstance(ans, ForceMove):
            return
        from stamina_engine.engine.procedures.movement import leave
        from stamina_engine.engine.procedures.opportunity import OAContext

        held = (
            b.rules.opportunity.holds_on()
            and effective_hold_on(b, target, attacker, in_reach=True) > 0
        )
        assert attacker.pos is not None
        frm = attacker.pos
        near_before = (
            {
                o.id
                for o in b.state.enemies_of(attacker)
                if o.active
                and o.pos is not None
                and (
                    distance(frm, o.pos, b.rules.grid) <= 1
                    or o.id in b.arena.threatening(b.state, attacker, frm)
                )
            }
            if "circle_the_guard" in attacker.profile.abilities
            else set()
        )
        locker = leave(
            b,
            attacker,
            frm,
            on_turn=True,
            oa=OAContext(),
            skip_enemies=frozenset() if held else frozenset({target.id}),
        )
        if locker is not None:
            b.ops.cancel_free_movement(attacker)
            b.ops.emit(LockedDown(locker, attacker.id, frm, "free"))
            return
        if b.outcome is None and attacker.active:
            b.ops.move_to(attacker, ans.dest, "free", squares=attacker.free_move_left)
            b.ops.end_move(attacker)
            b.ops.mark_duelist_footwork(attacker)
            b.ops.ability_used(attacker, "duelist", "turn", 0)
            if near_before and attacker.pos is not None:
                circled = [
                    o.id
                    for o in b.state.enemies_of(attacker)
                    if o.id in near_before
                    and o.active
                    and o.pos is not None
                    and attacker.id in b.arena.threatening(b.state, o, o.pos)
                ]
                if circled:
                    b.ops.record_circled(attacker, circled, on_turn=True)
            if b.objectives:
                b.check_end()


def reactions(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll | None = None,
    weapon: WeaponProfile | None = None,
    *,
    allow_withdrawal: bool = True,
) -> bool:
    """Step 4: reactions. Against a melee attack: Tactical Withdrawal, if the target has it
    (pay 2, move up to one off-turn purchase's squares; out of reach, the attack is avoided),
    and (from 0.12.1) drawing a weapon before blocking. Returns True if the attack is avoided."""
    if attack is None or weapon is None or not target.active:
        return False
    if allow_withdrawal:
        facts: dict[str, int | str] = {
            "attacker": attacker.id,
            "damage": attack.total,
            "crit_dice": attack.crit_dice,
        }
        if abilities.window(b, target, "reactions", facts) == "tactical_withdrawal":
            from stamina_engine.agents.decisions import DiveRequest, Move
            from stamina_engine.engine.procedures.movement import free_move_options, move

            moves = free_move_options(b, target, target.gear.squares_per_purchase)
            if moves is not None:
                request = DiveRequest(
                    target.id,
                    b.observe(target.id),
                    b.context.path(),
                    attacker.id,
                    attack.total,
                    attack.crit_dice,
                    0,
                    moves,
                    {},
                )
                answer = b.broker.dive(request)
                if isinstance(answer, Move):
                    move(b, target, answer.path, on_turn=False, prepaid=True)
            if target.active and not b.arena.in_reach(b.state, attacker, target, weapon):
                b.ops.emit(AttackAvoided(attacker.id, target.id))
                return True
    if target.active and b.rules.ranged.allows_reaction_draw():
        from stamina_engine.engine.procedures.ranged import react_draw

        react_draw(b, attacker, target, attack, ranged=False)
    return False


def offer_interpose_and_intercept(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    *,
    use_melee: bool,
) -> int:
    """Interpose (Fighter T1) & Intercept (Fighter T2): after an attack roll (and ranged dive)
    and before target declares blocks, an eligible shield-bearing ally may lend its shield
    defense bonus (+1 MD at STR 2+ or +1 RD at STR 1+) to an unshielded ally. At most one
    Interpose applies per attack. Returns the defense bonus granted (0 or 1+)."""
    if b.outcome is not None or not target.active or target.gear.shield is not None:
        return 0
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    for aid in order:
        if b.outcome is not None or not target.active:
            return 0
        ally = b.state.get(aid)
        if (
            ally.id == target.id
            or ally.team != target.team
            or not ally.active
            or ally.is_paralyzed
        ):
            continue
        if ally.gear.shield is None:
            continue
        bonus = ally.gear.shield_melee_bonus if use_melee else ally.gear.shield_ranged_bonus
        if bonus <= 0:
            continue
        adjacent = (
            True
            if b.field is None
            else (
                ally.pos is not None
                and target.pos is not None
                and distance(ally.pos, target.pos, b.rules.grid) <= 1
            )
        )
        if adjacent and "interpose" in ally.profile.abilities:
            facts: dict[str, int | str] = {
                "target": target.id,
                "attacker": attacker.id,
                "damage": attack.total,
                "crit_dice": attack.crit_dice,
                "use_melee": int(use_melee),
                "bonus": bonus,
            }
            if abilities.window(b, ally, "ally_attacked", facts) == "interpose":
                return bonus
        elif (
            not adjacent
            and "intercept" in ally.profile.abilities
            and b.field is not None
            and ally.pos is not None
            and target.pos is not None
        ):
            from stamina_engine.engine.procedures.movement import move, move_options

            moves = move_options(b, ally, on_turn=False)
            if moves is None:
                continue
            adj_dests = {
                d: n
                for d, n in moves.destinations.items()
                if distance(d, target.pos, b.rules.grid) <= 1
            }
            if not adj_dests:
                continue
            filtered = MoveOptions(
                moves.start,
                False,
                moves.max_squares,
                moves.price_by_length,
                adj_dests,
                moves.no_entry,
                moves.no_stop,
            )
            with b.context.frame(f"intercept {ally.id}->{target.id}"):
                req = DiveRequest(
                    ally.id,
                    b.observe(ally.id),
                    b.context.path(),
                    attacker.id,
                    attack.total,
                    attack.crit_dice,
                    0,
                    filtered,
                    {},
                    intercept_target=target.id,
                )
                ans = b.broker.dive(req)
                if isinstance(ans, Move) and ans.path:
                    move(b, ally, ans.path, on_turn=False, drop_prone=ans.drop_prone)
                    if ally.active:
                        b.ops.set_no_oa(ally)
                        b.ops.ability_used(ally, "intercept", "ally_attacked", 0)
                    if (
                        b.outcome is None
                        and ally.active
                        and target.active
                        and ally.pos is not None
                        and target.pos is not None
                        and distance(ally.pos, target.pos, b.rules.grid) <= 1
                    ):
                        return bonus
    return 0


def offer_shove(
    b: Battle, attacker: CombatantState, wounded: list[CombatantState]
) -> None:
    """Shove (Barbarian T1 / Monk T2), Stand Your Ground (Fighter T3), and Drive Through
    (Barbarian T3): once per attack, push a wounded target (STR <= yours) 1 square."""
    if (
        "shove" not in attacker.profile.abilities
        or b.outcome is not None
        or not attacker.active
        or b.field is None
        or attacker.pos is None
    ):
        return
    for target in wounded:
        if b.outcome is not None or not attacker.active:
            return
        if not target.active or target.pos is None:
            continue
        if target.gear.attributes.STR > attacker.gear.attributes.STR:
            continue
        barriers = b.state.barrier_cells()
        occupied = frozenset(
            o.pos
            for o in b.state.combatants
            if o.pos is not None
            and o is not target
            and (o.active or b.rules.grid.bodies_block_stop())
        ) | barriers
        dests = forced_move_squares(
            b.field, b.rules.grid, attacker.pos, target.pos, occupied, barriers
        )
        if not dests:
            continue
        with b.context.frame(f"shove {attacker.id}->{target.id}"):
            req = ForcedMoveRequest(
                attacker.id,
                b.observe(attacker.id),
                b.context.path(),
                target.id,
                target.pos,
                dests,
                ability="shove",
            )
            ans = b.broker.forced_move(req)
            if not isinstance(ans, ForceMove):
                continue
            resisted = (
                abilities.window(
                    b,
                    target,
                    "resist_forced_move",
                    {
                        "by": attacker.id,
                        "dest_x": ans.dest[0],
                        "dest_y": ans.dest[1],
                        "squares": 1,
                    },
                )
                == "stand_your_ground"
            )
            if resisted:
                return  # Shove used for this attack; resisted, so no Drive Through
            old_pos = target.pos
            b.ops.force_move(target, ans.dest, attacker.id)
            if b.objectives:
                b.check_end()
            # Drive Through (Barbarian T3): freely step into the adjacent vacated square.
            can_drive = (
                b.outcome is None
                and attacker.active
                and attacker.pos is not None
                and "drive_through" in attacker.profile.abilities
                and distance(attacker.pos, old_pos, b.rules.grid) == 1
                and step_allowed(
                    b.field,
                    attacker.pos,
                    old_pos,
                    b.rules.grid.corner_mode(),
                    b.state.barrier_cells(),
                )
                and not any(
                    o.active or b.rules.grid.bodies_block_stop() for o in b.state.at(old_pos)
                )
            )
            if (
                can_drive
                and abilities.window(
                    b,
                    attacker,
                    "drive_through",
                    {"target": target.id, "dest_x": old_pos[0], "dest_y": old_pos[1]},
                )
                == "drive_through"
            ):
                from stamina_engine.engine.procedures.movement import leave
                from stamina_engine.engine.procedures.opportunity import OAContext

                assert attacker.pos is not None
                locker = leave(
                    b,
                    attacker,
                    attacker.pos,
                    on_turn=(b.state.turn_of == attacker.id),
                    oa=OAContext(),
                    skip_enemies=frozenset({target.id}),
                )
                if locker is not None:
                    b.ops.emit(LockedDown(locker, attacker.id, attacker.pos, "slip"))
                elif b.outcome is None and attacker.active:
                    b.ops.move_to(attacker, old_pos, "off_turn", squares=0)
                    b.ops.end_move(attacker)
                    if b.objectives:
                        b.check_end()
            return  # Shove is once per attack


def riposte(
    b: Battle,
    defender: CombatantState,
    attacker: CombatantState,
    *,
    blocks: Blocks | None = None,
    outcome: Outcome | None = None,
) -> None:
    """Riposte (candidate ability): under 0.12.0+ (Packet: Abilities), triggers when
    perfect blocks alone stop all damage (≥1 perfect, 0 grazing, 0 to armor) of a non-OA melee
    attack within melee reach; under earlier strain presets, triggers after any perfect block."""
    if "riposte" not in defender.profile.abilities or not defender.active or not attacker.active:
        return
    if b.rules.resources.core_abilities_mode() == "in_fight":
        if blocks is None or outcome is None:
            return
        if blocks.perfect <= 0 or blocks.grazing > 0 or outcome.through_blocks > 0:
            return
        if b.field is not None and (
            attacker.pos is None
            or defender.id not in b.arena.threatening(b.state, attacker, attacker.pos)
        ):
            return
    from stamina_engine.engine.procedures.opportunity import OAContext, opportunity_attack

    with b.context.frame(f"riposte {defender.id}"):
        opportunity_attack(b, defender, attacker, attacker.pos or (0, 0), OAContext())


def prior_perfect(b: Battle, target: CombatantState, attacker: CombatantState) -> int:
    """Perfect blocks already counted toward this attack's escalation, by blocks.reset:
    0 in v0.9, where every attack starts over."""
    mode = b.rules.blocks.reset
    round_ = b.state.round
    if mode == "per_attacker_round":
        return target.perfect_blocks.get((attacker.id, round_), 0)
    if mode == "per_round":
        return sum(n for (_, r), n in target.perfect_blocks.items() if r == round_)
    return 0


def declare_blocks(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    defense: int | None = None,
    ranged: bool = False,
    cover: int = 0,
    armor: int | None = None,
    limit: int | None = None,
    *,
    defense_kind: str = "melee",
    mental_thresholds: tuple[tuple[int, str], ...] = (),
    spell: str | None = None,
) -> Blocks:
    """Step 5: the defender sees the total and the critical dice, then declares blocks.
    An incapacitated defender can't block (Assumptions register). defense defaults to Melee
    Defense; a ranged attack passes Ranged (or Melee) Defense plus its cover bonus, the armor
    it faces after Piercing, and its aim limit. Mental spells pass defense_kind='mental'."""
    if not target.active:
        return Blocks()
    if target.is_paralyzed and defense_kind != "mental":
        return Blocks()
    gear = target.gear
    defense = gear.melee_defense if defense is None else defense
    armor = effective_armor(b.state, target) if armor is None else armor
    flat = False
    free_perfect = 0
    if defense_kind != "mental":
        facts: dict[str, int | str] = {
            "attacker": attacker.id,
            "damage": attack.total,
            "crit_dice": attack.crit_dice,
            "defense": defense,
            "armor": armor,
            "ranged": int(ranged),
        }
        if limit is not None:
            facts["limit"] = limit
        used = abilities.window(b, target, "before_blocks", facts)
        flat = used == "monk_core"
        free_perfect = (
            3
            if used == "poised_guard_3"
            else (2 if used == "poised_guard_2" else (1 if used == "poised_guard_1" else 0))
        )
    if not target.active:
        return Blocks()
    if target.is_paralyzed and defense_kind != "mental":
        return Blocks()
    prior = prior_perfect(b, target, attacker)
    block_extra = b.rules.movement.prone_stamina_extra() if target.prone else 0
    options = block_options(
        attack.total,
        attack.crit_dice,
        defense,
        armor,
        target.stamina,
        b.rules,
        prior,
        ranged,
        flat,
        limit,
        free_perfect,
        block_extra,
    )
    request = BlocksRequest(
        target.id,
        b.observe(target.id),
        b.context.path(),
        attacker.id,
        attack.total,
        attack.crit_dice,
        defense,
        armor,
        target.stamina,
        prior,
        options.affordable,
        options.nondominated,
        ranged,
        cover,
        flat,
        limit,
        free_perfect,
        block_extra,
        defense_kind=defense_kind,
        mental_thresholds=mental_thresholds,
        spell=spell,
    )
    blocks = b.broker.blocks(request)
    b.ops.emit(BlocksDeclared(target.id, blocks.perfect, blocks.grazing, prior))
    quote = b.pricing.blocks(
        blocks.perfect,
        blocks.grazing,
        prior_perfect=prior,
        ranged=ranged,
        flat=flat,
        free_perfect=free_perfect,
        extra=block_extra,
    )
    if quote.total:
        b.ops.spend(target, quote, "block")
    b.ops.count_perfect_blocks(
        target, attacker.id, b.state.round, max(0, blocks.perfect - free_perfect)
    )
    return blocks


def _offer_abjuration_ward(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    blocks: Blocks,
    defense: int,
    armor: int,
    limit: int | None,
) -> int:
    """Abjuration Specialist (Elastic Arcane Ward, Packet 0.14.0): when you or a visible ally
    within INT squares would lose HP from a Melee or Ranged attack while you sustain at least
    one spell, drain held Sustain pips (1, 2, 3... + spell armor tax + 2 shield per block) to
    prevent `2 + even INT` damage per ward block. Any spell drained to 0 pips ends BEFORE Step 6
    (Resolve)."""
    if not b.rules.resources.allows_spells() or b.outcome is not None or not target.active:
        return 0
    pre = resolve(attack.total, attack.crit_dice, defense, armor, blocks, b.rules, limit)
    if pre.injury <= 0:
        return 0
    from stamina_engine.grid.los import can_see

    barriers = b.state.barrier_cells()
    order = b.state.order or tuple(c.id for c in b.state.combatants)
    total_reduction = 0
    for cid in order:
        caster = b.state.get(cid)
        if (
            not caster.active
            or caster.team != target.team
            or "abjuration_specialist" not in caster.profile.abilities
            or not caster.sustained
        ):
            continue
        if (
            caster.id != target.id
            and b.field is not None
            and (
                caster.pos is None
                or target.pos is None
                or distance(caster.pos, target.pos, b.rules.grid) > caster.gear.attributes.INT
                or not can_see(b.field, b.rules.grid, caster.pos, target.pos, barriers=barriers)
            )
        ):
            continue
        avail_pips = sum(s.held for s in caster.sustained)
        if avail_pips <= 0:
            continue
        int_val = caster.gear.attributes.INT
        block_val = 2 + 2 * (int_val // 2)
        tax = caster.gear.spell_armor_tax + (2 if caster.gear.shield is not None else 0)
        rem_through = max(0, pre.through_blocks + pre.leaked - total_reduction)
        if rem_through <= 0:
            break
        opts: list[AbilityOption] = []
        costs: dict[int, int] = {}
        n = 1
        cum = 0
        while True:
            cum += n + tax
            if cum > avail_pips:
                break
            opts.append(AbilityOption(f"abjuration_ward:{n}", Quote((cum,)), 0))
            costs[n] = cum
            if n * block_val >= rem_through:
                break
            n += 1
        if not opts:
            continue
        req = AbilityRequest(
            caster.id,
            b.observe(caster.id),
            b.context.path(),
            "abjuration_ward",
            tuple(opts),
            {
                "attacker": attacker.id,
                "target": target.id,
                "damage": attack.total,
                "injury_before": pre.injury,
                "block_val": block_val,
                "tax": tax,
                "avail_pips": avail_pips,
            },
        )
        ans = b.broker.ability(req)
        if isinstance(ans, UseAbility) and ans.name.startswith("abjuration_ward:"):
            chosen_n = int(ans.name.split(":", 1)[1])
            pips = costs[chosen_n]
            b.ops.drain_sustain_for_ward(caster, pips, protect_target=target.id)
            b.ops.ability_used(caster, ans.name, "abjuration_ward", 0)
            total_reduction += chosen_n * block_val
            break
    return total_reduction


def armor_and_crits(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    attack: AttackRoll,
    blocks: Blocks,
    defense: int | None = None,
    pierce: int = 0,
) -> Outcome:
    """Steps 6-8: optional Elastic Arcane Ward drain (Abjuration Specialist), armor (including
    Mage Ward, less 1 per critical die, less pierce), a shot's aim limit, then the crit effect."""
    gear = target.gear
    defense = gear.melee_defense if defense is None else defense
    pre_armor = max(0, effective_armor(b.state, target) - pierce)
    ward_red = _offer_abjuration_ward(
        b, attacker, target, attack, blocks, defense, pre_armor, attack.limit
    )
    armor = max(0, effective_armor(b.state, target) - pierce)
    outcome = resolve(
        attack.total,
        attack.crit_dice,
        defense,
        armor,
        blocks,
        b.rules,
        attack.limit,
        ward_reduction=ward_red,
    )
    b.ops.emit(
        AttackResolved(
            attacker.id,
            target.id,
            outcome.damage,
            outcome.crit_dice,
            outcome.through_blocks,
            outcome.leaked,
            outcome.armor_applied,
            outcome.injury,
        )
    )
    return outcome


def faced_armor(target: CombatantState, weapon: WeaponProfile) -> int:
    """The armor an attack with weapon faces, after its Piercing (Packet: Weapon
    Properties); what the defender is told when it blocks. Critical dice come off later."""
    return max(0, target.gear.armor - weapon.piercing)


def lose_hp(b: Battle, target: CombatantState, outcome: Outcome) -> None:
    """Step 8: the defender loses that much HP (polling reworked Unshaken when attack HP loss
    breaks holds, and Last Stand / Unbroken if active at <= 0 HP); the fight may end here."""
    from stamina_engine.abilities.candidates_tree import offer_stay_up
    from stamina_engine.model.state import min_active_hp

    min_hp = min_active_hp(
        target.profile.abilities,
        target.gear.attributes.WIL,
        target.profile.level,
        target.profile.hp_max,
        b.rules,
    )
    unshaken_keep: tuple[dict[str, int], int, tuple[str, ...]] | None = None
    if (
        outcome.injury > 0
        and target.hp - outcome.injury >= min_hp
        and b.rules.opportunity.holds_break_on_injury()
        and b.rules.resources.unshaken_behavior() == "keep_will"
        and "unshaken" in target.profile.abilities
        and target.gear.attributes.WIL > 0
    ):
        resilience = effective_hold_resilience(b.state, b.field, b.rules.grid, target)
        active_held = sum(target.holds.values()) + target.reach_hold + target.sustained_stamina
        wil = target.gear.attributes.WIL
        if outcome.injury > resilience and active_held > 0:
            if active_held <= wil:
                unshaken_keep = (
                    dict(target.holds),
                    target.reach_hold,
                    tuple(s.id for s in target.sustained),
                )
            else:
                s_views = tuple(
                    SustainedView(
                        id=s.id,
                        spell_id=s.spell_id,
                        caster_id=s.caster_id,
                        sustain_cost=s.sustain_cost,
                        targets=s.targets,
                        stat_value=s.stat_value,
                        barrier_id=s.barrier_id,
                        suppressed=s.suppressed,
                        held=s.held,
                    )
                    for s in target.sustained
                )
                ans = b.broker.unshaken(
                    UnshakenRequest(
                        target.id,
                        b.observe(target.id),
                        b.context.path(),
                        wil,
                        dict(target.holds),
                        target.reach_hold,
                        s_views,
                    )
                )
                unshaken_keep = (dict(ans.holds), ans.reach, ans.sustains)
    b.ops.injure(target, outcome.injury, unshaken_keep=unshaken_keep)
    if outcome.injury > 0:
        offer_stay_up(b, target)
    b.check_end()
