"""Rounds, initiative and the turn loop (Packet: Starting Combat and Turn Structure)."""

import hashlib

from stamina_engine.abilities import framework as abilities
from stamina_engine.agents.decisions import (
    Attack,
    AttackBarrier,
    CastSpell,
    Draw,
    DropProne,
    DropSustain,
    EndTurn,
    Flee,
    HelpDying,
    HoldRequest,
    Move,
    SandInTheEyes,
    Shoot,
    StandUp,
    Surrender,
    SustainedView,
    SustainKeepRequest,
    TurnCommand,
    UseAbility,
)
from stamina_engine.core.dice import Dice, roll
from stamina_engine.engine.battle import Battle, BattleResult
from stamina_engine.engine.events import (
    BattleEnded,
    BattleStarted,
    InitiativeRolled,
    MapLoaded,
    RoundStarted,
)
from stamina_engine.engine.procedures.melee import (
    melee_attack,
    sand_in_the_eyes,
    sand_in_the_eyes_targets,
)
from stamina_engine.engine.procedures.movement import move, move_options, stand_up, stand_up_cost
from stamina_engine.engine.procedures.off_turn import off_turn_window
from stamina_engine.engine.procedures.ranged import draw, draw_options, shoot, shot_targets
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.threat import primary_melee_weapon
from stamina_engine.model.state import CombatantState, Status

cites = (
    "Packet: Starting Combat and Turn Structure",
    "Packet: Free Movement",
    "Packet: Dash",
    "Packet: Stamina",
    "Packet: Holds",
    "Packet: Dying and Death",
    "Packet: Helping the Dying",
    "Ledger CB-9",
    "Ledger CR-3",
    "Ledger IN-1",
)


def roll_initiative(b: Battle) -> tuple[str, ...]:
    """2d12 + bonus, rolled once per fight.

    turn_order.tiebreak selects how ties break: reroll, list_order, higher_agility, or
    agility_cunning_d12 (packet 0.11.2: higher Agility + Cunning, then d12 roll-off).
    """
    rule = b.rules.turn_order
    dice = rule.initiative_dice()
    source = b.dice.dice("initiative")
    rolls: list[tuple[str, int]] = []

    def roll_for(c: CombatantState) -> int:
        total = sum(roll(dice, source)) + c.gear.initiative_bonus
        rolls.append((c.id, total))
        return total

    def roll_d12(c: CombatantState) -> int:
        total = sum(roll(Dice(1, 12), source))
        rolls.append((c.id, total))
        return total

    def break_by_d12(group: list[CombatantState]) -> list[CombatantState]:
        if len(group) <= 1:
            return group
        totals = {c.id: roll_d12(c) for c in group}
        ranked = sorted(group, key=lambda c: -totals[c.id])
        out: list[CombatantState] = []
        i = 0
        while i < len(ranked):
            tied = [c for c in ranked[i:] if totals[c.id] == totals[ranked[i].id]]
            out.extend(break_by_d12(tied) if len(tied) > 1 else tied)
            i += len(tied)
        return out

    def ordered(group: list[CombatantState], totals: dict[str, int]) -> list[CombatantState]:
        # sorted() is stable: equal totals keep listed order.
        ranked = sorted(group, key=lambda c: -totals[c.id])
        tiebreak = rule.tiebreak_mode()
        if tiebreak == "list_order":
            return ranked
        out: list[CombatantState] = []
        i = 0
        while i < len(ranked):
            tied = [c for c in ranked[i:] if totals[c.id] == totals[ranked[i].id]]
            if len(tied) > 1 and tiebreak == "agility_cunning_d12":
                # Packet 0.11.2: higher Agility + Cunning first, then d12 roll-off.
                by_stat = sorted(
                    tied, key=lambda c: -(c.gear.attributes.AGI + c.gear.attributes.CUN)
                )
                j = 0
                while j < len(by_stat):
                    def _stat(c: CombatantState) -> int:
                        return c.gear.attributes.AGI + c.gear.attributes.CUN

                    val = _stat(by_stat[j])
                    sub = [c for c in by_stat[j:] if _stat(c) == val]
                    out.extend(break_by_d12(sub) if len(sub) > 1 else sub)
                    j += len(sub)
                i += len(tied)
                continue
            if len(tied) > 1 and tiebreak == "higher_agility":
                by_agi = sorted(tied, key=lambda c: -c.gear.attributes.AGI)
                agis = [c.gear.attributes.AGI for c in by_agi]
                if len(set(agis)) == len(agis):
                    out.extend(by_agi)
                    i += len(tied)
                    continue
            if len(tied) > 1:  # reroll among the tied creatures until they separate
                out.extend(ordered(tied, {c.id: roll_for(c) for c in tied}))
            else:
                out.extend(tied)
            i += len(tied)
        return out

    first = {c.id: roll_for(c) for c in b.state.combatants}
    order = tuple(c.id for c in ordered(list(b.state.combatants), first))
    b.ops.set_order(order)
    b.ops.emit(InitiativeRolled(tuple(rolls), order))
    return order


def take_turn(b: Battle, c: CombatantState) -> None:
    with b.context.frame(f"turn {c.id}"):
        b.ops.start_turn(c)
        dying_dice = b.rules.dying.roll_dice()
        if c.dying.in_shock and dying_dice is not None:
            was_active = c.active
            old_hp = c.hp
            attrs = c.gear.attributes
            bonus = b.rules.dying.roll_bonus(attrs.STR, attrs.WIL)
            total = sum(roll(dying_dice, b.dice.dice("dying"))) + bonus
            b.ops.dying_roll(c, total)
            if was_active and c.active and c.hp < old_hp:
                from stamina_engine.abilities.candidates_tree import offer_stay_up

                offer_stay_up(b, c)
            if was_active and not c.active:
                b.check_end()
                if b.outcome is not None:
                    return
        if c.active:
            if b.rules.resources.allows_spells():
                from stamina_engine.engine.procedures.magic import trigger_spirit_guardians

                trigger_spirit_guardians(b, c)
                if b.outcome is not None:
                    return
            if c.active:
                command_loop(b, c)
                if b.outcome is not None:
                    return  # the fight ended mid-turn
        b.ops.end_turn(c)
        opp = b.rules.opportunity
        if opp.holds_on() and opp.holds_return_at_turn_end():
            b.ops.return_holds(c)  # last turn's tokens come back now, before recovering
        if c.active and c.sustained and b.rules.resources.allows_spells():
            _sustain_keep_step(b, c)
        before = opp.holds_set_before_recovery()
        if before:
            set_holds(b, c)
        if c.skip_next_recovery:
            b.ops.skip_recovery(c, "second_wind")
        elif c.is_paralyzed:
            b.ops.skip_recovery_paralyzed(c)
        elif c.active or b.rules.resources.recovers_while_incapacitated():
            b.ops.recover(c, c.profile.recovery)
        if not before:
            set_holds(b, c)
        off_turn_window(b, c)


def _sustain_keep_step(b: Battle, c: CombatantState) -> None:
    """End-of-turn Step 2 (Packet 0.14.0): expire Bind Person sustains at 0 Bind, let caster
    voluntarily drop sustained spells before recovery, and refill any Elastic-Ward-drained
    sustained spells from ready stamina (or end them to ready stamina)."""
    for s in list(c.sustained):
        if s.spell_id != "bind_person":
            continue
        still_bound = any(
            b.state.get(tid).bind is not None
            and b.state.get(tid).bind.sustain_id == s.id  # type: ignore[union-attr]
            and b.state.get(tid).bind.score > 0  # type: ignore[union-attr]
            for tid in s.targets
        )
        if not still_bound:
            b.ops.end_sustain(c, s.id, "bind_expired", to_ready=True)
    if not c.sustained:
        return
    views = tuple(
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
        for s in c.sustained
    )
    ans = b.broker.sustain_keep(
        SustainKeepRequest(c.id, b.observe(c.id), b.context.path(), views)
    )
    for sid in ans.drop:
        b.ops.end_sustain(c, sid, "dropped_end_turn", to_ready=True)
    for s in list(c.sustained):
        needed = s.sustain_cost - s.held
        if needed > 0:
            if c.stamina >= needed:
                b.ops.refill_sustain(c, s.id)
            else:
                b.ops.end_sustain(c, s.id, "unpaid_refill", to_ready=True)


def set_holds(b: Battle, c: CombatantState) -> None:
    """Packet: Holds (0.11.1+): at the end of your turn, before or after you recover (a
    switch), put ready stamina on enemies as held stamina: enemies within your reach, or any
    enemy (a switch; 0.11.1)."""
    rule = b.rules.opportunity
    if not rule.holds_on() or b.outcome is not None:
        return
    if b.field is None and b.rules.resources.core_abilities_mode() != "in_fight":
        return
    if not c.active or c.stamina <= 0 or c.is_slowed:
        return
    enemy_targets = [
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
    ]
    # Shield Wall (Fighter T3, Packet 0.13.5): also allows placing held stamina on allies.
    ally_targets = (
        [
            o.id
            for o in b.state.combatants
            if o.team == c.team and o.id != c.id and o.active
        ]
        if "shield_wall" in c.profile.abilities
        else []
    )
    targets_ = tuple(enemy_targets + ally_targets)
    allow_reach = (
        "hold_the_line" in c.profile.abilities and primary_melee_weapon(c.gear) is not None
    )
    if not targets_ and not allow_reach:
        return
    limit = rule.hold_limit(c.stamina)
    if limit <= 0:
        return
    answer = b.broker.holds(
        HoldRequest(
            c.id,
            b.observe(c.id),
            b.context.path(),
            targets_,
            limit,
            allow_reach_hold=allow_reach,
        )
    )
    if answer.reach > 0:
        b.ops.set_reach_hold(c, answer.reach)
    else:
        for target, n in answer.tokens.items():
            b.ops.set_hold(c, target, n)


def help_dying_targets(b: Battle, c: CombatantState) -> tuple[str, ...]:
    """Creatures in System Shock within 1 square that c can afford to tend (packet 0.11.2)."""
    if not b.rules.dying.helps_dying() or not c.active:
        return ()
    if b.pricing.help_dying(
        c.trackers, extra=c.gear.armor_action_extra + c.bind_action_extra
    ).total > c.stamina:
        return ()
    out = []
    for o in b.state.combatants:
        if o.id == c.id or not o.dying.in_shock or o.dying.dead:
            continue
        if b.field is None or (
            c.pos is not None
            and o.pos is not None
            and distance(c.pos, o.pos, b.rules.grid) <= 1
        ):
            out.append(o.id)
    return tuple(out)


def command_loop(b: Battle, c: CombatantState) -> None:
    """Move and act in any order until the agent ends the turn (Packet: Starting Combat and
    Turn Structure: movement can be split up around actions)."""
    spells_on = b.rules.resources.allows_spells()
    while c.active:
        paralyzed = c.is_paralyzed
        can_drop = b.rules.movement.allows_prone() and not c.prone and not paralyzed
        stand_cost = None if paralyzed else stand_up_cost(b, c, on_turn=True)
        sand_tgts, sand_cost = ((), None) if paralyzed else sand_in_the_eyes_targets(b, c)
        if spells_on:
            from stamina_engine.engine.procedures.magic import (
                attack_barrier,
                barrier_targets,
                cast_spell,
                spell_options,
            )

            sp_opts = () if paralyzed else spell_options(b, c)
            sust_ids = tuple(s.id for s in c.sustained)
            melee_bars, ranged_bars = ((), ()) if paralyzed else barrier_targets(b, c)
        else:
            sp_opts, sust_ids, melee_bars, ranged_bars = (), (), (), ()
        answer = b.broker.turn_command(
            TurnCommand(
                c.id,
                b.observe(c.id),
                b.context.path(),
                () if paralyzed else targets(b, c),
                None if paralyzed else move_options(b, c, on_turn=True),
                () if paralyzed else shot_targets(b, c),
                () if paralyzed else draw_options(b, c, on_turn=True),
                (not paralyzed)
                and b.field is not None
                and c.pos is not None
                and b.field.is_exit(c.pos),
                b.field is not None,
                () if paralyzed else abilities.options(b, c, "turn"),
                () if paralyzed else help_dying_targets(b, c),
                can_drop,
                stand_cost,
                sand_tgts,
                sand_cost,
                spells=sp_opts,
                sustained_ids=sust_ids,
                barrier_targets=melee_bars,
                ranged_barrier_targets=ranged_bars,
            )
        )
        if isinstance(answer, EndTurn):
            return
        if isinstance(answer, Move):
            move(b, c, answer.path, on_turn=True, drop_prone=answer.drop_prone)
        elif isinstance(answer, DropProne):
            b.ops.set_prone(c, True)
        elif isinstance(answer, StandUp):
            stand_up(b, c, on_turn=True)
        elif isinstance(answer, Attack):
            melee_attack(b, c, b.state.get(answer.target))
            if c.merciless_ended_turn:
                return
        elif isinstance(answer, SandInTheEyes):
            sand_in_the_eyes(b, c, b.state.get(answer.target))
        elif isinstance(answer, Shoot):
            shoot(b, c, b.state.get(answer.target), hand=answer.hand)
        elif isinstance(answer, CastSpell):
            cast_spell(b, c, answer)
        elif isinstance(answer, DropSustain):
            b.ops.end_sustain(c, answer.sustain_id, "dropped_turn", to_ready=False)
        elif isinstance(answer, AttackBarrier):
            attack_barrier(b, c, answer)
        elif isinstance(answer, Draw):
            draw(b, c, answer.loadout, on_turn=True)
        elif isinstance(answer, UseAbility):
            abilities.use(b, c, answer.name, "turn")
        elif isinstance(answer, HelpDying):
            quote = b.pricing.help_dying(
                c.trackers, extra=c.gear.armor_action_extra + c.bind_action_extra
            )
            b.ops.spend(c, quote, "help_dying")
            total = sum(roll(b.rules.dying.help_dice(), b.dice.dice("dying"))) + (
                c.gear.attributes.INT
            )
            b.ops.tend(c, b.state.get(answer.target), total)
        elif isinstance(answer, Flee | Surrender):
            if isinstance(answer, Flee):
                b.ops.flee(c)
            else:
                b.ops.surrender(c)
            b.check_end()
            return
        if b.outcome is not None:
            return


def targets(b: Battle, c: CombatantState, max_spend: int | None = None) -> tuple[str, ...]:
    """Active enemies in the main melee weapon's reach (or unarmed strike's reach if a free
    hand is available), if a step is affordable."""
    weapon = primary_melee_weapon(c.gear)
    if weapon is None or weapon.ranged:
        return ()
    limit = c.stamina if max_spend is None else min(c.stamina, max_spend)
    prone_extra = b.rules.movement.prone_stamina_extra() if c.prone else 0
    if (
        b.pricing.melee_attack(
            weapon.base,
            1,
            c.trackers,
            light=weapon.light,
            extra=c.gear.armor_action_extra + c.bind_action_extra + prone_extra,
        ).total
        > limit
    ):
        return ()
    return tuple(
        o.id for o in b.state.enemies_of(c) if o.active and b.arena.in_reach(b.state, c, o, weapon)
    )


def place_everyone(b: Battle) -> None:
    """On a map: record the map, then put each creature on its starting square."""
    if b.field is None:
        return
    rows = "\n".join(b.field.rows).encode()
    b.ops.emit(
        MapLoaded(b.field.name, b.field.width, b.field.height, hashlib.sha256(rows).hexdigest())
    )
    for e in b.entrants:
        assert e.pos is not None
        b.ops.place(b.state.get(e.id), e.pos)


OUT = (Status.DEAD, Status.FLED, Status.SURRENDERED)


def play_round(b: Battle) -> None:
    """Each creature's turn in initiative order. A Rogue may jump in between turns, or wait
    at its turn's start and come back after a later turn (Packet: Core Abilities); the order
    it actually took becomes its slot from the next round on (Assumptions register)."""
    queue = list(b.state.order)
    taken: list[str] = []
    while queue and b.outcome is None:
        _rogue_jump(b, queue)
        cid = queue.pop(0)
        c = b.state.get(cid)
        if c.status in OUT:
            continue
        if c.active and queue and abilities.window(b, c, "turn_start", {"later": len(queue)}):
            b.ops.delay(c, True)
            queue.insert(1, cid)  # after the next creature's turn
            continue
        if cid in b.state.delayed:
            b.ops.delay(c, False)
        take_turn(b, c)
        taken.append(cid)
    if b.outcome is None:
        new = tuple(taken) + tuple(cid for cid in b.state.order if cid not in taken)
        if new != b.state.order:
            b.ops.reorder(new)


def _rogue_jump(b: Battle, queue: list[str]) -> None:
    """Between turns: a Rogue later in the queue (or waiting) may take its turn now."""
    for rid in queue[1:]:
        r = b.state.get(rid)
        if not r.active or rid in b.state.acted:
            continue
        if abilities.window(b, r, "between_turns", {"next": queue[0]}) == "rogue_core":
            queue.remove(rid)
            queue.insert(0, rid)
            return


def run_battle(b: Battle) -> BattleResult:
    b.ops.emit(
        BattleStarted(
            b.seed,
            b.rules.name,
            b.rules.digest(),
            tuple(c.id for c in b.state.combatants),
            b.dice_mode,
        )
    )
    place_everyone(b)
    if b.rules.resources.allows_spells():
        from stamina_engine.engine.procedures.magic import apply_precast_spells

        apply_precast_spells(b)
    order = roll_initiative(b)
    b.check_end()  # a side with no one able to fight has already lost
    round_ = 0
    while b.outcome is None and round_ < b.round_cap:
        round_ += 1
        b.ops.set_round(round_)
        b.ops.emit(RoundStarted(round_))
        with b.context.frame(f"round {round_}"):
            if round_ == 1 and b.rules.off_turn.opens_fight():
                off_turn_window(b, None)  # 0.11.0: a dash phase before the first turn
            play_round(b)
        b.end_of_round()
    winner, reason = b.outcome if b.outcome is not None else (None, "round_cap")
    b.ops.emit(BattleEnded(reason, winner, round_))
    return BattleResult(
        winner,
        reason,
        round_,
        order,
        b.state,
        tuple(b.log),
        tuple(b.broker.records),
        b.objective_status(),
    )
