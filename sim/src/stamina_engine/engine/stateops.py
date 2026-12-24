"""StateOps: the only code that writes battle state (ground rule 3).

Each op checks the rules' invariants, applies the change, and appends a typed event. With
check=True every op re-validates the whole state afterwards.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace

from stamina_engine.core.errors import EngineError, RulesError, Unaffordable
from stamina_engine.engine.events import (
    AbilityUsed,
    BarrierCreated,
    BarrierDamaged,
    BarrierDestroyed,
    Collapsed,
    ControlChanged,
    DebtPaid,
    Drew,
    DyingHelped,
    DyingRolled,
    EscalationAdded,
    Event,
    Fled,
    ForcedMoved,
    HoldEnded,
    HoldSet,
    HoldShifted,
    HoldSpent,
    HoldsReturned,
    Indebted,
    Injured,
    Moved,
    ObjectiveProgress,
    ObjectiveReached,
    ObjectiveResolved,
    OrderChanged,
    Placed,
    ProneChanged,
    Recovered,
    RecoverySkipped,
    SpellBuffApplied,
    SpellSustained,
    SpellSustainEnded,
    SpellSustainSuppressed,
    Spent,
    Surrendered,
    TurnEnded,
    TurnStarted,
    UnshakenPreserved,
    WeaponThrown,
)
from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import distance, step_allowed
from stamina_engine.grid.threat import Body, can_pass
from stamina_engine.model.state import (
    OBJECTIVE_DONE,
    OBJECTIVE_FAILED,
    OBJECTIVE_OPEN,
    BarrierState,
    BattleState,
    BindEffect,
    CombatantState,
    SustainedSpell,
)
from stamina_engine.rules.pricing import Quote, Trackers, sustain_surcharge_for_count
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.effects import effective_hold_resilience

cites = (
    "Packet: Stamina",
    "Packet: Holds",
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Will",
    "Packet: Forced Movement",
    "Packet: Dying and Death",
    "Packet: Helping the Dying",
    "Packet: Actions and Escalation",
    "Packet: Free Movement",
    "Packet: Dash",
    "Ledger MV-1",
    "Ledger MV-2",
    "Ledger CR-2",
    "Ledger CR-3",
    "Ledger IN-1",
)


class StateOps:
    def __init__(
        self,
        state: BattleState,
        rules: RuleSet,
        log: list[Event],
        check: bool = False,
        field: Battlefield | None = None,
    ) -> None:
        self.state = state
        self.rules = rules
        self.log = log
        self.check = check
        self.field = field  # None in the all-adjacent arena: nothing can move
        self.listeners: list[Callable[[Event], None]] = []  # e.g. the public ledger

    # --- reads used by the ops -------------------------------------------------------

    def max_stamina(self, c: CombatantState) -> int:
        """Maximum stamina uses current HP, so injuries lower it (Packet: Stamina)."""
        return self.rules.resources.max_stamina(c.hp, c.profile.level)

    # --- ops -------------------------------------------------------------------------

    def spend(
        self, c: CombatantState, quote: Quote, category: str, allow_debt: bool = False
    ) -> None:
        """Pay a quote. With allow_debt (avoidance under opportunity.avoid_debt only), a
        shortfall becomes debt instead of being refused; stamina never goes below 0."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't spend stamina")
        owed = max(0, quote.total - c.stamina)
        if owed and not allow_debt:
            raise Unaffordable(f"{c.id}: {category} costs {quote.total}, has {c.stamina}")
        c.stamina -= quote.total - owed
        c.trackers = quote.after(c.trackers)
        if self.state.turn_of == c.id and quote.advances:
            c.acted_or_moved_this_turn = True
        self._emit(Spent(c.id, quote.total, category, quote.track.value, quote.parts, c.stamina))
        if owed:
            c.debt += owed
            self._emit(Indebted(c.id, owed, c.debt))

    def recover(self, c: CombatantState, amount: int) -> None:
        """Recover up to maximum stamina; anything over the cap is wasted. Debt is paid
        first."""
        paid = min(c.debt, amount)
        if paid:
            c.debt -= paid
            self._emit(DebtPaid(c.id, paid, c.debt))
        gained = max(0, min(amount - paid, self.max_stamina(c) - c.stamina - c.set_aside))
        c.stamina += gained
        self._emit(Recovered(c.id, gained, amount - paid - gained, c.stamina))

    def _clamp_stamina_to_max(self, c: CombatantState) -> list[Event]:
        """Clamp ready, parked, held, and sustained stamina to `self.max_stamina(c)`; returns
        any deferred sustain-ended events (so callers emit them after clamping passes validate)."""
        deferred: list[Event] = []
        over = c.stamina + c.set_aside - self.max_stamina(c)
        if over <= 0:
            return deferred
        tokens_first = self.rules.opportunity.wound_clamps_tokens_first()
        if not tokens_first:
            cut = min(over, c.stamina)
            c.stamina -= cut
            over -= cut
        cut = min(over, c.parked)
        c.parked -= cut
        over -= cut
        for target in sorted(c.holds, key=lambda t: -c.holds[t]):
            cut = min(over, c.holds[target])
            c.holds[target] -= cut
            over -= cut
        c.holds = {t: n for t, n in c.holds.items() if n > 0}
        if c.reach_hold > 0 and over > 0:
            cut = min(over, c.reach_hold)
            c.reach_hold -= cut
            over -= cut
        # Sustained spells: clamping below a spell's full Sustain cost breaks the spell
        # into parked stamina, which absorbs the remaining excess.
        while over > 0 and c.sustained:
            victim = c.sustained[-1]
            ev = self._drop_sustain_raw(c, victim.id, "clamped", to_ready=False)
            if ev is not None:
                deferred.append(ev)
            cut = min(over, c.parked)
            c.parked -= cut
            over -= cut
        if tokens_first:
            cut = min(over, c.stamina)
            c.stamina -= cut
            over -= cut
        return deferred

    def _on_downed(self, c: CombatantState, *, was_active: bool) -> None:
        """Drop a newly downed creature's holds/sustains and resolve Release the Breath /
        ally Shield Wall holds pointing at it."""
        if not c.active and (c.holds or c.reach_hold > 0 or c.sustained):
            for target in list(c.holds):
                left = c.holds.pop(target)
                c.parked += left
                self._emit(HoldEnded(c.id, target, "holder_down", left))
            if c.reach_hold > 0:
                left = c.reach_hold
                c.reach_hold = 0
                c.parked += left
                self._emit(HoldEnded(c.id, "*", "holder_down", left))
            for s in list(c.sustained):
                self.end_sustain(c, s.id, "holder_down", to_ready=False)
        if was_active and not c.active:
            # Release the Breath returns enemy holds directly to ready stamina; ally holds
            # (Shield Wall) end into returning stamina when the held ally goes down.
            for holder in self.state.combatants:
                if holder is not c and c.id in holder.holds:
                    if (
                        holder.active
                        and holder.team != c.team
                        and "release_the_breath" in holder.profile.abilities
                    ):
                        amt = holder.holds.pop(c.id)
                        holder.stamina += amt
                        self._emit(HoldEnded(holder.id, c.id, "target_down_ready", 0))
                        self._emit(HoldsReturned(holder.id, amt, holder.stamina))
                    elif holder.team == c.team:
                        self.end_hold(holder, c.id, "target_down")

    def injure(
        self,
        c: CombatantState,
        damage: int,
        *,
        from_attack: bool = True,
        unshaken_keep: tuple[Mapping[str, int], int, tuple[str, ...]] | None = None,
    ) -> None:
        """Lose HP through the dying rule, handle hold resilience / Unshaken / Sustain breaking,
        and clamp stamina to the new maximum."""
        if damage <= 0:
            return
        was_active = c.active
        resilience = effective_hold_resilience(self.state, self.field, self.rules.grid, c)
        c.dying = self.rules.dying.take_damage(c.dying, damage, hp_max=c.profile.hp_max)
        if c.dying.hp <= c.incap_threshold or self.max_stamina(c) <= 0:
            c.incapacitated = True
        c.damage_taken.append(damage)
        wil = c.gear.attributes.WIL
        has_active_holds = bool(c.holds) or c.reach_hold > 0 or bool(c.sustained)
        # Hold preservation: either odd-Will (+Aura) hold resilience (0.14.0) or legacy
        # threshold Unshaken (0.13.3: HP <= WIL).
        unshaken_mode = self.rules.resources.unshaken_behavior()
        resilience_kept = (
            has_active_holds
            and c.active
            and self.rules.opportunity.holds_break_on_injury()
            and from_attack
            and (
                (resilience > 0 and damage <= resilience)
                or (
                    unshaken_mode == "threshold"
                    and "unshaken" in c.profile.abilities
                    and wil > 0
                    and damage <= wil
                )
            )
        )
        # Reworked Unshaken (0.14.0): erode unkept holds/sustains into returning stamina BEFORE
        # max-stamina clamping so dropped holds absorb the cap reduction first. Defer emitting
        # until after clamping so `validate()` never fires on transient pre-clamp stamina!
        deferred: list[Event] = []
        kept_by_unshaken = False
        if (
            not resilience_kept
            and unshaken_keep is not None
            and has_active_holds
            and c.active
            and self.rules.opportunity.holds_break_on_injury()
        ):
            keep_holds, keep_reach, keep_sustains = unshaken_keep
            keep_set = set(keep_sustains)
            kept_total = 0
            dropped_total = 0
            for target in list(c.holds):
                orig = c.holds[target]
                keep_n = min(orig, max(0, keep_holds.get(target, 0)))
                drop_n = orig - keep_n
                kept_total += keep_n
                if drop_n > 0:
                    dropped_total += drop_n
                    c.parked += drop_n
                    if keep_n == 0:
                        del c.holds[target]
                    else:
                        c.holds[target] = keep_n
                    deferred.append(HoldEnded(c.id, target, "injured", drop_n))
            if c.reach_hold > 0:
                keep_r = min(c.reach_hold, max(0, keep_reach))
                drop_r = c.reach_hold - keep_r
                kept_total += keep_r
                if drop_r > 0:
                    dropped_total += drop_r
                    c.reach_hold = keep_r
                    c.parked += drop_r
                    deferred.append(HoldEnded(c.id, "*", "injured", drop_r))
            for s in list(c.sustained):
                if s.id in keep_set:
                    kept_total += s.held
                else:
                    dropped_total += s.held
                    ev = self._drop_sustain_raw(c, s.id, "injured", to_ready=False)
                    if ev is not None:
                        deferred.append(ev)
            kept_total += c.sustain_surcharge
            deferred.append(UnshakenPreserved(c.id, kept_total, dropped_total))
            kept_by_unshaken = True
        deferred.extend(self._clamp_stamina_to_max(c))
        for dev in deferred:
            self._emit(dev)
        if (
            not resilience_kept
            and not kept_by_unshaken
            and (c.holds or c.reach_hold > 0 or c.sustained)
            and c.active
            and self.rules.opportunity.holds_break_on_injury()
        ):
            for target in list(c.holds):  # a wounded holder drops its holds; tokens stay out
                self.end_hold(c, target, "injured")
            if c.reach_hold > 0:
                self.end_reach_hold(c, "injured")
            for s in list(c.sustained):
                self.end_sustain(c, s.id, "injured", to_ready=False)
        self._on_downed(c, was_active=was_active)
        self._emit(Injured(c.id, damage, c.hp, c.dying.shock, c.stamina, c.status.value))

    def collapse(self, c: CombatantState, reason: str = "voluntary") -> None:
        """Last Stand / Unbroken (Packet 0.14.0): voluntarily fall incapacitated while <= 0 HP."""
        if not c.active or c.hp > 0:
            raise RulesError(f"{c.id} can't voluntarily fall incapacitated at {c.hp} HP")
        c.incapacitated = True
        self._on_downed(c, was_active=True)
        self._emit(Collapsed(c.id, c.hp, reason))

    def dying_roll(self, c: CombatantState, total: int) -> None:
        was_active = c.active
        c.dying = self.rules.dying.dying_roll(c.dying, total, hp_max=c.profile.hp_max)
        if c.dying.hp <= c.incap_threshold or self.max_stamina(c) <= 0:
            c.incapacitated = True
        for dev in self._clamp_stamina_to_max(c):
            self._emit(dev)
        self._on_downed(c, was_active=was_active)
        self._emit(DyingRolled(c.id, total, c.dying.shock, c.status.value))

    def tend(self, helper: CombatantState, target: CombatantState, total: int) -> bool:
        """Helping the Dying (packet 0.11.2+): roll 2d12 + INT to tend a dying creature."""
        if not helper.active:
            raise RulesError(f"{helper.id} is {helper.status.value} and can't tend")
        if not target.dying.in_shock or target.dying.dead:
            raise RulesError(f"{target.id} isn't dying")
        new_state, succeeded = self.rules.dying.tend(
            target.dying, total, hp_max=target.profile.hp_max
        )
        target.dying = new_state
        self._emit(
            DyingHelped(
                helper.id, target.id, total, succeeded, target.dying.shock, target.status.value
            )
        )
        return succeeded

    def start_turn(self, c: CombatantState) -> None:
        """The on-turn surcharge and the off-turn track both reset at the start of your turn,
        and your free movement is back. Squares bought last turn don't carry over."""
        if self.rules.off_turn.unified():
            # 0.11.0: the escalation carries into your turn; it resets when the turn ends.
            c.trackers = Trackers(c.trackers.actions_this_turn, 0, c.trackers.strain)
        else:
            c.trackers = Trackers(0, 0, c.trackers.strain)
        if not self.rules.opportunity.holds_return_at_turn_end():
            self.return_holds(c)  # the hold rule: tokens come back at the start of your turn
        if c.rebuke_no_free_move or c.is_slowed:
            c.free_move_left = 0
            c.rebuke_no_free_move = False
        else:
            c.free_move_left = c.gear.movement
        c.misty_step_free_used = False
        # Bind Person: decay Bind by 3 at the start of the caster's turn (0 expires at turn end).
        for s in c.sustained:
            if s.spell_id != "bind_person":
                continue
            for tid in s.targets:
                t = self.state.get(tid)
                if t.bind is not None and t.bind.sustain_id == s.id and t.bind.score > 0:
                    new_score = max(0, t.bind.score - 3)
                    t.bind = BindEffect(c.id, s.id, new_score)
                    self._emit(ControlChanged(t.id, "bind_person", new_score, c.id))
        c.spirit_guardians_hit_turn = set()
        c.banked = 0
        c.used_weapon = False
        c.bow_hands = False
        c.acted_or_moved_this_turn = False
        c.duelist_extra_used = False
        c.duelist_footwork_used = False
        c.measured_tempo_used = False
        c.closing_charge_used = False
        c.merciless_ended_turn = False
        c.circled_enemies_turn = set()
        c.circle_guard_turn_used = False
        c.step_costs = []
        c.press_wound_used = False
        c.attacked_enemies_turn = set()
        c.many_hands_used = 0
        c.tumbled_past = set()
        for o in self.state.combatants:
            o.cornered_used = False
        self.state.turn_of = c.id
        self.state.acted = self.state.acted | {c.id}
        self._emit(TurnStarted(c.id, self.state.round))

    def end_turn(self, c: CombatantState) -> None:
        if self.rules.off_turn.unified():
            c.trackers = Trackers(0, 0, c.trackers.strain)
        c.opportunist_used = False
        c.opportunist_spent = 0
        c.sand_in_the_eyes_hit = False
        c.circled_enemies_turn = set()
        c.circled_enemies_opp = set()
        c.circle_guard_opp_used = False
        c.conjuration_opp_used = False
        if c.guiding_ward_turns > 0:
            c.guiding_ward_turns -= 1
        if c.bolster_resolve_turns > 0:
            c.bolster_resolve_turns -= 1
        if c.dazzling_rebuke_turns > 0:
            c.dazzling_rebuke_turns -= 1
        c.dazzling_rebuke_next = False
        for o in self.state.combatants:
            o.tumbled_past = set()
            o.no_oa_until_phase_end = False
            if o.off_balance_turns > 0:
                o.off_balance_turns -= 1
            if o.guiding_bolt_caster == c.id and o.guiding_bolt_turns > 0:
                o.guiding_bolt_turns -= 1
                if o.guiding_bolt_turns == 0:
                    o.guiding_bolt_caster = None
        self.state.turn_of = None
        self._emit(TurnEnded(c.id))

    def mark_tumbled(self, c: CombatantState, enemies: tuple[str, ...]) -> None:
        """Tumble: enemies paid to avoid a movement OA are covered for the rest of this phase."""
        if enemies:
            c.tumbled_past.update(enemies)
            self._bump()

    def set_no_oa(self, c: CombatantState) -> None:
        """Intercept (Fighter T2): cannot make OAs for the rest of this turn or dash phase."""
        if not c.no_oa_until_phase_end:
            c.no_oa_until_phase_end = True
            self._bump()

    def clear_phase_flags(self) -> None:
        """Clear per-dash-phase Tumble coverage, Intercept no-OA, and Circle the Guard flags."""
        changed = False
        for o in self.state.combatants:
            if (
                o.tumbled_past
                or o.no_oa_until_phase_end
                or o.circled_enemies_opp
                or o.circle_guard_opp_used
            ):
                o.tumbled_past = set()
                o.no_oa_until_phase_end = False
                o.circled_enemies_opp = set()
                o.circle_guard_opp_used = False
                changed = True
        if changed:
            self._bump()

    def clear_all_tumbled(self) -> None:
        """Alias clearing per-dash-phase flags at the end of a dash phase."""
        self.clear_phase_flags()

    def record_melee_target(
        self, c: CombatantState, target_id: str, *, used_many_hands: bool = False
    ) -> None:
        """Many Hands: track enemies attacked this turn and escalation freezes used (max 2)."""
        c.attacked_enemies_turn.add(target_id)
        if used_many_hands:
            c.many_hands_used += 1
        self._bump()

    # --- holds (packet 0.11.1+) ------------------------------------------------------

    def return_holds(self, c: CombatantState) -> None:
        """All of a holder's non-sustained tokens come back to ready stamina; those holds end.
        Sustained spells remain held until dropped voluntarily or broken (Packet 0.14.0)."""
        back = sum(c.holds.values()) + c.reach_hold + c.parked
        if not back:
            return
        c.holds = {}
        c.reach_hold = 0
        c.parked = 0
        c.stamina += back
        self._emit(HoldsReturned(c.id, back, c.stamina))

    # --- spells, Sustain & barriers (Packet 0.14.0) ----------------------------------

    def sustain_spell(
        self,
        c: CombatantState,
        spell_id: str,
        cost: int,
        targets: tuple[str, ...],
        stat_value: int,
        *,
        barrier_cells: tuple[Cell, ...] = (),
        barrier_hp: int = 24,
        barrier_armor: int = 3,
        abjurer_ally_ward: bool = False,
    ) -> SustainedSpell:
        """Move `cost` ready stamina (+ multi-sustain marginal surcharge) into held stamina
        sustaining `spell_id`."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't sustain {spell_id}")
        step = self.rules.resources.sustain_escalation_step()
        old_surcharge = c.sustain_surcharge
        new_surcharge = sustain_surcharge_for_count(len(c.sustained) + 1, step)
        marginal = max(0, new_surcharge - old_surcharge)
        total_need = cost + marginal
        if total_need > c.stamina:
            raise Unaffordable(
                f"{c.id}: sustain {spell_id} costs {cost} + {marginal} multi = {total_need}, "
                f"has {c.stamina}"
            )
        c.stamina -= total_need
        self.state.spell_seq += 1
        sid = f"{c.id}:{spell_id}:{self.state.spell_seq}"
        bid: str | None = None
        if barrier_cells:
            bid = f"wall:{self.state.spell_seq}"
            barrier = BarrierState(
                id=bid,
                caster_id=c.id,
                sustain_id=sid,
                cells=barrier_cells,
                hp=barrier_hp,
                hp_max=barrier_hp,
                armor=barrier_armor,
            )
            self.state.barriers.append(barrier)
        entry = SustainedSpell(
            id=sid,
            spell_id=spell_id,
            caster_id=c.id,
            sustain_cost=cost,
            targets=targets,
            stat_value=stat_value,
            barrier_id=bid,
            abjurer_ally_ward=abjurer_ally_ward,
            held=cost,
        )
        c.sustained.append(entry)
        c.sustain_surcharge = new_surcharge
        self._emit(SpellSustained(c.id, sid, spell_id, cost, targets, c.stamina))
        if barrier_cells and bid is not None:
            self._emit(BarrierCreated(c.id, bid, sid, barrier_cells, barrier_hp))
        self.update_abjuration_suppression()
        return entry

    def _drop_sustain_raw(
        self,
        c: CombatantState,
        sustain_id: str,
        reason: str,
        *,
        to_ready: bool = False,
    ) -> SpellSustainEnded | None:
        idx = next((i for i, s in enumerate(c.sustained) if s.id == sustain_id), None)
        if idx is None:
            return None
        step = self.rules.resources.sustain_escalation_step()
        old_surcharge = c.sustain_surcharge
        entry = c.sustained.pop(idx)
        new_surcharge = sustain_surcharge_for_count(len(c.sustained), step)
        freed_surcharge = max(0, old_surcharge - new_surcharge)
        c.sustain_surcharge = new_surcharge
        if entry.barrier_id is not None:
            self.state.barriers = [b for b in self.state.barriers if b.id != entry.barrier_id]
        if entry.spell_id == "bind_person":
            for tid in entry.targets:
                t = self.state.get(tid)
                if t.bind is not None and t.bind.sustain_id == entry.id:
                    t.bind = None
                    self._emit(ControlChanged(t.id, "bind_person", 0, c.id))
        refund = entry.held + freed_surcharge
        if to_ready:
            c.stamina += refund
        else:
            c.parked += refund
        return SpellSustainEnded(
            c.id,
            entry.id,
            entry.spell_id,
            reason,
            to_ready,
            c.stamina,
        )

    def drain_sustain_for_ward(
        self, c: CombatantState, pips_cost: int, *, protect_target: str
    ) -> tuple[str, ...]:
        """Abjuration Specialist (Elastic Arcane Ward): drain `pips_cost` held Sustain pips
        from `c.sustained` (never draining multi-sustain surcharge). Keeps spells >= 1 pip first
        and saves `mage_ward` on `protect_target` for last. Ends any spell drained to 0 pips
        immediately into returning stamina (releasing freed multi-sustain surcharge). Returns IDs
        of ended sustains."""
        if pips_cost <= 0:
            return ()
        total_avail = sum(s.held for s in c.sustained)
        if pips_cost > total_avail:
            raise Unaffordable(f"{c.id}: elastic ward needs {pips_cost} pips, has {total_avail}")
        remaining = pips_cost
        # Pass 1: drain spare pips (leaving >= 1 pip on every spell), highest held first.
        def _sort_key(s: SustainedSpell) -> tuple[int, int]:
            keep_last = 1 if (s.spell_id == "mage_ward" and protect_target in s.targets) else 0
            return (keep_last, -s.held)

        for s in sorted(c.sustained, key=_sort_key):
            if remaining <= 0:
                break
            spare = max(0, s.held - 1)
            take = min(remaining, spare)
            if take > 0:
                s.held -= take
                remaining -= take
        # Pass 2: if still short, drain final pips (ending those spells immediately!).
        ended: list[str] = []
        if remaining > 0:
            for s in sorted(list(c.sustained), key=_sort_key):
                if remaining <= 0:
                    break
                take = min(remaining, s.held)
                if take > 0:
                    s.held -= take
                    remaining -= take
                if s.held <= 0:
                    self.end_sustain(c, s.id, "ward_drained", to_ready=False)
                    ended.append(s.id)
        self._bump()
        return tuple(ended)

    def refill_sustain(self, c: CombatantState, sustain_id: str) -> None:
        """Step 2 of end-of-turn: top up a partially drained sustained spell from ready stamina."""
        entry = next((s for s in c.sustained if s.id == sustain_id), None)
        if entry is None:
            return
        needed = max(0, entry.sustain_cost - entry.held)
        if needed <= 0:
            return
        if needed > c.stamina:
            raise Unaffordable(f"{c.id}: refill {entry.spell_id} costs {needed}, has {c.stamina}")
        c.stamina -= needed
        entry.held = entry.sustain_cost
        self._bump()

    def teleport_to(self, c: CombatantState, dest: Cell) -> None:
        """Teleport (Flicker, Misty Step): move directly to an empty visible square without
        crossing intervening squares or spending Movement."""
        if self.field is None or c.pos is None:
            raise EngineError("the all-adjacent arena has no squares")
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't teleport")
        if not self.field.walkable(dest) or dest in self.state.barrier_cells():
            raise RulesError(f"{c.id} can't teleport into {dest}")
        if any(o.active or self.rules.grid.bodies_block_stop() for o in self.state.at(dest)):
            raise RulesError(f"{c.id} can't teleport into occupied square {dest}")
        frm = c.pos
        c.pos = dest
        self._emit(Moved(c.id, frm, dest, "teleport"))
        self.update_abjuration_suppression()

    def mark_misty_step_free(self, c: CombatantState) -> None:
        """Misty Step: mark the once-per-turn +0 escalation cast used."""
        if not c.misty_step_free_used:
            c.misty_step_free_used = True
        if self.state.turn_of == c.id:
            c.acted_or_moved_this_turn = True
        self._bump()

    def mark_conjuration_opp(self, c: CombatantState) -> None:
        """Conjuration Specialist: mark the once-between-turns dash-phase cast used."""
        if not c.conjuration_opp_used:
            c.conjuration_opp_used = True
            self._bump()

    def apply_bind(
        self, caster_id: str, sustain_id: str, target: CombatantState, score: int
    ) -> None:
        """Set Bind Person score (0..12) on `target`."""
        clamped = max(0, min(12, score))
        target.bind = BindEffect(caster_id, sustain_id, clamped)
        if clamped >= 1 and self.state.turn_of == target.id:
            target.free_move_left = 0
        self._emit(ControlChanged(target.id, "bind_person", clamped, caster_id))

    def skip_recovery_paralyzed(self, c: CombatantState) -> None:
        """Paralyzed (Bind 10-12): skip end-of-turn stamina recovery."""
        self._emit(RecoverySkipped(c.id, "paralyzed"))

    def end_sustain(
        self,
        c: CombatantState,
        sustain_id: str,
        reason: str,
        *,
        to_ready: bool = False,
    ) -> None:
        """End a sustained spell. Returns held stamina to ready (at end-of-turn drop) or to
        returning stamina (`parked`, when dropped mid-turn or broken)."""
        ev = self._drop_sustain_raw(c, sustain_id, reason, to_ready=to_ready)
        if ev is not None:
            self._emit(ev)

    def damage_barrier(
        self, attacker_id: str, barrier_id: str, raw_damage: int, *, piercing: int = 0
    ) -> int:
        """Apply damage to a Force Wall barrier (0 Def, Armor 3, 24 HP, immune to crits).
        Returns HP lost."""
        barrier = self.state.barrier_by_id(barrier_id)
        if barrier is None or barrier.hp <= 0:
            return 0
        eff_armor = max(0, barrier.armor - piercing)
        hp_loss = max(0, raw_damage - eff_armor)
        if hp_loss <= 0:
            self._emit(BarrierDamaged(attacker_id, barrier_id, 0, barrier.hp))
            return 0
        barrier.hp = max(0, barrier.hp - hp_loss)
        self._emit(BarrierDamaged(attacker_id, barrier_id, hp_loss, barrier.hp))
        if barrier.hp <= 0:
            caster = self.state.get(barrier.caster_id)
            sustain_id = barrier.sustain_id
            self.state.barriers = [b for b in self.state.barriers if b.id != barrier_id]
            self._emit(BarrierDestroyed(barrier_id, caster.id))
            self.end_sustain(caster, sustain_id, "shattered", to_ready=False)
        return hp_loss

    def update_abjuration_suppression(self) -> None:
        """Abjuration Specialist: suppress/resume ally self-wards when outside INT squares."""
        if self.field is None:
            return
        for c in self.state.combatants:
            if not c.active or not c.sustained or c.pos is None:
                continue
            max_r = c.gear.attributes.INT
            for s in c.sustained:
                if not s.abjurer_ally_ward or not s.targets:
                    continue
                target = self.state.get(s.targets[0])
                in_range = (
                    target.active
                    and target.pos is not None
                    and distance(c.pos, target.pos, self.rules.grid) <= max_r
                )
                want_suppressed = not in_range
                if s.suppressed != want_suppressed:
                    s.suppressed = want_suppressed
                    self._emit(SpellSustainSuppressed(c.id, s.id, s.spell_id, want_suppressed))

    def apply_guiding_ward(self, caster_id: str, target: CombatantState) -> None:
        target.guiding_ward_turns = 2 if self.state.turn_of == target.id else 1
        self._emit(SpellBuffApplied(caster_id, "guiding_ward", target.id, "+2 Def next attack"))

    def consume_guiding_ward(self, target: CombatantState) -> None:
        if target.guiding_ward_turns > 0:
            target.guiding_ward_turns = 0
            self._bump()

    def apply_bolster_resolve(self, caster_id: str, target: CombatantState) -> None:
        new_actions = max(0, target.trackers.actions_this_turn - 2)
        target.trackers = replace(target.trackers, actions_this_turn=new_actions)
        target.bolster_resolve_turns = 2 if self.state.turn_of == target.id else 1
        self._emit(
            SpellBuffApplied(
                caster_id,
                "bolster_resolve",
                target.id,
                f"escalation -> {new_actions}, +1 Mental Def",
            )
        )

    def apply_guiding_bolt_mark(self, caster_id: str, target: CombatantState) -> None:
        target.guiding_bolt_caster = caster_id
        target.guiding_bolt_turns = 2 if self.state.turn_of == caster_id else 1
        self._emit(SpellBuffApplied(caster_id, "guiding_bolt", target.id, "-1 Def next attack"))

    def consume_guiding_bolt_mark(self, target: CombatantState) -> None:
        if target.guiding_bolt_turns > 0:
            target.guiding_bolt_turns = 0
            target.guiding_bolt_caster = None
            self._bump()

    def apply_dazzling_rebuke(
        self, caster_id: str, target: CombatantState, *, persistent: bool
    ) -> None:
        if persistent:
            target.dazzling_rebuke_turns = 2 if self.state.turn_of == target.id else 1
            detail = "-1 MD/RD until end of next turn"
        else:
            target.dazzling_rebuke_next = True
            detail = "-1 MD/RD vs next attack"
        self._emit(SpellBuffApplied(caster_id, "dazzling_rebuke", target.id, detail))

    def consume_dazzling_rebuke_next(self, target: CombatantState) -> None:
        if target.dazzling_rebuke_next:
            target.dazzling_rebuke_next = False
            self._bump()

    def apply_rebuke_no_free_move(self, caster_id: str, target: CombatantState) -> None:
        target.rebuke_no_free_move = True
        self._emit(SpellBuffApplied(caster_id, "rebuke", target.id, "no Free Movement next turn"))

    def break_holds_by_spell(self, target: CombatantState, reason: str) -> None:
        """Mental control effect (Rebuke 3+, Dazzling Rebuke 1+): end active holds & sustains."""
        for held_id in list(target.holds):
            self.end_hold(target, held_id, reason)
        if target.reach_hold > 0:
            self.end_reach_hold(target, reason)
        for s in list(target.sustained):
            self.end_sustain(target, s.id, reason, to_ready=False)

    def mark_aura_prot_used(self, target: CombatantState) -> None:
        if not target.aura_prot_used_round:
            target.aura_prot_used_round = True
            self._bump()

    def mark_spirit_guardians_hit(self, target: CombatantState, sustain_id: str) -> None:
        if sustain_id not in target.spirit_guardians_hit_turn:
            target.spirit_guardians_hit_turn.add(sustain_id)
            self._bump()

    def set_reach_hold(self, c: CombatantState, tokens: int) -> None:
        """Hold the Line (Fighter T3): hold ready stamina across your entire melee reach."""
        if tokens <= 0:
            return
        if not c.active or c.is_slowed:
            raise RulesError(f"{c.id} can't set holds right now")
        if tokens > c.stamina:
            raise Unaffordable(f"{c.id}: reach hold of {tokens}, has {c.stamina}")
        c.stamina -= tokens
        c.reach_hold += tokens
        self._emit(HoldSet(c.id, "*", tokens, c.stamina))

    def spend_reach_hold(self, c: CombatantState, tokens: int) -> None:
        """Spend held stamina from a Hold the Line reach hold."""
        if tokens <= 0:
            return
        if tokens > c.reach_hold:
            raise RulesError(f"{c.id} has {c.reach_hold} reach hold, not {tokens}")
        c.reach_hold -= tokens
        ended = c.reach_hold == 0
        self._emit(HoldSpent(c.id, "*", tokens))
        if ended:
            self._emit(HoldEnded(c.id, "*", "spent", 0))

    def end_reach_hold(self, c: CombatantState, reason: str) -> None:
        """End a Hold the Line reach hold; remaining tokens become returning stamina."""
        left = c.reach_hold
        if left <= 0:
            return
        c.reach_hold = 0
        c.parked += left
        self._emit(HoldEnded(c.id, "*", reason, left))

    def set_hold(self, c: CombatantState, target: str, tokens: int) -> None:
        """Set ready stamina aside as tokens on an enemy."""
        if tokens <= 0:
            return
        if not c.active or c.is_slowed:
            raise RulesError(f"{c.id} can't set holds right now")
        if tokens > c.stamina:
            raise Unaffordable(f"{c.id}: a hold of {tokens}, has {c.stamina}")
        c.stamina -= tokens
        c.holds[target] = c.holds.get(target, 0) + tokens
        self._emit(HoldSet(c.id, target, tokens, c.stamina))

    def spend_hold(self, c: CombatantState, target: str, tokens: int) -> None:
        """Pay part of an opportunity attack (or Poised Guard) with a hold's held stamina.
        Spending all of a hold's held stamina ends the hold (packet 0.11.6)."""
        if tokens <= 0:
            return
        have = c.holds.get(target, 0)
        if tokens > have:
            raise RulesError(f"{c.id} has {have} tokens on {target}, not {tokens}")
        c.holds[target] = have - tokens
        ended = c.holds[target] == 0
        if ended:
            del c.holds[target]
        self._emit(HoldSpent(c.id, target, tokens))
        if ended:
            self._emit(HoldEnded(c.id, target, "spent", 0))

    def end_hold(self, c: CombatantState, target: str, reason: str) -> None:
        """A hold ends (paid off, or its opportunity attack was triggered). Tokens left on
        it stay set aside until the holder's next turn."""
        left = c.holds.pop(target, 0)
        c.parked += left
        self._emit(HoldEnded(c.id, target, reason, left))

    def count_perfect_blocks(
        self, defender: CombatantState, attacker: str, round_: int, count: int
    ) -> None:
        if count:
            key = (attacker, round_)
            defender.perfect_blocks[key] = defender.perfect_blocks.get(key, 0) + count
            self._bump()

    # --- weapons -------------------------------------------------------------------

    def use_weapon(self, c: CombatantState, bow: bool = False) -> None:
        """An attack or shot uses a weapon: drawing on your turn stops being free, and no
        normal weapon can be drawn until the start of your next turn (Packet: Drawing Weapons)."""
        c.used_weapon = True
        if bow:
            c.bow_hands = True
        self._bump()

    def draw(self, c: CombatantState, loadout: str, cost: int) -> None:
        """Switch to another loadout (paid separately through spend)."""
        c.profile.loadout(loadout)  # raises if it doesn't exist
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't draw")
        old_move = c.gear.movement
        c.loadout = loadout
        c.main_thrown = False
        c.off_thrown = False
        if self.state.turn_of == c.id:
            # Squares already moved this turn count against the new loadout's Movement
            # (only Duelist makes Movement depend on the loadout).
            moved = max(0, old_move - c.free_move_left)
            c.free_move_left = max(0, c.gear.movement - moved)
        self._emit(Drew(c.id, loadout, cost))

    def throw_weapon(self, c: CombatantState, weapon: str, hand: str) -> None:
        """Packet 0.13.3: throwing a held weapon leaves that hand empty."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't throw")
        old_move = c.gear.movement
        if hand == "off":
            c.off_thrown = True
        elif hand == "main":
            if c.main_thrown:
                c.off_thrown = True
            else:
                c.main_thrown = True
        else:
            raise EngineError(f"unknown throw hand {hand!r}")
        if self.state.turn_of == c.id:
            moved = max(0, old_move - c.free_move_left)
            c.free_move_left = max(0, c.gear.movement - moved)
        self._emit(WeaponThrown(c.id, weapon, hand))

    # --- abilities -----------------------------------------------------------------

    def ability_used(self, c: CombatantState, name: str, window: str, strain: int) -> None:
        """Record an ability's use and gain its strain (its stamina is a separate spend)."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't use abilities")
        c.strain += strain
        c.trackers = replace(c.trackers, strain=c.strain)
        self._emit(AbilityUsed(c.id, name, window, c.strain))

    def record_steps(self, c: CombatantState, parts: tuple[int, ...]) -> None:
        """Attack steps paid on your turn, for refunds (the Barbarian core)."""
        c.step_costs.extend(parts)
        self._bump()

    def refund_step(self, c: CombatantState) -> int:
        """Take back the biggest unrefunded attack step paid this turn; returns its cost."""
        if not c.step_costs:
            raise RulesError(f"{c.id} has no attack step to refund")
        biggest = max(c.step_costs)
        c.step_costs.remove(biggest)
        self._bump()
        return biggest

    def reorder(self, order: tuple[str, ...]) -> None:
        self.state.order = order
        self._emit(OrderChanged(order))

    def delay(self, c: CombatantState, waiting: bool) -> None:
        """A Rogue waits to take its turn after a later one (or stops waiting)."""
        self.state.delayed = self.state.delayed | {c.id} if waiting else self.state.delayed - {c.id}
        self._bump()

    def set_skip_recovery(self, c: CombatantState, skip: bool) -> None:
        """0.12.0 Fighter core (Second Wind): mark that next end-of-turn recovery is skipped."""
        c.skip_next_recovery = skip
        self._bump()

    def skip_recovery(self, c: CombatantState, reason: str = "second_wind") -> None:
        """Consume a pending skipped end-of-turn recovery (0.12.0 Second Wind)."""
        c.skip_next_recovery = False
        self._emit(RecoverySkipped(c.id, reason))

    def mark_opportunist(self, c: CombatantState) -> None:
        """0.12.0 Rogue core (Opportunist): used between turns."""
        c.opportunist_used = True
        self._bump()

    def spend_opportunist(self, c: CombatantState, amount: int) -> None:
        """Patient Opportunist (Rogue T2): count stamina spent or held against 1 + CUN."""
        if amount > 0:
            c.opportunist_spent += amount
            self._bump()

    def spend_ready_poise(self, c: CombatantState, amount: int) -> None:
        """Ready Poise (Monk T2): count stamina held in the opening dash phase against 1 + WIL."""
        if amount > 0:
            c.ready_poise_spent += amount
            self._bump()

    def mark_cornered(self, c: CombatantState) -> None:
        """Cornered (Barbarian T3): used once this turn."""
        c.cornered_used = True
        self._bump()

    def mark_press_wound(self, c: CombatantState) -> None:
        """0.12.0 Barbarian core (Press the Wound): used this turn."""
        c.press_wound_used = True
        self._bump()

    def mark_duelist_footwork(self, c: CombatantState) -> None:
        """0.13.4 Duelist: Fencing Footwork 1-square sidestep used this turn."""
        c.duelist_footwork_used = True
        self._bump()

    def set_off_balance(self, target: CombatantState, turns: int) -> None:
        """0.13.4 Off-Balance: disable ready-stamina OAs for `turns` turn endings (1 if
        triggered in a dash phase, 2 if triggered during a turn)."""
        if turns > target.off_balance_turns:
            target.off_balance_turns = turns
            self._bump()

    def add_escalation(
        self, target: CombatantState, amount: int, *, source: str, by: str
    ) -> None:
        """0.13.5 Sand in the Eyes / Disrupting Strike: increase target's escalation."""
        if amount <= 0 or not target.active:
            return
        target.trackers = replace(
            target.trackers, actions_this_turn=target.trackers.actions_this_turn + amount
        )
        if source == "sand_in_the_eyes":
            target.sand_in_the_eyes_hit = True
        self._emit(
            EscalationAdded(target.id, amount, source, by, target.trackers.actions_this_turn)
        )

    def waive_closing_charge(self, c: CombatantState) -> None:
        """0.13.5 Closing Charge (Barbarian T2): waive escalation from the first on-turn dash
        ending within melee reach of an enemy."""
        c.closing_charge_used = True
        if c.trackers.actions_this_turn > 0:
            c.trackers = replace(
                c.trackers, actions_this_turn=c.trackers.actions_this_turn - 1
            )
        self._emit(AbilityUsed(c.id, "closing_charge", "turn", c.strain))

    def mark_measured_tempo(self, c: CombatantState) -> None:
        """0.13.5 Measured Tempo (Fighter T3): mark turn's first Duelist melee step waived."""
        c.measured_tempo_used = True
        self._emit(AbilityUsed(c.id, "measured_tempo", "turn", c.strain))

    def record_circled(
        self, c: CombatantState, enemies: Iterable[str], *, on_turn: bool
    ) -> None:
        """0.13.5 Circle the Guard (Rogue T3): record enemies circled during movement."""
        ids = tuple(enemies)
        if not ids:
            return
        if on_turn:
            c.circled_enemies_turn.update(ids)
        else:
            c.circled_enemies_opp.update(ids)
        self._bump()

    def mark_circle_guard(self, c: CombatantState, *, on_turn: bool) -> None:
        """0.13.5 Circle the Guard (Rogue T3): consume escalation freeze for turn / activation."""
        if on_turn:
            c.circle_guard_turn_used = True
        else:
            c.circle_guard_opp_used = True
        self._emit(
            AbilityUsed(c.id, "circle_the_guard", "turn" if on_turn else "off_turn", c.strain)
        )

    def mark_merciless_end_turn(self, c: CombatantState) -> None:
        """0.13.5 Merciless (Rogue/Barbarian T3): end turn immediately after follow-up OA."""
        c.merciless_ended_turn = True
        self._emit(AbilityUsed(c.id, "merciless", "turn", c.strain))

    def cancel_free_movement(self, c: CombatantState) -> None:
        """0.13.5 Lock Down (Fighter T3): end mover's remaining on-turn free movement."""
        if c.free_move_left > 0:
            c.free_move_left = 0
            self._bump()

    def shift_hold(
        self, c: CombatantState, source: str, transfers: Mapping[str, int]
    ) -> None:
        """0.13.5 Fluid Reserve (Monk T3): spend 1 held stamina from an enemy hold to move any
        amount of its remaining stamina onto one or more other visible enemies."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't use Fluid Reserve")
        have = c.holds.get(source, 0)
        moved = sum(transfers.values())
        if moved <= 0 or have < 1 + moved:
            raise RulesError(f"{c.id} has {have} held on {source}, cannot spend 1 + move {moved}")
        self.spend_hold(c, source, 1)
        left = c.holds.get(source, 0) - moved
        if left > 0:
            c.holds[source] = left
        else:
            c.holds.pop(source, None)
            self._emit(HoldEnded(c.id, source, "shifted", 0))
        ordered: list[tuple[str, int]] = []
        for tid, n in transfers.items():
            if n <= 0:
                continue
            c.holds[tid] = c.holds.get(tid, 0) + n
            ordered.append((tid, n))
        self._emit(HoldShifted(c.id, source, tuple(ordered)))
        self._emit(AbilityUsed(c.id, "fluid_reserve", "off_turn", c.strain))

    def relocate_out_of_ally(self, c: CombatantState, cell: Cell) -> None:
        """If stopped by Lock Down while passing through an ally's square, return to `cell`."""
        if c.pos is not None and c.pos != cell:
            c.pos = cell
            self._bump()

    # --- control effects (stub) ------------------------------------------------------

    def advance_control(self, target: CombatantState, effect: str, amount: int, by: str) -> None:
        """A control effect gains progress on target (Packet: Conditions and Control Effects:
        progressive and resistible with stamina). What the progress does is Phase 7's."""
        if amount < 0:
            raise EngineError("advance by a positive amount; resist_control pushes back")
        target.control[effect] = target.control.get(effect, 0) + amount
        self._emit(ControlChanged(target.id, effect, target.control[effect], by))

    def resist_control(self, c: CombatantState, effect: str, stamina: int) -> None:
        """Push a control effect back 1 per stamina spent (paid through spend separately)."""
        now = c.control.get(effect, 0)
        if stamina > now:
            raise RulesError(f"{c.id} can push {effect} back {now} at most")
        c.control[effect] = now - stamina
        if c.control[effect] == 0:
            del c.control[effect]
        self._emit(ControlChanged(c.id, effect, c.control.get(effect, 0), c.id))

    # --- scenario objectives (O1) -----------------------------------------------------

    def objective_reached(self, oid: str, who: str) -> None:
        """A creature counts toward a reach or escape objective, once."""
        o = self.state.objectives[oid]
        if o.status != OBJECTIVE_OPEN:
            raise EngineError(f"objective {oid} is already {o.status}")
        if who in o.reached:
            raise EngineError(f"{who} already counts toward {oid}")
        o.reached = o.reached | {who}
        o.progress = len(o.reached)
        self._emit(ObjectiveReached(oid, who, o.progress, self.state.round))

    def objective_scored(self, oid: str, controlled: bool) -> None:
        """A hold objective at the end of a round: a round of control adds to the total and
        the streak; a round without resets the streak."""
        o = self.state.objectives[oid]
        if o.status != OBJECTIVE_OPEN:
            raise EngineError(f"objective {oid} is already {o.status}")
        o.progress += int(controlled)
        o.streak = o.streak + 1 if controlled else 0
        self._emit(ObjectiveProgress(oid, controlled, o.progress, o.streak, self.state.round))

    def resolve_objective(self, oid: str, done: bool, team: str) -> None:
        o = self.state.objectives[oid]
        if o.status != OBJECTIVE_OPEN:
            raise EngineError(f"objective {oid} is already {o.status}")
        o.status = OBJECTIVE_DONE if done else OBJECTIVE_FAILED
        self._emit(ObjectiveResolved(oid, o.status, team, self.state.round))

    # --- leaving the fight ---------------------------------------------------------

    def surrender(self, c: CombatantState) -> None:
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't surrender")
        c.out = "surrendered"
        self._emit(Surrendered(c.id))

    def flee(self, c: CombatantState) -> None:
        """Leave the map from an exit square."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't flee")
        if self.field is None or c.pos is None or not self.field.is_exit(c.pos):
            raise RulesError(f"{c.id} isn't on an exit square")
        frm = c.pos
        c.out = "fled"
        c.pos = None
        self._emit(Fled(c.id, frm))

    # --- positions -----------------------------------------------------------------

    def place(self, c: CombatantState, cell: Cell) -> None:
        """Put a creature on the map as the battle starts."""
        if self.field is None:
            raise EngineError("the all-adjacent arena has no squares")
        if not self.field.walkable(cell):
            raise RulesError(f"{c.id} can't start on {cell}: {self.field.terrain(cell).name}")
        if self.state.at(cell):
            raise RulesError(f"{c.id} can't start on {cell}: occupied")
        c.pos = cell
        self._emit(Placed(c.id, cell))

    def _body(self, o: CombatantState) -> Body:
        assert o.pos is not None
        return Body(o.id, o.team, o.pos, (), o.active)

    def set_prone(self, c: CombatantState, prone: bool) -> None:
        """Packet 0.13.0: drop prone or stand up (movement payment handled separately)."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't change prone state")
        if c.prone == prone:
            return
        c.prone = prone
        self._emit(ProneChanged(c.id, prone))

    def spend_stand_up(self, c: CombatantState, squares: int) -> None:
        """Packet 0.13.0: spend on-turn movement squares (free first, then banked) to stand up."""
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't stand up")
        if not c.prone:
            raise RulesError(f"{c.id} isn't prone")
        if c.free_move_left + c.banked < squares:
            raise RulesError(f"{c.id} needs {squares} movement squares to stand up")
        take_free = min(squares, c.free_move_left)
        c.free_move_left -= take_free
        c.banked -= squares - take_free
        self._note_duelist_extra(c, take_free)
        c.prone = False
        if self.state.turn_of == c.id:
            c.acted_or_moved_this_turn = True
        self._emit(ProneChanged(c.id, False))

    def move_to(self, c: CombatantState, cell: Cell, how: str, squares: int = 1) -> None:
        """One square (consuming `squares` movement squares: 1 standing, 2 crawling while prone).
        Free and bought squares are used here, so a move can never take squares it hasn't got.
        Paying for purchases is a separate spend (Pricing quotes it)."""
        if self.field is None or c.pos is None:
            raise EngineError("the all-adjacent arena has no squares")
        if not c.active:
            raise RulesError(f"{c.id} is {c.status.value} and can't move")
        if not step_allowed(
            self.field, c.pos, cell, self.rules.grid.corner_mode(), self.state.barrier_cells()
        ):
            raise RulesError(f"{c.id} can't step from {c.pos} to {cell}")
        if cell in self.state.barrier_cells():
            raise RulesError(f"{c.id} can't enter barrier square {cell}")
        for o in self.state.at(cell):
            if o is not c and not can_pass(self.rules.grid, c.team, self._body(o)):
                raise RulesError(f"{c.id} can't move through {o.id} at {cell}")
        if how == "free":
            if (squares == 1 and c.free_move_left <= 0) or c.free_move_left + c.banked < squares:
                raise RulesError(f"{c.id} has no free movement left")
            take_free = min(squares, c.free_move_left)
            c.free_move_left -= take_free
            c.banked -= squares - take_free
            self._note_duelist_extra(c, take_free)
        elif how == "extra":
            if c.banked < squares:
                raise RulesError(f"{c.id} has no bought squares left")
            c.banked -= squares
        elif how != "off_turn":
            raise EngineError(f"unknown movement kind {how!r}")
        frm = c.pos
        c.pos = cell
        self.state.moving = c.id
        if self.state.turn_of == c.id:
            c.acted_or_moved_this_turn = True
        self._emit(Moved(c.id, frm, cell, how))
        self.update_abjuration_suppression()

    def _note_duelist_extra(self, c: CombatantState, take_free: int) -> None:
        """Duelist (Packet 0.13.4): spending the last free Movement square while Duelist is
        active uses its extra square, closing the free-draw window for the rest of the turn."""
        if (
            take_free > 0
            and c.free_move_left == 0
            and c.gear.duelist_active
            and self.state.turn_of == c.id
        ):
            c.duelist_extra_used = True

    def bank(self, c: CombatantState, squares: int) -> None:
        """Squares an on-turn purchase bought, usable for the rest of the turn."""
        c.banked += squares
        self._bump()

    def end_move(self, c: CombatantState, stopped: bool = False) -> None:
        """A move may pass through an ally's square but never end in a square occupied by a
        blocking creature (under grid.bodies='open', downed creatures don't block squares). A move
        stopped early (the mover downed, or the fight over) ends where it is, even if that is
        an ally's square: a downed body can lie under an ally's feet."""
        self.state.moving = None
        if not stopped and c.pos is not None:
            blockers = [
                o.id
                for o in self.state.at(c.pos)
                if o is not c and (o.active or self.rules.grid.bodies_block_stop())
            ]
            if blockers:
                raise RulesError(f"{c.id} can't end its move on {blockers[0]}'s square {c.pos}")
        self._bump()

    def force_move(
        self, target: CombatantState, dest: Cell, by: str, *, allow_closer: bool = False
    ) -> None:
        """Forced Movement (packet 0.11.6): move target 1 adjacent unblocked square, respecting
        wall corners and barriers (and not closer to mover unless `allow_closer=True`, e.g.
        Compel Step / radial Shatterburst). Doesn't use Movement, provoke OAs, or trigger holds."""
        if self.field is None or target.pos is None:
            raise EngineError("the all-adjacent arena has no squares")
        if not step_allowed(
            self.field, target.pos, dest, self.rules.grid.corner_mode(), self.state.barrier_cells()
        ):
            raise RulesError(f"{target.id} can't be forced from {target.pos} to {dest}")
        if dest in self.state.barrier_cells():
            raise RulesError(f"{target.id} can't be forced into barrier square {dest}")
        if any(o.active or self.rules.grid.bodies_block_stop() for o in self.state.at(dest)):
            raise RulesError(f"{target.id} can't be forced into occupied square {dest}")
        mover = self.state.get(by)
        if not allow_closer and mover.pos is not None:
            before = distance(mover.pos, target.pos, self.rules.grid)
            after = distance(mover.pos, dest, self.rules.grid)
            if after < before:
                raise RulesError(
                    f"forced movement to {dest} is closer to {by} ({after} < {before})"
                )
        frm = target.pos
        target.pos = dest
        self._emit(ForcedMoved(target.id, frm, dest, by))
        self.update_abjuration_suppression()

    def set_round(self, round_: int) -> None:
        self.state.round = round_
        self.state.acted = frozenset()
        self.state.delayed = frozenset()
        for c in self.state.combatants:
            c.aura_prot_used_round = False
        self._bump()

    def set_order(self, order: tuple[str, ...]) -> None:
        self.state.order = order
        self._bump()

    # --- bookkeeping -----------------------------------------------------------------

    def emit(self, event: Event) -> None:
        """Record an event that changes no state (declarations, rolls, outcomes)."""
        self.log.append(event)
        for listen in self.listeners:
            listen(event)

    def _emit(self, event: Event) -> None:
        self.emit(event)
        self._bump()

    def _bump(self) -> None:
        self.state.version += 1
        if self.check:
            self.validate()

    def validate(self) -> None:
        for c in self.state.combatants:
            top = self.max_stamina(c)
            if not 0 <= c.stamina <= top:
                raise EngineError(f"{c.id}: stamina {c.stamina} outside 0..{top}")
            if c.active and c.stamina + c.set_aside > top:
                raise EngineError(f"{c.id}: stamina {c.stamina} + {c.set_aside} set aside > {top}")
            if c.parked < 0 or c.reach_hold < 0 or any(n <= 0 for n in c.holds.values()):
                raise EngineError(
                    f"{c.id}: bad holds {c.holds} / reach {c.reach_hold} / {c.parked}"
                )
            if c.debt < 0:
                raise EngineError(f"{c.id}: debt {c.debt} below 0")
            if self.rules.dying.uses_shock() and c.dying.in_shock and c.dying.shock <= 0:
                raise EngineError(f"{c.id}: in System Shock with {c.dying.shock} Shock")
            if not self.rules.dying.uses_shock() and c.dying.in_shock and c.dying.hp >= 0:
                raise EngineError(f"{c.id}: dying at non-negative HP {c.dying.hp}")
        for oid, o in self.state.objectives.items():
            if o.status not in (OBJECTIVE_OPEN, OBJECTIVE_DONE, OBJECTIVE_FAILED):
                raise EngineError(f"objective {oid}: unknown status {o.status!r}")
            if not 0 <= o.streak <= o.progress or o.progress < len(o.reached):
                raise EngineError(f"objective {oid}: progress {o.progress}, streak {o.streak}")
        if self.field is not None:
            seen: dict[Cell, str] = {}
            for c in self.state.combatants:
                if c.pos is None:
                    continue
                if not self.field.walkable(c.pos):
                    raise EngineError(f"{c.id} stands on {self.field.terrain(c.pos).name}")
                if not c.active:
                    continue
                if c.pos in seen and self.state.moving not in (c.id, seen[c.pos]):
                    raise EngineError(f"{c.id} and {seen[c.pos]} share {c.pos}")
                seen[c.pos] = c.id
