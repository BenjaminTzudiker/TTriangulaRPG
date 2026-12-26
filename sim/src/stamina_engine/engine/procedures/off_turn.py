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
    CastSpell,
    DiveRequest,
    Draw,
    DropProne,
    Holds,
    Move,
    MoveOptions,
    OffTurnMove,
    SandInTheEyes,
    ShiftHold,
    Shoot,
    SpellOption,
    StandUp,
    UseAbility,
)
from stamina_engine.core.errors import EngineError, Unaffordable
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.procedures.melee import (
    melee_attack,
    sand_in_the_eyes,
    sand_in_the_eyes_targets,
)
from stamina_engine.engine.procedures.movement import (
    free_move_options,
    move,
    move_options,
    stand_up,
    stand_up_cost,
)
from stamina_engine.engine.procedures.ranged import (
    _affordable_ranged_options,
    _others,
    draw,
    draw_options,
    shoot,
    shot_targets,
)
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance, reach_cells
from stamina_engine.grid.los import Cover, can_see, cover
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
) -> tuple[
    MoveOptions | None,
    dict[Cell, tuple[str, ...]],
    dict[Cell, tuple[str, ...]],
    dict[Cell, tuple[str, ...]],
]:
    """Packet 0.13.4+ (Opportunist) & Packet 0.13.5 (Sand in the Eyes / Hit and Run):
    a melee Opportunist attack (or Sand in the Eyes, or with Hit and Run a ranged shot) may
    move up to dash distance without dashing (paid before moving). Returns
    (slip_moves, melee_slip_targets, sand_slip_targets, shot_slip_targets)."""
    if (
        budget is None
        or not b.rules.resources.opportunist_has_melee_slip()
        or b.field is None
        or c.pos is None
        or not c.active
    ):
        return None, {}, {}, {}
    slip = free_move_options(b, c, c.gear.squares_per_purchase)
    if slip is None:
        return None, {}, {}, {}
    enemies = [o for o in b.state.enemies_of(c) if o.active and o.pos is not None]
    if not enemies:
        return None, {}, {}, {}
    limit = min(c.stamina, budget)
    prone_extra = b.rules.movement.prone_stamina_extra() if c.prone else 0

    # 1. Melee attack slip targets
    melee_targets: dict[Cell, tuple[str, ...]] = {}
    weapon = primary_melee_weapon(c.gear)
    if weapon is not None and not weapon.ranged:
        min_step = b.pricing.melee_attack(
            weapon.base,
            1,
            c.trackers,
            light=weapon.light,
            extra=c.gear.armor_action_extra + c.bind_action_extra + prone_extra,
        ).total
        if min_step <= limit:
            for dest in slip.destinations:
                cells = reach_cells(b.field, dest, weapon.reach, b.rules.grid)
                hit = tuple(o.id for o in enemies if o.pos in cells)
                if hit:
                    melee_targets[dest] = hit

    # 2. Sand in the Eyes slip targets (eligible for Opportunist's melee slip)
    sand_targets: dict[Cell, tuple[str, ...]] = {}
    if "sand_in_the_eyes" in c.profile.abilities and c.gear.has_free_hand:
        sand_q = b.pricing.sand_in_the_eyes(
            c.trackers, extra=c.gear.armor_action_extra + c.bind_action_extra
        )
        if sand_q.total <= limit:
            for dest in slip.destinations:
                cells = reach_cells(b.field, dest, 1, b.rules.grid)
                hit = tuple(
                    o.id for o in enemies if not o.sand_in_the_eyes_hit and o.pos in cells
                )
                if hit:
                    sand_targets[dest] = hit

    # 3. Hit and Run pre-shot slip targets
    shot_slip_targets: dict[Cell, tuple[str, ...]] = {}
    if "hit_and_run" in c.profile.abilities:
        ranged_opts = _affordable_ranged_options(b, c, max_spend=budget)
        if ranged_opts:
            for dest in slip.destinations:
                hit_list: list[str] = []
                for o in enemies:
                    assert o.pos is not None
                    dist = distance(dest, o.pos, b.rules.grid)
                    if (
                        any(
                            b.rules.ranged.band(dist, w.ranges, w.band_width) != "beyond"
                            for w, _ in ranged_opts
                        )
                        and cover(b.field, b.rules.grid, dest, o.pos, _others(b, c, o))
                        < Cover.TOTAL
                    ):
                        hit_list.append(o.id)
                if hit_list:
                    shot_slip_targets[dest] = tuple(hit_list)

    all_dest_cells = set(melee_targets) | set(sand_targets) | set(shot_slip_targets)
    if not all_dest_cells:
        return None, {}, {}, {}
    valid_dests = {d: n for d, n in slip.destinations.items() if d in all_dest_cells}
    filtered = MoveOptions(
        slip.start,
        False,
        slip.max_squares,
        slip.price_by_length,
        valid_dests,
        slip.no_entry,
        slip.no_stop,
    )
    return filtered, melee_targets, sand_targets, shot_slip_targets


def _opportunist_options(
    b: Battle, c: CombatantState
) -> tuple[
    tuple[str, ...],
    tuple[str, ...],
    tuple[str, ...],
    int | None,
    int | None,
    MoveOptions | None,
    dict[Cell, tuple[str, ...]],
    dict[Cell, tuple[str, ...]],
    dict[Cell, tuple[str, ...]],
]:
    """Rogue core (Opportunist): act in a dash phase to make a melee attack, ranged shot, or
    Sand in the Eyes (with optional free dash-distance slip in 0.13.4+ / Hit and Run in 0.13.5)
    within the Opportunist stamina budget."""
    budget = _opportunist_budget(b, c)
    if budget is None:
        return (), (), (), None, None, None, {}, {}, {}
    from stamina_engine.engine.timeline import targets

    melee = targets(b, c, max_spend=budget)
    ranged = shot_targets(b, c, max_spend=budget)
    sand, sand_cost = sand_in_the_eyes_targets(b, c, max_spend=budget)
    slip_moves, slip_targets, sand_slip_targets, shot_slip_targets = _opportunist_slip_options(
        b, c, budget
    )
    if (
        not melee
        and not ranged
        and not sand
        and not slip_targets
        and not sand_slip_targets
        and not shot_slip_targets
    ):
        return (), (), (), None, None, None, {}, {}, {}
    if sand_cost is None and sand_slip_targets:
        sand_cost = b.pricing.sand_in_the_eyes(
            c.trackers, extra=c.gear.armor_action_extra + c.bind_action_extra
        ).total
    return (
        melee,
        ranged,
        sand,
        sand_cost,
        budget,
        slip_moves,
        slip_targets,
        sand_slip_targets,
        shot_slip_targets,
    )


def _fluid_reserve_options(b: Battle, c: CombatantState) -> tuple[dict[str, int], tuple[str, ...]]:
    """Fluid Reserve (Monk T3, Packet 0.13.5): active enemy holds >=2 stamina and visible
    active enemies they can be shifted onto."""
    if (
        not b.rules.opportunity.holds_on()
        or not c.active
        or "fluid_reserve" not in c.profile.abilities
    ):
        return {}, ()
    enemies = [o for o in b.state.enemies_of(c) if o.active]
    enemy_ids = {o.id for o in enemies}
    visible = tuple(
        o.id
        for o in enemies
        if b.field is None
        or (
            c.pos is not None
            and o.pos is not None
            and can_see(b.field, b.rules.grid, c.pos, o.pos)
        )
    )
    if not visible:
        return {}, ()
    sources = {
        tid: amt
        for tid, amt in c.holds.items()
        if tid in enemy_ids and amt >= 2 and any(vt != tid for vt in visible)
    }
    return (sources, visible) if sources else ({}, ())


def _slip_circles_target(
    b: Battle, actor: CombatantState, target: CombatantState, slip_path: tuple[Cell, ...]
) -> bool:
    """Whether `slip_path` leaves a square adjacent to or threatened by `target`."""
    if (
        b.field is None
        or actor.pos is None
        or target.pos is None
        or not slip_path
        or "circle_the_guard" not in actor.profile.abilities
    ):
        return False
    left_squares = (actor.pos, *slip_path[:-1])
    return any(
        distance(sq, target.pos, b.rules.grid) <= 1
        or target.id in b.arena.threatening(b.state, actor, sq)
        for sq in left_squares
    )


def _offer_hit_and_run_post_slip(
    b: Battle, actor: CombatantState, target_id: str, pre_squares: int
) -> None:
    """Hit and Run (Rogue T3, Packet 0.13.5): spend remaining dash-distance slip after an
    Opportunist melee attack, ranged shot, or Sand in the Eyes."""
    if (
        b.outcome is not None
        or not actor.active
        or "hit_and_run" not in actor.profile.abilities
        or b.field is None
        or actor.pos is None
    ):
        return
    step_cost = b.rules.movement.prone_move_multiplier() if actor.prone else 1
    rem = actor.gear.squares_per_purchase - pre_squares * step_cost
    if rem <= 0:
        return
    post_moves = free_move_options(b, actor, rem)
    if post_moves is None:
        return
    with b.context.frame(f"hit_and_run {actor.id}"):
        req = DiveRequest(
            actor.id,
            b.observe(actor.id),
            b.context.path(),
            target_id,
            0,
            0,
            0,
            post_moves,
            {},
            hit_and_run=True,
        )
        ans = b.broker.dive(req)
        if isinstance(ans, Move) and ans.path:
            move(b, actor, ans.path, on_turn=False, prepaid=True)
            if actor.active:
                b.ops.ability_used(actor, "hit_and_run", "off_turn", 0)


def _dash_hold_options(
    b: Battle, c: CombatantState, *, opening: bool
) -> tuple[tuple[str, ...], int, int, int, bool]:
    """Dash-phase holds: Ready Poise (Monk T2, opening dash phase, up to 1 + WIL) and
    Patient Opportunist (Rogue T2, any dash phase, shared 1 + CUN pool).
    Returns (targets, total_limit, ready_poise_rem, patient_opp_rem, allow_reach_hold)."""
    rule = b.rules.opportunity
    if not rule.holds_on() or not c.active or c.stamina <= 0 or c.is_paralyzed:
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
    if c.is_paralyzed:
        return False
    options = move_options(b, c, on_turn=False)
    draws = draw_options(b, c, on_turn=False) if b.field is not None else ()
    usable = abilities.options(b, c, "off_turn")
    conj_spells: tuple[SpellOption, ...] = ()
    if b.rules.resources.allows_spells():
        from stamina_engine.engine.procedures.magic import dash_conjuration_options

        conj_spells = dash_conjuration_options(b, c)
    (
        opp_targets,
        opp_shots,
        opp_sand,
        opp_sand_cost,
        budget,
        opp_slip,
        opp_slip_targets,
        opp_sand_slip_targets,
        opp_shot_slip_targets,
    ) = _opportunist_options(b, c)
    hold_targets, hold_limit, rp_rem, _po_rem, allow_reach = _dash_hold_options(
        b, c, opening=opening
    )
    fluid_sources, fluid_targets = _fluid_reserve_options(b, c)
    drop_cost: int | None = None
    if b.rules.movement.allows_prone() and not c.prone and b.field is not None:
        dash_extra = c.gear.armor_action_extra + c.gear.armor_dash_extra + c.bind_action_extra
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
        and not conj_spells
        and not opp_targets
        and not opp_shots
        and not opp_sand
        and not opp_slip_targets
        and not opp_sand_slip_targets
        and not opp_shot_slip_targets
        and hold_limit <= 0
        and not fluid_sources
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
            sand_targets=opp_sand,
            sand_cost=opp_sand_cost,
            opportunist_sand_slip_targets=opp_sand_slip_targets,
            opportunist_shot_slip_targets=opp_shot_slip_targets,
            fluid_sources=fluid_sources,
            fluid_targets=fluid_targets,
            spells=conj_spells,
        )
    )
    if isinstance(answer, Move):
        move(b, c, answer.path, on_turn=False, drop_prone=answer.drop_prone)
        return True
    if isinstance(answer, CastSpell):
        from stamina_engine.engine.procedures.magic import cast_spell

        b.ops.mark_conjuration_opp(c)
        b.ops.ability_used(c, "conjuration_specialist", "off_turn", 0)
        cast_spell(b, c, answer, on_turn=False)
        return True
    if isinstance(answer, DropProne):
        dash_extra = c.gear.armor_action_extra + c.gear.armor_dash_extra + c.bind_action_extra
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
    if isinstance(answer, ShiftHold):
        b.ops.shift_hold(c, answer.source, answer.transfers)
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
    if isinstance(answer, SandInTheEyes):
        patient = "patient_opportunist" in c.profile.abilities

        def _mark_opp_sand(spent: int, actor: CombatantState = c, is_pat: bool = patient) -> None:
            if is_pat:
                b.ops.spend_opportunist(actor, spent)
            else:
                b.ops.mark_opportunist(actor)
            b.ops.ability_used(actor, "opportunist", "off_turn", 0)

        slipped = bool(answer.slip_path)
        target = b.state.get(answer.target)

        def _sand_slip(
            actor: CombatantState = c, path: tuple[Cell, ...] = answer.slip_path
        ) -> bool:
            move(b, actor, path, on_turn=False, prepaid=True)
            if b.outcome is not None or not actor.active or not target.active:
                return False
            if b.field is None:
                return True
            return (
                actor.pos is not None
                and target.pos is not None
                and target.pos in reach_cells(b.field, actor.pos, 1, b.rules.grid)
            )

        applied = sand_in_the_eyes(
            b,
            c,
            target,
            on_commit=_mark_opp_sand,
            before_resolve=_sand_slip if slipped else None,
        )
        if applied:
            _offer_hit_and_run_post_slip(b, c, target.id, len(answer.slip_path))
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
        target = b.state.get(answer.target)
        circles = _slip_circles_target(b, c, target, answer.slip_path) if slipped else False
        slip_ok = True

        def _slip(actor: CombatantState = c, path: tuple[Cell, ...] = answer.slip_path) -> bool:
            """Packet 0.13.4: the attack is paid first; slip, then the target must be in reach."""
            nonlocal slip_ok
            move(b, actor, path, on_turn=False, prepaid=True)
            if b.outcome is not None or not actor.active or not target.active:
                slip_ok = False
                return False
            weapon = primary_melee_weapon(actor.gear)
            ok = (
                weapon is not None
                and not weapon.ranged
                and b.arena.in_reach(b.state, actor, target, weapon)
            )
            if not ok:
                slip_ok = False
            return ok

        committed = melee_attack(
            b,
            c,
            target,
            max_spend=budget,
            on_commit=_mark_opp,
            allow_withdraw=not slipped,
            before_roll=_slip if slipped else None,
            circle_guard_slip=circles,
        )
        if committed and slip_ok:
            _offer_hit_and_run_post_slip(b, c, target.id, len(answer.slip_path))
        return committed
    if isinstance(answer, Shoot):
        patient = "patient_opportunist" in c.profile.abilities

        def _mark_opp_shot(spent: int, actor: CombatantState = c, is_pat: bool = patient) -> None:
            if is_pat:
                b.ops.spend_opportunist(actor, spent)
            else:
                b.ops.mark_opportunist(actor)
            b.ops.ability_used(actor, "opportunist", "off_turn", 0)

        slipped = bool(answer.slip_path)
        target = b.state.get(answer.target)
        slip_ok = True

        def _shot_slip(
            actor: CombatantState = c, path: tuple[Cell, ...] = answer.slip_path
        ) -> bool:
            nonlocal slip_ok
            moved = move(b, actor, path, on_turn=False, prepaid=True)
            if b.outcome is not None or not actor.active or not target.active:
                slip_ok = False
                return False
            if moved < len(path):
                slip_ok = False
                return False
            return True

        fired = shoot(
            b,
            c,
            target,
            max_spend=budget,
            on_commit=_mark_opp_shot,
            hand=answer.hand,
            before_roll=_shot_slip if slipped else None,
            firing_from=answer.slip_path[-1] if slipped else None,
        )
        if fired and slip_ok:
            _offer_hit_and_run_post_slip(b, c, target.id, len(answer.slip_path))
        return fired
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
