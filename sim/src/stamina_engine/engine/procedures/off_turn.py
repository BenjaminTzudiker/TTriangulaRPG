"""Off-turn windows (Packet: Starting Combat and Turn Structure step 3, Dash).

After any creature's turn ends, including its own and an incapacitated creature's dying-roll
turn, anyone may buy off-turn movement or draw a weapon (readings in the Assumptions
register):
- every active creature is asked, in off_turn.order over initiative positions (lowest
  initiative first as written by default), whether to move or pass;
- a creature with nowhere it can reach and afford isn't asked;
- with repeat_until_all_pass, passes repeat until one in which nobody moves, and a creature
  that passed may move in a later pass;
- each move uses off-turn purchases on the mover's escalation track and provokes OAs like
  any other move.
"""

from stamina_engine.abilities import framework as abilities
from stamina_engine.agents.decisions import (
    Attack,
    Draw,
    DropProne,
    Holds,
    Move,
    MoveOptions,
    OffTurnMove,
    Shoot,
    StandUp,
    UseAbility,
)
from stamina_engine.core.errors import EngineError, Unaffordable
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.procedures.melee import melee_attack
from stamina_engine.engine.procedures.movement import (
    free_move_options,
    move,
    move_options,
    stand_up,
    stand_up_cost,
)
from stamina_engine.engine.procedures.ranged import draw, draw_options, shoot, shot_targets
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import reach_cells
from stamina_engine.grid.threat import primary_melee_weapon
from stamina_engine.model.state import CombatantState

cites = (
    "Packet: Starting Combat and Turn Structure",
    "Packet: Dash",
    "Packet: Actions and Escalation",
    "Packet: Core Abilities",
    "Ledger MV-2",
    "Ledger MV-4",
    "Review F14",
)

MAX_PASSES = 400  # off-turn costs escalate, so a window settles long before this


def window_order(b: Battle) -> tuple[str, ...]:
    order = b.state.order
    if b.rules.off_turn.order_mode() == "ascending_initiative":
        return tuple(reversed(order))
    return order


def _opportunist_budget(b: Battle, c: CombatantState) -> int | None:
    """Remaining Opportunist budget between turns (1 + CUN in 0.12.0–0.13.3, 2 + CUN in 0.13.4+),
    supporting Patient Opportunist's split pool under pre-0.13.4 presets."""
    if (
        b.rules.resources.core_abilities_mode() != "in_fight"
        or "rogue_core" not in c.profile.abilities
        or not c.active
    ):
        return None
    total = b.rules.resources.opportunist_cap_base() + c.gear.attributes.CUN
    if "patient_opportunist" in c.profile.abilities:
        rem = total - c.opportunist_spent
        return rem if rem > 0 else None
    if c.opportunist_used:
        return None
    return total


def _opportunist_slip_options(
    b: Battle, c: CombatantState, budget: int | None
) -> tuple[MoveOptions | None, dict[Cell, tuple[str, ...]]]:
    """Packet 0.13.4 (Opportunist): before making a melee attack with Opportunist, move up to
    your dash distance without dashing (0 stam, not an action), ending with your target in melee
    reach."""
    if (
        budget is None
        or not b.rules.resources.opportunist_has_melee_slip()
        or b.field is None
        or c.pos is None
        or not c.active
    ):
        return None, {}
    weapon = primary_melee_weapon(c.gear)
    if weapon is None or weapon.ranged:
        return None, {}
    prone_extra = b.rules.movement.prone_stamina_extra() if c.prone else 0
    min_step = b.pricing.melee_attack(
        weapon.base,
        1,
        c.trackers,
        light=weapon.light,
        extra=c.gear.armor_action_extra + prone_extra,
    ).total
    if min_step > min(c.stamina, budget):
        return None, {}
    slip = free_move_options(b, c, c.gear.squares_per_purchase)
    if slip is None:
        return None, {}
    enemies = [o for o in b.state.enemies_of(c) if o.active and o.pos is not None]
    if not enemies:
        return None, {}
    slip_targets: dict[Cell, tuple[str, ...]] = {}
    valid_dests: dict[Cell, int] = {}
    for dest, dist in slip.destinations.items():
        cells = reach_cells(b.field, dest, weapon.reach, b.rules.grid)
        hit = tuple(o.id for o in enemies if o.pos in cells)
        if hit:
            slip_targets[dest] = hit
            valid_dests[dest] = dist
    if not valid_dests:
        return None, {}
    filtered = MoveOptions(
        slip.start,
        False,
        slip.max_squares,
        slip.price_by_length,
        valid_dests,
        slip.no_entry,
        slip.no_stop,
    )
    return filtered, slip_targets


def _opportunist_options(
    b: Battle, c: CombatantState
) -> tuple[
    tuple[str, ...],
    tuple[str, ...],
    int | None,
    MoveOptions | None,
    dict[Cell, tuple[str, ...]],
]:
    """Rogue core (Opportunist): act in a dash phase to make a melee attack (with optional free
    dash-distance slip in 0.13.4+) or ranged shot within the Opportunist stamina budget."""
    budget = _opportunist_budget(b, c)
    if budget is None:
        return (), (), None, None, {}
    from stamina_engine.engine.timeline import targets

    melee = targets(b, c, max_spend=budget)
    ranged = shot_targets(b, c, max_spend=budget)
    slip_moves, slip_targets = _opportunist_slip_options(b, c, budget)
    if not melee and not ranged and not slip_targets:
        return (), (), None, None, {}
    return melee, ranged, budget, slip_moves, slip_targets


def _dash_hold_options(
    b: Battle, c: CombatantState, *, opening: bool
) -> tuple[tuple[str, ...], int, int, int, bool]:
    """Dash-phase holds: Ready Poise (Monk T2, opening dash phase, up to 1 + WIL) and
    Patient Opportunist (Rogue T2, any dash phase, shared 1 + CUN pool).
    Returns (targets, total_limit, ready_poise_rem, patient_opp_rem, allow_reach_hold)."""
    rule = b.rules.opportunity
    if not rule.holds_on() or not c.active or c.stamina <= 0:
        return (), 0, 0, 0, False
    rp_rem = 0
    if opening and "ready_poise" in c.profile.abilities:
        rp_rem = max(0, (1 + c.gear.attributes.WIL) - c.ready_poise_spent)
    po_rem = 0
    if "patient_opportunist" in c.profile.abilities and "rogue_core" in c.profile.abilities:
        po_rem = _opportunist_budget(b, c) or 0
    limit = min(c.stamina, rp_rem + po_rem)
    if limit <= 0:
        return (), 0, 0, 0, False
    targets_ = tuple(
        o.id
        for o in b.state.enemies_of(c)
        if o.active
        and (
            b.field is None
            or (
                o.pos is not None
                and (rule.holds_any_enemy() or c.id in b.arena.threatening(b.state, o, o.pos))
            )
        )
    )
    allow_reach = (
        "hold_the_line" in c.profile.abilities and primary_melee_weapon(c.gear) is not None
    )
    if not targets_ and not allow_reach:
        return (), 0, 0, 0, False
    return targets_, limit, rp_rem, po_rem, allow_reach


def _offer_off_turn(
    b: Battle, c: CombatantState, *, bundled: bool = False, opening: bool = False
) -> bool:
    """Offer `c` one off-turn decision; return True if `c` took an action (not Pass/withdrew)."""
    options = move_options(b, c, on_turn=False)
    draws = draw_options(b, c, on_turn=False) if b.field is not None else ()
    usable = abilities.options(b, c, "off_turn")
    opp_targets, opp_shots, budget, opp_slip, opp_slip_targets = _opportunist_options(b, c)
    hold_targets, hold_limit, rp_rem, _po_rem, allow_reach = _dash_hold_options(
        b, c, opening=opening
    )
    drop_cost: int | None = None
    if b.rules.movement.allows_prone() and not c.prone and b.field is not None:
        dash_extra = c.gear.armor_action_extra + c.gear.armor_dash_extra
        try:
            drop_cost = b.pricing.off_turn_purchase(
                c.trackers, stamina=c.stamina, extra=dash_extra
            ).total
        except Unaffordable:
            drop_cost = None
    can_drop = drop_cost is not None
    stand_cost = stand_up_cost(b, c, on_turn=False) if b.field is not None else None
    if (
        options is None
        and not draws
        and not usable
        and not opp_targets
        and not opp_shots
        and not opp_slip_targets
        and hold_limit <= 0
        and not can_drop
        and stand_cost is None
    ):
        return False
    answer = b.broker.off_turn_move(
        OffTurnMove(
            c.id,
            b.observe(c.id),
            b.context.path(),
            options,
            draws,
            usable,
            opp_targets,
            opp_shots,
            budget,
            can_drop,
            stand_cost,
            drop_cost,
            bundled=bundled,
            hold_targets=hold_targets,
            hold_limit=hold_limit,
            allow_reach_hold=allow_reach,
            opportunist_slip=opp_slip,
            opportunist_slip_targets=opp_slip_targets,
        )
    )
    if isinstance(answer, Move):
        move(b, c, answer.path, on_turn=False, drop_prone=answer.drop_prone)
        return True
    if isinstance(answer, DropProne):
        dash_extra = c.gear.armor_action_extra + c.gear.armor_dash_extra
        quote = b.pricing.off_turn_purchase(c.trackers, extra=dash_extra)
        b.ops.spend(c, quote, "off_turn_move")
        b.ops.set_prone(c, True)
        return True
    if isinstance(answer, StandUp):
        stand_up(b, c, on_turn=False)
        return True
    if isinstance(answer, Draw):
        draw(b, c, answer.loadout, on_turn=False)
        return True
    if isinstance(answer, UseAbility):
        abilities.use(b, c, answer.name, "off_turn")
        return True
    if isinstance(answer, Holds):
        total = 0
        if answer.reach > 0:
            b.ops.set_reach_hold(c, answer.reach)
            total = answer.reach
        else:
            for tid, n in answer.tokens.items():
                if n > 0:
                    b.ops.set_hold(c, tid, n)
                    total += n
        rp_used = min(total, rp_rem)
        if rp_used:
            b.ops.spend_ready_poise(c, rp_used)
            b.ops.ability_used(c, "ready_poise", "off_turn", 0)
        po_used = total - rp_used
        if po_used:
            b.ops.spend_opportunist(c, po_used)
            b.ops.ability_used(c, "patient_opportunist", "off_turn", 0)
        return True
    if isinstance(answer, Attack):
        patient = "patient_opportunist" in c.profile.abilities

        def _mark_opp(spent: int, actor: CombatantState = c, is_pat: bool = patient) -> None:
            if is_pat:
                b.ops.spend_opportunist(actor, spent)
            else:
                b.ops.mark_opportunist(actor)
            b.ops.ability_used(actor, "opportunist", "off_turn", 0)

        slipped = bool(answer.slip_path)
        if slipped:
            move(b, c, answer.slip_path, on_turn=False, prepaid=True)
            if b.outcome is not None or not c.active:
                _mark_opp(0)
                return True
            target = b.state.get(answer.target)
            weapon = primary_melee_weapon(c.gear)
            prone_extra = b.rules.movement.prone_stamina_extra() if c.prone else 0
            can_strike = (
                target.active
                and weapon is not None
                and not weapon.ranged
                and b.arena.in_reach(b.state, c, target, weapon)
                and budget is not None
                and b.pricing.melee_attack(
                    weapon.base,
                    1,
                    c.trackers,
                    light=weapon.light,
                    extra=c.gear.armor_action_extra + prone_extra,
                ).total
                <= min(c.stamina, budget)
            )
            if not can_strike:
                _mark_opp(0)
                return True
        return melee_attack(
            b,
            c,
            b.state.get(answer.target),
            max_spend=budget,
            on_commit=_mark_opp,
            allow_withdraw=not slipped,
        )
    if isinstance(answer, Shoot):
        patient = "patient_opportunist" in c.profile.abilities

        def _mark_opp_shot(spent: int, actor: CombatantState = c, is_pat: bool = patient) -> None:
            if is_pat:
                b.ops.spend_opportunist(actor, spent)
            else:
                b.ops.mark_opportunist(actor)
            b.ops.ability_used(actor, "opportunist", "off_turn", 0)

        return shoot(
            b, c, b.state.get(answer.target), max_spend=budget, on_commit=_mark_opp_shot,
            hand=answer.hand,
        )
    return False


def off_turn_window(b: Battle, ended: CombatantState | None) -> None:
    """ended is None for the window before the first turn of the fight (0.11.0)."""
    if b.outcome is not None or not b.rules.off_turn.windows_open():
        return
    if b.field is None and b.rules.resources.core_abilities_mode() != "in_fight":
        return
    opening = ended is None
    label = f"off-turn after {ended.id}" if ended is not None else "off-turn before the fight"
    with b.context.frame(label):
        try:
            for _ in range(MAX_PASSES):
                moved = False
                for cid in window_order(b):
                    c = b.state.get(cid)
                    if not c.active:
                        continue
                    acted = _offer_off_turn(b, c, bundled=False, opening=opening)
                    if b.outcome is not None:
                        return
                    if acted:
                        moved = True
                        if b.rules.off_turn.bundles_actions():
                            for _ in range(MAX_PASSES):
                                if b.outcome is not None or not c.active:
                                    break
                                if not _offer_off_turn(b, c, bundled=True, opening=opening):
                                    break
                            if b.outcome is not None:
                                return
                        if b.rules.off_turn.restarts():
                            break  # 0.11.0+: after an activation finishes, highest init goes first
                if not moved or not b.rules.off_turn.repeats():
                    return
            raise EngineError(f"the window ({label}) didn't settle in {MAX_PASSES} passes")
        finally:
            b.ops.clear_all_tumbled()
