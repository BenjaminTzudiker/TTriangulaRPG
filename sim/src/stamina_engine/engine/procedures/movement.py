"""Movement, square by square (Packet: Free Movement, Dash, Triggers,
Avoiding Opportunity Attacks).

A move is a path the creature chose (readings in the Assumptions register):
- its purchases are paid when the move is declared, like an attack's steps: free squares
  first, then squares already bought this turn, then new purchases (flat on your turn,
  escalating off it). So nothing paid during the move (avoidance, blocks against OAs) and no
  injury can leave the mover short of a square it has already committed to;
- then, for each square: if the square being left is threatened, the mover decides which
  threatening enemies to pay off, before any of them says whether it would attack; each enemy
  not paid off may make an opportunity attack, in off_turn.order, each resolving before the
  next is asked, with the mover still in the square it is leaving; if the mover is still up
  and the fight goes on, it enters the next square.
"""

from stamina_engine.abilities.candidates_tree import effective_hold_on
from stamina_engine.agents.decisions import AvoidOA, MoveOptions
from stamina_engine.core.errors import Unaffordable
from stamina_engine.engine.arena import bodies
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.events import (
    LockedDown,
    OpportunityAvoided,
    OpportunityProvoked,
    OpportunityUnavailable,
)
from stamina_engine.engine.procedures.opportunity import (
    OAContext,
    can_make_oa,
    opportunity_attack,
    reach_cap,
)
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.pathing import Passage, reachable
from stamina_engine.model.state import CombatantState
from stamina_engine.rules.pricing import Quote

cites = (
    "Packet: Free Movement",
    "Packet: Dash",
    "Packet: Actions and Escalation",
    "Packet: Triggers",
    "Packet: Avoiding Opportunity Attacks",
    "Packet: Holds",
    "Ledger MV-1",
    "Ledger MV-2",
    "Ledger MV-3",
    "Ledger MV-4",
)


def _price_args(c: CombatantState, on_turn: bool) -> dict[str, int]:
    gear = c.gear
    restrained = c.is_restrained
    return {
        "free_left": c.free_move_left if (on_turn and not c.is_slowed) else 0,
        "banked": c.banked if on_turn else 0,
        "movement": gear.movement,
        "extra_squares": 1 if restrained else gear.extra_squares_per_purchase,
        "off_turn_squares": 1 if restrained else gear.squares_per_purchase,
        "dash_extra": gear.armor_action_extra + gear.armor_dash_extra + c.bind_action_extra,
    }


def stand_up_cost(
    b: Battle, c: CombatantState, on_turn: bool, max_squares: int | None = None
) -> int | None:
    """Stamina needed to stand up from Prone (2 movement squares, not doubled), or None if
    not prone, prone rules are off, or unaffordable / over cap."""
    if not b.rules.movement.allows_prone() or not c.prone or not c.active:
        return None
    need = b.rules.movement.prone_stand_squares()
    if max_squares is not None and need > max_squares:
        return None
    try:
        quote = b.pricing.move(
            need,
            on_turn=on_turn,
            trackers=c.trackers,
            stamina=c.stamina,
            **_price_args(c, on_turn),
        )
    except Unaffordable:
        return None
    return quote.total


def stand_up(b: Battle, c: CombatantState, on_turn: bool) -> None:
    """Spend 2 squares of movement (not doubled) to end Prone (Packet 0.13.0)."""
    need = b.rules.movement.prone_stand_squares()
    with b.context.frame(f"stand_up {c.id}"):
        quote = b.pricing.move(
            need, on_turn=on_turn, trackers=c.trackers, **_price_args(c, on_turn)
        )
        for purchase in quote.purchases:
            b.ops.spend(c, purchase, "extra_move" if on_turn else "off_turn_move")
        if on_turn:
            if quote.bought:
                b.ops.bank(c, sum(quote.bought))
            b.ops.spend_stand_up(c, need)
            if not b.rules.movement.keeps_leftover() and c.banked:
                b.ops.bank(c, -c.banked)
        else:
            b.ops.set_prone(c, False)


def move_options(
    b: Battle, c: CombatantState, on_turn: bool, max_squares: int | None = None
) -> MoveOptions | None:
    """Where c could move now, or None if nowhere (no map, no affordable square). max_squares
    caps the movement squares (a reaction to a shot under ranged.reaction_purchases). While
    prone (Packet 0.13.0), each grid square moved costs 2 movement squares."""
    field = b.field
    if field is None or c.pos is None or not c.active or c.is_paralyzed:
        return None
    args = _price_args(c, on_turn)
    step_cost = b.rules.movement.prone_move_multiplier() if c.prone else 1
    area = field.width * field.height
    limit = area * step_cost if max_squares is None else min(max_squares, area * step_cost)
    raw_prices = b.pricing.move_prices(
        on_turn=on_turn, trackers=c.trackers, stamina=c.stamina, limit=limit, **args
    )
    if step_cost > 1:
        prices = tuple(
            raw_prices[k * step_cost] for k in range((len(raw_prices) - 1) // step_cost + 1)
        )
    else:
        prices = raw_prices
    most = len(prices) - 1
    if most == 0:
        return None
    passage = Passage.for_mover(
        b.rules.grid, c.id, c.team, bodies(b.state), barriers=b.state.barrier_cells()
    )
    reach = reachable(field, b.rules.grid, c.pos, passage, most)
    destinations = reach.destinations()
    if not destinations:
        return None
    return MoveOptions(
        c.pos, on_turn, most, prices, destinations, passage.no_entry, passage.no_stop
    )


def free_move_options(b: Battle, c: CombatantState, limit: int) -> MoveOptions | None:
    """Up to `limit` movement squares already paid for (Tactical Withdrawal)."""
    if b.field is None or c.pos is None or not c.active or c.is_paralyzed or limit <= 0:
        return None
    step_cost = b.rules.movement.prone_move_multiplier() if c.prone else 1
    most = limit // step_cost
    if most <= 0:
        return None
    passage = Passage.for_mover(
        b.rules.grid, c.id, c.team, bodies(b.state), barriers=b.state.barrier_cells()
    )
    reach = reachable(b.field, b.rules.grid, c.pos, passage, most)
    destinations = reach.destinations()
    if not destinations:
        return None
    return MoveOptions(
        c.pos, False, most, (0,) * (most + 1), destinations, passage.no_entry, passage.no_stop
    )


def _in_melee_reach_of_any_enemy(b: Battle, c: CombatantState) -> bool:
    """Whether any active enemy is within `c`'s melee reach (Closing Charge)."""
    if not c.active or b.field is None or c.pos is None:
        return False
    return any(
        o.active and o.pos is not None and c.id in b.arena.threatening(b.state, o, o.pos)
        for o in b.state.enemies_of(c)
    )


def _check_closing_charge(b: Battle, c: CombatantState) -> None:
    """Closing Charge (Barbarian T2, Packet 0.13.5): on your turn, your first dash that ends
    within your melee reach of an enemy does not increase your escalation."""
    if (
        b.outcome is None
        and b.state.turn_of == c.id
        and "closing_charge" in c.profile.abilities
        and not c.closing_charge_used
        and _in_melee_reach_of_any_enemy(b, c)
    ):
        b.ops.waive_closing_charge(c)


def _near_enemies(b: Battle, mover: CombatantState, square: Cell) -> set[str]:
    """Active enemies adjacent to `square` or threatening `square` (Circle the Guard)."""
    if b.field is None:
        return set()
    out = set(b.arena.threatening(b.state, mover, square))
    for o in b.state.enemies_of(mover):
        if o.active and o.pos is not None and distance(square, o.pos, b.rules.grid) <= 1:
            out.add(o.id)
    return out


def move(
    b: Battle,
    mover: CombatantState,
    path: tuple[Cell, ...],
    on_turn: bool,
    prepaid: bool = False,
    drop_prone: bool = False,
    skip_enemies: frozenset[str] = frozenset(),
) -> int:
    """Carry out a path the broker has already checked. prepaid: its squares were paid for
    already (an ability's move), so no purchases. drop_prone: drop prone freely at the end.
    skip_enemies: enemy IDs that do not get OAs along this path (e.g. Slip Away).
    Returns the number of grid squares actually moved."""
    step_cost = b.rules.movement.prone_move_multiplier() if mover.prone else 1
    track_circle = "circle_the_guard" in mover.profile.abilities
    left_near: set[str] = set()
    moved_steps = 0
    with b.context.frame(f"move {mover.id}"):
        # Pay all purchases upfront before stepping (Assumptions register), EXCEPT when an
        # active enemy has Lock Down (so Lock Down cancels at most 1 dash and never charges
        # unstarted dashes in a multi-dash move) or mover has Closing Charge on a multi-dash
        # on-turn move (where an earlier dash ending in melee reach waives its escalation).
        has_lock_down_foe = any(
            o.active and "lock_down" in o.profile.abilities for o in b.state.enemies_of(mover)
        )
        per_dash_pay = (not prepaid) and (
            has_lock_down_foe
            or (
                on_turn
                and "closing_charge" in mover.profile.abilities
                and not mover.closing_charge_used
            )
        )
        paid_on_turn_dash = False
        if not prepaid and not per_dash_pay:
            quote = b.pricing.move(
                len(path) * step_cost,
                on_turn=on_turn,
                trackers=mover.trackers,
                **_price_args(mover, on_turn),
            )
            for purchase in quote.purchases:
                b.ops.spend(mover, purchase, "extra_move" if on_turn else "off_turn_move")
            if on_turn and quote.bought:
                b.ops.bank(mover, sum(quote.bought))
                if b.rules.movement.extra_is_action():
                    paid_on_turn_dash = True
        dash_extra = (
            mover.gear.armor_action_extra + mover.gear.armor_dash_extra + mover.bind_action_extra
        )
        oa = OAContext()  # per-square cap accrual, for this move only
        stopped = False
        locked_down = False
        off_turn_rem = 0
        in_on_turn_dash = paid_on_turn_dash
        last_unoccupied: Cell | None = mover.pos
        for nxt in path:
            if b.outcome is not None or not mover.active:
                stopped = True
                break
            if prepaid or not per_dash_pay:
                how = "off_turn"
                if on_turn and not prepaid:
                    how = "free" if mover.free_move_left > 0 else "extra"
            elif on_turn:
                if mover.free_move_left >= step_cost or (
                    mover.free_move_left > 0 and mover.free_move_left + mover.banked >= step_cost
                ):
                    how = "free"
                elif mover.banked >= step_cost:
                    how = "extra"
                else:
                    if in_on_turn_dash:
                        _check_closing_charge(b, mover)
                        in_on_turn_dash = False
                    while mover.free_move_left + mover.banked < step_cost:
                        give = b.pricing.extra_purchase_squares(
                            mover.trackers,
                            mover.gear.movement,
                            mover.gear.extra_squares_per_purchase,
                        )
                        if give <= 0:
                            stopped = True
                            break
                        q = b.pricing.extra_movement(mover.trackers, extra=dash_extra)
                        if q.total > mover.stamina:
                            stopped = True
                            break
                        b.ops.spend(mover, q, "extra_move")
                        b.ops.bank(mover, give)
                        if b.rules.movement.extra_is_action():
                            in_on_turn_dash = True
                    if stopped:
                        break
                    how = "free" if mover.free_move_left > 0 else "extra"
            else:
                while off_turn_rem < step_cost:
                    q = b.pricing.off_turn_purchase(mover.trackers, extra=dash_extra)
                    if q.total > mover.stamina:
                        stopped = True
                        break
                    b.ops.spend(mover, q, "off_turn_move")
                    off_turn_rem += mover.gear.squares_per_purchase
                if stopped:
                    break
                how = "off_turn"
            assert mover.pos is not None
            locker = leave(b, mover, mover.pos, on_turn, oa, skip_enemies=skip_enemies)
            if b.outcome is not None or not mover.active:
                stopped = True
                break
            if locker is not None:
                mode = "slip" if prepaid else ("free" if how == "free" else "dash")
                if how == "free":
                    b.ops.cancel_free_movement(mover)
                b.ops.emit(LockedDown(locker, mover.id, mover.pos, mode))
                locked_down = True
                stopped = True
                break
            if track_circle:
                left_near |= _near_enemies(b, mover, mover.pos)
            b.ops.move_to(mover, nxt, how, squares=step_cost)
            moved_steps += 1
            if on_turn and b.rules.resources.allows_spells() and mover.active and b.outcome is None:
                from stamina_engine.engine.procedures.magic import trigger_spirit_guardians

                trigger_spirit_guardians(b, mover)
                if b.outcome is not None or not mover.active:
                    stopped = True
                    break
            if per_dash_pay and not on_turn:
                off_turn_rem -= step_cost
            if not any(
                o is not mover and (o.active or b.rules.grid.bodies_block_stop())
                for o in b.state.at(nxt)
            ):
                last_unoccupied = nxt
            if per_dash_pay and on_turn and in_on_turn_dash and mover.banked == 0:
                _check_closing_charge(b, mover)
                in_on_turn_dash = False
        if (
            on_turn
            and in_on_turn_dash
            and not locked_down
            and mover.active
            and b.outcome is None
        ):
            _check_closing_charge(b, mover)
        if (
            locked_down
            and mover.active
            and mover.pos is not None
            and last_unoccupied is not None
            and any(
                o is not mover and (o.active or b.rules.grid.bodies_block_stop())
                for o in b.state.at(mover.pos)
            )
        ):
            b.ops.relocate_out_of_ally(mover, last_unoccupied)
        b.ops.end_move(mover, stopped=(stopped and not locked_down))
        if (
            track_circle
            and moved_steps > 0
            and left_near
            and b.outcome is None
            and mover.active
            and mover.pos is not None
            and b.field is not None
        ):
            circled = [
                o.id
                for o in b.state.enemies_of(mover)
                if o.id in left_near
                and o.active
                and o.pos is not None
                and mover.id in b.arena.threatening(b.state, o, o.pos)
            ]
            if circled:
                b.ops.record_circled(mover, circled, on_turn=(b.state.turn_of == mover.id))
        if drop_prone and not stopped and b.outcome is None and mover.active:
            b.ops.set_prone(mover, True)
        if b.objectives:
            b.check_end()  # reaching a zone can end the fight
        if on_turn and not b.rules.movement.keeps_leftover() and mover.banked:
            b.ops.bank(mover, -mover.banked)
    return moved_steps


def leave(
    b: Battle,
    mover: CombatantState,
    square: Cell,
    on_turn: bool,
    oa: OAContext,
    *,
    skip_enemies: frozenset[str] = frozenset(),
) -> str | None:
    """Leaving a threatened square provokes an OA from every enemy threatening it.
    Returns the attacker ID if Lock Down stopped the mover in `square`, else None."""
    if not b.rules.opportunity.attacks_allowed():
        return None
    raw_threatening = tuple(
        e
        for e in b.arena.threatening(b.state, mover, square)
        if e not in mover.tumbled_past and e not in skip_enemies
    )
    if not raw_threatening:
        return None
    intercepted = tuple(e for e in raw_threatening if b.state.get(e).no_oa_until_phase_end)
    threatening = tuple(e for e in raw_threatening if not b.state.get(e).no_oa_until_phase_end)
    for eid in intercepted:
        b.ops.emit(OpportunityUnavailable(eid, mover.id, square, "no_oa_after_intercept"))
    if not threatening:
        return None
    if b.rules.off_turn.order_mode() == "ascending_initiative":
        threatening = tuple(reversed(threatening))  # lowest initiative first
    b.ops.emit(OpportunityProvoked(mover.id, square, threatening))
    caps = tuple(reach_cap(b, b.state.get(e), square) for e in threatening)
    holds = b.rules.opportunity.holds_on()
    # The hold rule: an enemy's tokens on the mover (or reach_hold) add to its price here.
    extras = tuple(
        effective_hold_on(b, b.state.get(e), mover, in_reach=True) if holds else 0
        for e in threatening
    )
    if b.rules.opportunity.skips_unable_avoid():
        # Packet 0.11.1: if an enemy couldn't make even 1 step of an OA, you owe it nothing.
        idx = [
            i
            for i, e in enumerate(threatening)
            if can_make_oa(b, b.state.get(e), mover, square, oa)
        ]
        avoid_enemies = tuple(threatening[i] for i in idx)
        avoid_caps = tuple(caps[i] for i in idx)
        avoid_extras = tuple(extras[i] for i in idx)
        paid = (
            avoid(b, mover, square, avoid_enemies, avoid_caps, on_turn, avoid_extras)
            if avoid_enemies
            else ()
        )
    else:
        paid = avoid(b, mover, square, threatening, caps, on_turn, extras)
    if paid and "tumble" in mover.profile.abilities:
        b.ops.mark_tumbled(mover, paid)
    for eid, cap in zip(threatening, caps, strict=True):
        oa.left_within(eid, cap, paid=eid in paid)
    if holds:  # a hold that is paid off ends, unless the holder has Hard to Shake
        for eid in paid:
            enemy = b.state.get(eid)
            if mover.id in enemy.holds and "hard_to_shake" not in enemy.profile.abilities:
                b.ops.end_hold(enemy, mover.id, "paid")
    for eid in threatening:
        if eid in paid:
            continue
        if b.outcome is not None or not mover.active:
            return None
        enemy = b.state.get(eid)
        locked = False
        if enemy.active:
            res = opportunity_attack(b, enemy, mover, square, oa, is_movement=True)
            locked = res.locked_down
        if (
            holds
            and mover.id in enemy.holds
            and "hard_to_shake" not in enemy.profile.abilities
        ):  # its opportunity attack was triggered
            b.ops.end_hold(enemy, mover.id, "triggered")
        if locked:
            return eid
    return None


def avoid(
    b: Battle,
    mover: CombatantState,
    square: Cell,
    enemies: tuple[str, ...],
    caps: tuple[int | None, ...],
    on_turn: bool,
        extras: tuple[int, ...] = (),
    hold_only: bool = False,
) -> tuple[str, ...]:
    """Ask the mover which enemies to pay off; charge it. Not asked if it can pay no one."""
    debt = b.rules.opportunity.allows_debt() and not hold_only
    from stamina_engine.model.state import min_active_hp

    min_hp = min_active_hp(
        mover.profile.abilities,
        mover.gear.attributes.WIL,
        mover.profile.level,
        mover.profile.hp_max,
        b.rules,
    )
    tf_str = (
        mover.gear.attributes.STR
        if (not hold_only)
        and "tear_free" in mover.profile.abilities
        and mover.gear.attributes.STR > 0
        and mover.hp > min_hp
        else 0
    )
    max_hp_pay = (mover.hp - min_hp) if tf_str > 0 else 0
    capacity = mover.stamina + max_hp_pay * tf_str
    affordable = (
        _affordable_hold_only_subsets(mover.stamina, extras)
        if hold_only
        else _affordable_subsets(b, mover, caps, on_turn, extras, capacity=capacity)
    )
    if affordable <= 1 and not debt:
        return ()
    request = AvoidOA(
        mover.id,
        b.observe(mover.id),
        b.context.path(),
        square,
        enemies,
        caps,
        on_turn,
        mover.trackers,
        mover.stamina,
        (2 ** len(enemies)) if debt else affordable,
        extras if any(extras) else (),
        tear_free_str=tf_str,
        max_hp_pay=max_hp_pay,
        hold_only=hold_only,
    )
    answer = b.broker.avoid(request)
    if not answer.enemies:
        return ()
    if hold_only:
        total_held = sum(extras[enemies.index(e)] for e in answer.enemies)
        base_q = b.pricing.avoid_opportunity(
            0, caps=[], trackers=mover.trackers, on_turn=on_turn
        )
        quote = Quote((total_held,), base_q.track)
    else:
        paid_caps = [caps[enemies.index(e)] for e in answer.enemies]
        paid_extras = [extras[enemies.index(e)] for e in answer.enemies] if any(extras) else None
        quote = b.pricing.avoid_opportunity(
            len(paid_caps),
            caps=paid_caps,
            trackers=mover.trackers,
            on_turn=on_turn,
            extras=paid_extras,
        )
    b.ops.emit(OpportunityAvoided(mover.id, square, answer.enemies))
    if answer.hp_pay > 0:
        stamina_due = max(0, quote.total - answer.hp_pay * tf_str)
        if stamina_due > 0 or quote.advances > 0:
            # Keep track advancement from the original quote while charging reduced stamina.
            if stamina_due > 0:
                b.ops.spend(
                    mover, Quote((stamina_due,), quote.track), "avoid", allow_debt=debt
                )
            elif quote.advances > 0:
                b.ops.spend(mover, Quote((0,), quote.track), "avoid", allow_debt=debt)
        b.ops.injure(mover, answer.hp_pay, from_attack=False)
    else:
        b.ops.spend(mover, quote, "avoid", allow_debt=debt)
    return answer.enemies


def _affordable_hold_only_subsets(stamina: int, extras: tuple[int, ...]) -> int:
    n = len(extras)
    return sum(
        1
        for mask in range(2**n)
        if sum(extras[i] for i in range(n) if mask >> i & 1) <= stamina
    )


def _affordable_subsets(
    b: Battle,
    mover: CombatantState,
    caps: tuple[int | None, ...],
    on_turn: bool,
    extras: tuple[int, ...] = (),
    *,
    capacity: int | None = None,
) -> int:
    """How many subsets of the threatening enemies the mover could pay off (F11). Prices
    don't depend on which enemies, only on their caps, so this checks every subset."""
    limit = mover.stamina if capacity is None else capacity
    n = len(caps)
    count = 0
    for mask in range(2**n):
        chosen = [caps[i] for i in range(n) if mask >> i & 1]
        added = [extras[i] for i in range(n) if mask >> i & 1] if any(extras) else None
        quote = b.pricing.avoid_opportunity(
            len(chosen), caps=chosen, trackers=mover.trackers, on_turn=on_turn, extras=added
        )
        if quote.total <= limit:
            count += 1
    return count
