"""Opportunity attacks (Packet: Making Opportunity Attacks).

An opportunity attack is a normal melee attack whose steps go on the attacker's off-turn
escalation instead of its on-turn surcharge, and whose whole cost must fit its cap, if it
has one. After the steps are paid it runs the same steps as any melee attack: roll,
reactions, blocks, armor and crits, injury.

The cap was 1 + odd FIN in v0.9 (opportunity.cap_rule picks F9's weapon-based cap); from
0.9.1 there is none, and the off-turn escalation is the only limit (cap_rule = none). Under
the packet's optional per-square rule (opportunity.per_square_cap) the cap is pooled for one
move: each square the mover leaves within your reach without paying you off adds a cap's
worth, and an OA can spend what has built up minus what you already spent on that mover
during the move.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from stamina_engine.abilities.candidates_tree import effective_hold_on, spend_effective_hold
from stamina_engine.agents.decisions import OAOption, TakeOA
from stamina_engine.core.errors import Unaffordable
from stamina_engine.engine.battle import Battle
from stamina_engine.engine.events import (
    OpportunityDeclared,
    OpportunityDeclined,
    OpportunityUnavailable,
)
from stamina_engine.engine.procedures.melee import (
    apply_disrupting_strike,
    armor_and_crits,
    declare_blocks,
    heavy_impact_pierce,
    lose_hp,
    offer_bind_the_blade,
    offer_interpose_and_intercept,
    offer_shield_wall,
    offer_shove,
    reactions,
    roll,
)
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import reach_cells
from stamina_engine.grid.threat import melee_weapons
from stamina_engine.model.derive import WeaponProfile
from stamina_engine.model.state import CombatantState
from stamina_engine.rules.pricing import Quote

cites = (
    "Packet: Making Opportunity Attacks",
    "Packet: Holds",
    "Packet: Unarmed Strikes",
    "Packet: Actions and Escalation",
    "Packet: Attack Procedure",
    "Ledger MV-4",
    "Ledger MV-5",
    "Review F9",
)


@dataclass(frozen=True)
class OAResult:
    """Outcome summary of an opportunity_attack call."""

    acted: bool = False
    locked_down: bool = False
    injury: int = 0


@dataclass
class OAContext:
    """Per-move bookkeeping for the per-square cap. Local to one move, so not battle state."""

    accrued: dict[str, int] = field(default_factory=dict)
    spent: dict[str, int] = field(default_factory=dict)

    def left_within(self, enemy: str, cap: int | None, paid: bool) -> None:
        if not paid and cap is not None:
            self.accrued[enemy] = self.accrued.get(enemy, 0) + cap

    def available(self, enemy: str, cap: int | None, per_square: bool) -> int | None:
        if not per_square or cap is None:  # the per-square rule needs a cap (config check)
            return cap
        return self.accrued.get(enemy, 0) - self.spent.get(enemy, 0)

    def spend(self, enemy: str, amount: int) -> None:
        self.spent[enemy] = self.spent.get(enemy, 0) + amount


def _weapons(attacker: CombatantState) -> list[tuple[str, WeaponProfile]]:
    gear = attacker.gear
    out = []
    for slot, w in (
        ("main", gear.weapon),
        ("off_hand", gear.off_hand_weapon),
        ("unarmed", gear.unarmed),
    ):
        if w is not None and w in melee_weapons(gear):
            out.append((slot, w))
    return out


def _reaching(b: Battle, attacker: CombatantState, square: Cell) -> list[tuple[str, WeaponProfile]]:
    if b.field is None:
        return _weapons(attacker)  # all-adjacent: everyone is in reach (only Riposte gets here)
    if attacker.pos is None:
        return []
    return [
        (slot, w)
        for slot, w in _weapons(attacker)
        if square in reach_cells(b.field, attacker.pos, w.reach, b.rules.grid)
    ]


def _held_only(b: Battle, attacker: CombatantState, slot: str) -> bool:
    """Packet 0.12.4 (Unarmed Strikes): an unarmed OA is paid entirely from held stamina,
    unless Martial Artist or Brawler frees both-hands-free unarmed OAs.
    Packet 0.13.4 (Off-Balance): an off-balance creature can only spend held stamina on OAs."""
    if attacker.off_balance_turns > 0:
        return True
    if slot == "unarmed" and attacker.gear.unarmed_oa_free:
        return False
    return slot == "unarmed" and b.rules.defenses.unarmed_oa_needs_hold()


def _slot_cap(
    b: Battle, attacker: CombatantState, slot: str, fin: int, w: WeaponProfile
) -> int | None:
    """The cap for one weapon slot before held stamina: 0 for a held-only unarmed OA,
    1 + FIN for Martial Artist unarmed OAs."""
    if _held_only(b, attacker, slot):
        return 0
    if slot == "unarmed" and attacker.gear.unarmed_oa_cap is not None:
        return attacker.gear.unarmed_oa_cap
    return b.pricing.oa_cap(fin, w.base)


def reach_cap(b: Battle, attacker: CombatantState, square: Cell) -> int | None:
    """The attacker's cap for one OA on a mover leaving `square`: the best of its weapons
    that reach it (the weapon matters only under F9's weapon-based cap)."""
    fin = attacker.gear.attributes.FIN
    if b.rules.opportunity.cap(fin) is None:
        return None
    caps = [_slot_cap(b, attacker, slot, fin, w) for slot, w in _reaching(b, attacker, square)]
    return max((c for c in caps if c is not None), default=0)


def _largest(caps: Iterable[int | None]) -> int | None:
    """The biggest cap among the weapons, or None if they have none."""
    values = list(caps)
    return None if None in values else max(c for c in values if c is not None)


def can_make_oa(
    b: Battle, attacker: CombatantState, target: CombatantState, square: Cell, oa: OAContext
) -> bool:
    """Can attacker make at least 1 step of an OA on square? Under public stamina, checks
    both cap and stamina; under hidden stamina, checks cap only (so avoidance never leaks
    hidden stamina)."""
    if not attacker.active or attacker.no_oa_until_phase_end or attacker.is_paralyzed:
        return False
    per_square = b.rules.opportunity.per_square()
    fin = attacker.gear.attributes.FIN
    tokens = (
        effective_hold_on(b, attacker, target, in_reach=True)
        if b.rules.opportunity.holds_on()
        else 0
    )
    oa_extra = (
        (b.rules.movement.prone_stamina_extra() if attacker.prone else 0)
        + attacker.bind_action_extra
    )
    public = b.rules.information.stamina_visibility() == "public"
    stam = attacker.stamina if public else None
    for slot, w in _reaching(b, attacker, square):
        held_only = _held_only(b, attacker, slot)
        cap = (
            0
            if held_only
            else oa.available(attacker.id, _slot_cap(b, attacker, slot, fin, w), per_square)
        )
        try:
            b.pricing.opportunity_attack(
                w.base,
                1,
                attacker.trackers,
                cap,
                stamina=0 if held_only else stam,
                tokens=tokens,
                extra=oa_extra,
            )
            return True
        except Unaffordable:
            continue
    return False


def _unable_reason(
    b: Battle, attacker: CombatantState, target: CombatantState, square: Cell, oa: OAContext
) -> str:
    """Why `attacker` has no legal 1-step OA against `target` at `square`."""
    reaching = _reaching(b, attacker, square)
    if not reaching:
        return "no_weapon"
    per_square = b.rules.opportunity.per_square()
    fin = attacker.gear.attributes.FIN
    tokens = (
        effective_hold_on(b, attacker, target, in_reach=True)
        if b.rules.opportunity.holds_on()
        else 0
    )
    oa_extra = (
        (b.rules.movement.prone_stamina_extra() if attacker.prone else 0)
        + attacker.bind_action_extra
    )
    if tokens == 0 and attacker.off_balance_turns > 0:
        return "off_balance"
    if tokens == 0 and all(_held_only(b, attacker, slot) for slot, _w in reaching):
        return "needs_hold"
    for slot, w in reaching:
        held_only = _held_only(b, attacker, slot)
        cap = (
            0
            if held_only
            else oa.available(attacker.id, _slot_cap(b, attacker, slot, fin, w), per_square)
        )
        try:
            b.pricing.opportunity_attack(
                w.base,
                1,
                attacker.trackers,
                cap,
                stamina=0 if held_only else None,
                tokens=tokens,
                extra=oa_extra,
            )
            public = b.rules.information.stamina_visibility() == "public"
            return "no_stamina" if public else "unavailable"
        except Unaffordable:
            continue
    return "cap_too_low"


def opportunity_attack(
    b: Battle,
    attacker: CombatantState,
    target: CombatantState,
    square: Cell,
    oa: OAContext,
    *,
    is_movement: bool = False,
) -> OAResult:
    if not attacker.active:
        return OAResult()
    if attacker.is_paralyzed:
        b.ops.emit(OpportunityUnavailable(attacker.id, target.id, square, "paralyzed"))
        return OAResult()
    if attacker.no_oa_until_phase_end:
        b.ops.emit(
            OpportunityUnavailable(attacker.id, target.id, square, "no_oa_after_intercept")
        )
        return OAResult()
    per_square = b.rules.opportunity.per_square()
    fin = attacker.gear.attributes.FIN
    # Hold rule: tokens on target (or reach_hold) add to cap (held-first <=0.13.2, choice 0.13.3+).
    tokens = (
        effective_hold_on(b, attacker, target, in_reach=True)
        if b.rules.opportunity.holds_on()
        else 0
    )
    was_held = tokens > 0
    oa_extra = (
        (b.rules.movement.prone_stamina_extra() if attacker.prone else 0)
        + attacker.bind_action_extra
    )
    options = []
    caps = {}
    for slot, w in _reaching(b, attacker, square):
        held_only = _held_only(b, attacker, slot)
        cap = (
            0
            if held_only
            else oa.available(attacker.id, _slot_cap(b, attacker, slot, fin, w), per_square)
        )
        quotes = []
        k = 1
        while True:
            try:
                quote = b.pricing.opportunity_attack(
                    w.base,
                    k,
                    attacker.trackers,
                    cap,
                    stamina=0 if held_only else attacker.stamina,
                    tokens=tokens,
                    extra=oa_extra,
                )
            except Unaffordable:
                break
            quotes.append(quote)
            k += 1
        if quotes:
            options.append(
                OAOption(slot, w.name, tuple(quotes), ready_cap=cap, held_only=held_only)
            )
            caps[slot] = cap
    if not options:
        b.ops.emit(
            OpportunityUnavailable(
                attacker.id, target.id, square, _unable_reason(b, attacker, target, square, oa)
            )
        )
        return OAResult()  # nothing fits the cap and stamina: no request (Assumptions register)
    with b.context.frame(f"OA {attacker.id}->{target.id}"):
        request = TakeOA(
            attacker.id,
            b.observe(attacker.id),
            b.context.path(),
            target.id,
            square,
            _largest(caps.values()),
            tuple(options),
            tokens,
            allow_hold_choice=b.rules.opportunity.allows_hold_spend_choice(),
            ready_stamina=attacker.stamina,
        )
        answer = b.broker.take_oa(request)
        if answer.steps == 0:
            b.ops.emit(OpportunityDeclined(attacker.id, target.id, square))
            return OAResult()
        option = next(o for o in options if o.weapon == answer.weapon)
        weapon = dict(_reaching(b, attacker, square))[answer.weapon]
        quote = option.quotes[answer.steps - 1]
        b.ops.emit(OpportunityDeclared(attacker.id, target.id, answer.weapon, answer.steps))
        used = min(tokens, quote.total) if answer.use_held is None else answer.use_held
        if used:
            spend_effective_hold(b, attacker, target.id, used)
            if quote.total > used:
                b.ops.spend(attacker, Quote((quote.total - used,), quote.track), "opportunity")
        else:
            b.ops.spend(attacker, quote, "opportunity")
        oa.spend(attacker.id, quote.total - used)
        hi_pierce = heavy_impact_pierce(attacker, weapon, answer.steps, is_oa=True)
        attack = roll(b, attacker, weapon, answer.steps)
        from dataclasses import replace as _replace

        from stamina_engine.engine.procedures.magic import offer_arcane_shield
        from stamina_engine.spells.effects import (
            aura_damage_reduction,
            bless_damage_bonus,
            effective_armor,
            effective_defense_bonuses,
        )

        bless_dmg = bless_damage_bonus(b.state, attacker)
        if bless_dmg:
            attack = _replace(attack, penalty=attack.penalty - bless_dmg)
        reactions(b, attacker, target, attack, weapon, allow_withdrawal=False)
        interpose_bonus = offer_interpose_and_intercept(
            b, attacker, target, attack, use_melee=True
        )
        bind_bonus = offer_bind_the_blade(b, attacker, target, attack)
        sw_attack = offer_shield_wall(b, attacker, target, attack, use_melee=True)
        arcane_bonus = offer_arcane_shield(b, attacker, target, sw_attack, use_melee=True)
        aura_red = aura_damage_reduction(b.state, b.field, b.rules.grid, target)
        if aura_red > 0 and sw_attack.total > 0:
            b.ops.mark_aura_prot_used(target)
            sw_attack = _replace(sw_attack, penalty=sw_attack.penalty + aura_red)
        md_spell, _, _ = effective_defense_bonuses(b.state, b.field, b.rules.grid, target)
        defense = max(
            0,
            target.gear.melee_defense + interpose_bonus + bind_bonus + arcane_bonus + md_spell,
        )
        faced = max(0, effective_armor(b.state, target) - weapon.piercing - hi_pierce)
        blocks = declare_blocks(
            b, attacker, target, sw_attack, defense=defense, armor=faced
        )
        if (
            blocks.grazing > 0
            and "off_balance" in attacker.profile.abilities
            and target.team != attacker.team
        ):
            turns = 1 if b.state.turn_of is None else 2
            b.ops.set_off_balance(target, turns)
            b.ops.ability_used(attacker, "off_balance", "opportunity", 0)
        outcome = armor_and_crits(
            b,
            attacker,
            target,
            sw_attack,
            blocks,
            defense=defense,
            pierce=weapon.piercing + hi_pierce,
        )
        b.ops.consume_guiding_ward(target)
        b.ops.consume_guiding_bolt_mark(target)
        b.ops.consume_dazzling_rebuke_next(target)
        lose_hp(b, target, outcome)
        apply_disrupting_strike(b, attacker, target, outcome.injury, "opportunity")
        locked_down = (
            is_movement
            and was_held
            and outcome.injury >= 1
            and "lock_down" in attacker.profile.abilities
        )
        if locked_down:
            b.ops.ability_used(attacker, "lock_down", "opportunity", 0)
        if b.outcome is None and outcome.injury >= 1:
            offer_shove(b, attacker, [target])
        return OAResult(acted=True, locked_down=locked_down, injury=outcome.injury)
