"""Pricing: every stamina cost in one place. Agents quote with it; the engine charges with it.

Quotes are pure: they read the RuleSet and a Trackers snapshot and never change state. A
Quote says what it costs and how far it moves the on-turn or off-turn track.
"""

from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from stamina_engine.core.errors import Unaffordable
from stamina_engine.rules.ruleset import RuleSet

if TYPE_CHECKING:
    from stamina_engine.model.derive import LoadoutProfile

cites = (
    "Packet: Actions and Escalation",
    "Packet: Melee Attacks",
    "Packet: Aim",
    "Packet: Ranged Attacks",
    "Packet: Free Movement",
    "Packet: Dash",
    "Packet: Avoiding Opportunity Attacks",
    "Packet: Making Opportunity Attacks",
    "Packet: Blocking",
    "Packet: Armor",
    "Packet: Drawing Weapons",
    "Packet: Not in This Version",
    "Packet: Stamina Costs",
    "Packet: Magic",
    "Packet: Spells",
    "Ledger CB-2",
    "Ledger CB-3",
    "Ledger CB-4",
    "Ledger RG-2",
    "Ledger MV-1",
    "Ledger MV-2",
    "Ledger MV-3",
    "Ledger MV-4",
    "Ledger MV-5",
    "Ledger EQ-1",
    "Ledger EQ-3",
    "Ledger CR-5",
    "Review F9",
    "Review F10",
    "Review F14",
)


class Track(Enum):
    NONE = "none"
    ON_TURN = "on_turn"  # the on-turn surcharge (actions)
    OFF_TURN = "off_turn"  # the off-turn escalation track
    EXTRA_MOVE = "extra_move"  # extra on-turn movement bought this turn (never escalates)


@dataclass(frozen=True)
class Trackers:
    """The counters costs depend on. The turn engine (M1) keeps these in CombatantState."""

    actions_this_turn: int = 0
    off_turn_costs: int = 0
    strain: int = 0
    extra_purchases: int = 0  # extra on-turn movement purchases this turn (F10's cap variant)


@dataclass(frozen=True)
class Quote:
    parts: tuple[int, ...]
    track: Track = Track.NONE
    free_parts: int = 0  # leading parts that don't advance the track (a shot's base cost)

    @property
    def total(self) -> int:
        return sum(self.parts)

    @property
    def advances(self) -> int:
        """How many actions (or off-turn costs) this adds to its track."""
        return len(self.parts) - self.free_parts if self.track is not Track.NONE else 0

    def after(self, trackers: Trackers) -> Trackers:
        """The trackers once this has been paid."""
        n = self.advances
        if self.track is Track.ON_TURN:
            return replace(trackers, actions_this_turn=trackers.actions_this_turn + n)
        if self.track is Track.OFF_TURN:
            return replace(trackers, off_turn_costs=trackers.off_turn_costs + n)
        if self.track is Track.EXTRA_MOVE:
            return replace(trackers, extra_purchases=trackers.extra_purchases + n)
        return trackers


@dataclass(frozen=True)
class MoveQuote:
    """What moving some squares costs: free squares first, then squares already bought this
    turn, then new purchases (each with its own quote, in order)."""

    squares: int
    free: int
    banked: int
    purchases: tuple[Quote, ...]
    bought: tuple[int, ...]  # squares each purchase gives

    @property
    def total(self) -> int:
        return sum(q.total for q in self.purchases)

    @property
    def leftover(self) -> int:
        """Bought squares this move doesn't use."""
        return sum(self.bought) - (self.squares - self.free - self.banked)

    def after(self, trackers: Trackers) -> Trackers:
        for q in self.purchases:
            trackers = q.after(trackers)
        return trackers


FRESH = Trackers()  # start of turn, nothing spent off-turn, no strain


def _ensure(quote: Quote, stamina: int | None) -> Quote:
    if stamina is not None and quote.total > stamina:
        raise Unaffordable(f"costs {quote.total}, {stamina} stamina available")
    return quote


def sustain_surcharge_for_count(count: int, step: int) -> int:
    """Cumulative held stamina surcharge for `count` simultaneous sustained spells
    (`step * count * (count - 1) // 2`: +0 / +0 / +2 / +6 / +12 for step = 2)."""
    if count <= 1 or step <= 0:
        return 0
    return step * count * (count - 1) // 2


class Pricing:
    def __init__(self, rules: RuleSet) -> None:
        self.rules = rules

    # --- on-turn actions -------------------------------------------------------------

    def melee_step(self, base: int, prior_actions: int, light: bool = False) -> int:
        """Weapon base + the on-turn surcharge (less light weapons' discount, a variant)."""
        s = self.rules.surcharge
        extra = s.surcharge(prior_actions)
        if light:
            extra = max(0, extra - s.light_discount())
        return base + extra

    def melee_attack(
        self,
        base: int,
        steps: int,
        trackers: Trackers = FRESH,
        stamina: int | None = None,
        light: bool = False,
        extra: int = 0,
        freeze_first_step: bool = False,
    ) -> Quote:
        """k attack steps, declared and paid together. Raises if stamina is given and short.
        extra is added to every step (Heavy Swing's +1). freeze_first_step (Many Hands): step 1
        pays current escalation without raising escalation for later steps."""
        prior = trackers.actions_this_turn
        if freeze_first_step and steps >= 1:
            parts = tuple(
                self.melee_step(base, prior + max(0, i - 1), light) + extra for i in range(steps)
            )
            return _ensure(Quote(parts, Track.ON_TURN, free_parts=1), stamina)
        parts = tuple(self.melee_step(base, prior + i, light) + extra for i in range(steps))
        return _ensure(Quote(parts, Track.ON_TURN), stamina)

    def max_steps(
        self,
        base: int,
        stamina: int,
        trackers: Trackers = FRESH,
        light: bool = False,
        extra: int = 0,
        freeze_first_step: bool = False,
    ) -> int:
        k = 0
        while (
            self.melee_attack(
                base,
                k + 1,
                trackers,
                light=light,
                extra=extra,
                freeze_first_step=freeze_first_step,
            ).total
            <= stamina
        ):
            k += 1
        return k

    def sand_in_the_eyes(
        self, trackers: Trackers = FRESH, stamina: int | None = None, extra: int = 0
    ) -> Quote:
        """Sand in the Eyes (Rogue T1, Packet 0.13.5): base-1 action + escalation + armor."""
        cost = 1 + extra + self.rules.surcharge.surcharge(trackers.actions_this_turn)
        return _ensure(Quote((cost,), Track.ON_TURN), stamina)

    def shield_wall_blocks(self, count: int, extra: int = 0) -> Quote:
        """Shield Wall (Fighter T3, Packet 0.13.5): 1 then 2 held stamina for 1 or 2 perfect
        blocks on an ally's behalf (non-action, escalating like normal perfect blocks)."""
        parts = tuple(
            self.perfect_block(i, ranged=False, flat=False, extra=extra)
            for i in range(1, count + 1)
        )
        return Quote(parts, Track.NONE)

    def help_dying(
        self, trackers: Trackers = FRESH, stamina: int | None = None, extra: int = 0
    ) -> Quote:
        """Helping the Dying (packet 0.11.2): an action with base cost 5 + escalation."""
        cost = (
            self.rules.dying.help_cost_base()
            + extra
            + self.rules.surcharge.surcharge(trackers.actions_this_turn)
        )
        return _ensure(Quote((cost,), Track.ON_TURN), stamina)

    def spell_cast(
        self,
        actions: int,
        base_per_action: int,
        trackers: Trackers = FRESH,
        stamina: int | None = None,
        *,
        armor_shortfall: int = 0,
        armor_spell_tax: int = 0,
        sustain: int = 0,
        advance_escalation: bool = True,
        waived_escalation: int = 0,
        aims: int = 0,
    ) -> Quote:
        """Spell casting cost (Packet 0.14.0: Magic, Spells, Aim): `actions` actions each paying
        base_per_action + current escalation + armor_shortfall + armor_spell_tax, followed by
        `aims` spell aim steps (each paying aim_base + escalation + armor_shortfall +
        armor_spell_tax). When `advance_escalation=False` (Misty Step once on your turn),
        escalation is paid but does not increment. `waived_escalation` (Abjuration Specialist)
        waives escalation increments on the first `waived_escalation` actions of the cast (each
        still pays current escalation and armor surcharges, leaving escalation unchanged for
        subsequent actions). When `stamina` is given, ensures `quote.total + sustain <= stamina`."""
        prior = trackers.actions_this_turn
        extra = armor_shortfall + armor_spell_tax
        total_parts = actions + aims
        waived = (
            total_parts
            if not advance_escalation
            else min(max(0, waived_escalation), total_parts)
        )
        cast_parts = tuple(
            base_per_action
            + extra
            + self.rules.surcharge.surcharge(prior + max(0, i - waived))
            for i in range(actions)
        )
        aim_parts = tuple(
            self.aim_step(prior + max(0, actions + j - waived), extra) for j in range(aims)
        )
        parts = (*cast_parts, *aim_parts)
        quote = Quote(parts, Track.ON_TURN, free_parts=waived)
        if stamina is not None and quote.total + sustain > stamina:
            raise Unaffordable(
                f"spell costs {quote.total} spent + {sustain} sustain = "
                f"{quote.total + sustain}, {stamina} stamina available"
            )
        return quote

    def max_spell_aims(
        self,
        actions: int,
        base_per_action: int,
        stamina: int,
        trackers: Trackers = FRESH,
        *,
        armor_shortfall: int = 0,
        armor_spell_tax: int = 0,
        sustain: int = 0,
        waived_escalation: int = 0,
    ) -> int:
        """Largest `k >= 0` affordable aim steps for an Aim-based spell, or -1 if base cast
        itself is unaffordable."""
        if (
            self.spell_cast(
                actions,
                base_per_action,
                trackers,
                armor_shortfall=armor_shortfall,
                armor_spell_tax=armor_spell_tax,
                waived_escalation=waived_escalation,
                aims=0,
            ).total
            + sustain
            > stamina
        ):
            return -1
        k = 0
        while (
            self.spell_cast(
                actions,
                base_per_action,
                trackers,
                armor_shortfall=armor_shortfall,
                armor_spell_tax=armor_spell_tax,
                waived_escalation=waived_escalation,
                aims=k + 1,
            ).total
            + sustain
            <= stamina
        ):
            k += 1
        return k

    def max_spell_steps(
        self,
        base_per_step: int,
        stamina: int,
        trackers: Trackers = FRESH,
        *,
        armor_shortfall: int = 0,
        armor_spell_tax: int = 0,
        waived_escalation: int = 0,
    ) -> int:
        """Maximum affordable steps for a 1+ step spell (Acid Bolt, etc.)."""
        k = 0
        while (
            self.spell_cast(
                k + 1,
                base_per_step,
                trackers,
                armor_shortfall=armor_shortfall,
                armor_spell_tax=armor_spell_tax,
                waived_escalation=waived_escalation,
            ).total
            <= stamina
        ):
            k += 1
        return k

    def aim_step(self, prior_actions: int, extra: int = 0) -> int:
        return self.rules.ranged.aim_base() + extra + self.rules.surcharge.surcharge(prior_actions)

    def ranged_attack(
        self,
        shot_base: int,
        aims: int,
        trackers: Trackers = FRESH,
        stamina: int | None = None,
        extra: int = 0,
    ) -> Quote:
        """The shot, then each aim step as an action. Under v0.9 the shot cost is flat and
        isn't an action, so only the aim steps advance the surcharge; from 0.10.0
        (ranged.shot_action) the shot is an action too: shot cost + the surcharge. Free aim
        dice cost nothing and aren't priced here."""
        prior = trackers.actions_this_turn
        if self.rules.ranged.shot_is_action():
            shot = shot_base + extra + self.rules.surcharge.surcharge(prior)
            aim_parts = tuple(self.aim_step(prior + 1 + i, extra) for i in range(aims))
            return _ensure(Quote((shot, *aim_parts), Track.ON_TURN), stamina)
        aim_parts = tuple(self.aim_step(prior + i, extra) for i in range(aims))
        return _ensure(
            Quote((shot_base + extra, *aim_parts), Track.ON_TURN, free_parts=1), stamina
        )

    # --- movement --------------------------------------------------------------------

    def extra_movement(self, trackers: Trackers = FRESH, extra: int = 0) -> Quote:
        """Always flat; not an action and not an off-turn cost. Its track only counts
        purchases, for the variant that caps purchased movement."""
        if self.rules.movement.extra_is_action():  # 0.11.0: a dash on your turn
            cost = (
                self.rules.movement.extra_movement_cost()
                + extra
                + self.rules.surcharge.surcharge(trackers.actions_this_turn)
            )
            return Quote((cost,), Track.ON_TURN)
        return Quote((self.rules.movement.extra_movement_cost(),), Track.EXTRA_MOVE)

    def extra_purchase_squares(self, trackers: Trackers, movement: int, per_purchase: int) -> int:
        """Squares the next extra on-turn purchase gives; 0 once the cap (if any) is reached."""
        cap = self.rules.movement.extra_cap_squares(movement)
        if cap is None:
            return per_purchase
        return max(0, min(per_purchase, cap - trackers.extra_purchases * per_purchase))

    def off_turn_purchase(
        self, trackers: Trackers, stamina: int | None = None, extra: int = 0
    ) -> Quote:
        ot = self.rules.off_turn
        if ot.unified():  # 0.11.0: a dash is an action on the one escalation
            cost = (
                ot.purchase_base()
                + extra
                + self.rules.surcharge.surcharge(trackers.actions_this_turn)
            )
            return _ensure(Quote((cost,), Track.ON_TURN), stamina)
        return _ensure(
            Quote((ot.cost(ot.purchase_base(), trackers.off_turn_costs),), Track.OFF_TURN),
            stamina,
        )

    def move(
        self,
        squares: int,
        *,
        on_turn: bool,
        trackers: Trackers,
        free_left: int = 0,
        banked: int = 0,
        movement: int = 0,
        extra_squares: int = 1,
        off_turn_squares: int = 1,
        stamina: int | None = None,
        dash_extra: int = 0,
    ) -> MoveQuote:
        """The price of moving `squares` squares now. On your turn: free movement, then
        squares already bought, then extra purchases (flat). Off your turn: off-turn
        purchases (escalating). Raises if a cap stops it or stamina (when given) is short."""
        if squares < 0:
            raise ValueError("squares must be at least 0")
        free = min(squares, free_left) if on_turn else 0
        use_bank = min(squares - free, banked) if on_turn else 0
        rest = squares - free - use_bank
        purchases: list[Quote] = []
        bought: list[int] = []
        t = trackers
        cap = self.rules.off_turn.max_purchases()
        while rest > 0:
            if on_turn:
                give = self.extra_purchase_squares(t, movement, extra_squares)
                if give <= 0:
                    raise Unaffordable(f"purchased movement is capped at {movement} squares")
                q = self.extra_movement(t, extra=dash_extra)
            else:
                if cap and len(purchases) >= cap:
                    raise Unaffordable(f"at most {cap} off-turn purchases in one move")
                give = off_turn_squares
                q = self.off_turn_purchase(t, extra=dash_extra)
            purchases.append(q)
            bought.append(give)
            t = q.after(t)
            rest -= give
        quote = MoveQuote(squares, free, use_bank, tuple(purchases), tuple(bought))
        if stamina is not None and quote.total > stamina:
            raise Unaffordable(f"moving {squares} squares costs {quote.total}, {stamina} available")
        return quote

    def _purchases(
        self,
        *,
        on_turn: bool,
        trackers: Trackers,
        movement: int,
        extra_squares: int,
        off_turn_squares: int,
        dash_extra: int = 0,
    ) -> Iterator[tuple[Quote, int]]:
        """The purchases a move would make, in order: (quote, squares it gives), until a cap
        stops them."""
        t = trackers
        cap = self.rules.off_turn.max_purchases()
        made = 0
        while True:
            if on_turn:
                give = self.extra_purchase_squares(t, movement, extra_squares)
                if give <= 0:
                    return
                q = self.extra_movement(t, extra=dash_extra)
            else:
                if cap and made >= cap:
                    return
                give = off_turn_squares
                q = self.off_turn_purchase(t, extra=dash_extra)
            yield q, give
            made += 1
            t = q.after(t)

    def max_move(
        self,
        *,
        on_turn: bool,
        trackers: Trackers,
        stamina: int,
        free_left: int = 0,
        banked: int = 0,
        movement: int = 0,
        extra_squares: int = 1,
        off_turn_squares: int = 1,
        limit: int = 200,
        dash_extra: int = 0,
    ) -> int:
        """The most squares affordable now (stopping at limit)."""
        return (
            len(
                self.move_prices(
                    on_turn=on_turn,
                    trackers=trackers,
                    stamina=stamina,
                    free_left=free_left,
                    banked=banked,
                    movement=movement,
                    extra_squares=extra_squares,
                    off_turn_squares=off_turn_squares,
                    limit=limit,
                    dash_extra=dash_extra,
                )
            )
            - 1
        )

    def move_prices(
        self,
        *,
        on_turn: bool,
        trackers: Trackers,
        stamina: int,
        free_left: int = 0,
        banked: int = 0,
        movement: int = 0,
        extra_squares: int = 1,
        off_turn_squares: int = 1,
        limit: int = 200,
        dash_extra: int = 0,
    ) -> tuple[int, ...]:
        """[n] = the stamina for moving n squares now, for every affordable n up to limit
        (the same totals as move(n).total, computed in one pass)."""
        prices = [0] * (min(limit, free_left + banked if on_turn else 0) + 1)
        paid = 0
        for q, give in self._purchases(
            on_turn=on_turn,
            trackers=trackers,
            movement=movement,
            extra_squares=extra_squares,
            off_turn_squares=off_turn_squares,
            dash_extra=dash_extra,
        ):
            if len(prices) > limit or paid + q.total > stamina:
                break
            paid += q.total
            prices.extend([paid] * min(give, limit + 1 - len(prices)))
        return tuple(prices)

    # --- opportunity attacks ---------------------------------------------------------

    def opportunity_attack(
        self,
        base: int,
        steps: int,
        trackers: Trackers,
        cap: int | None,
        stamina: int | None = None,
        tokens: int = 0,
        extra: int = 0,
    ) -> Quote:
        """Steps go on the off-turn track. The whole attack (base and escalation together)
        must fit the cap; with no cap (None, from 0.9.1) only the stamina limits it.

        Experiment (0.11.0 and the hold rule): with fresh pricing the steps cost base + 1 per
        earlier step of this OA and are on no track. tokens are a hold's stamina on this
        target: they add to the cap and are spent before ready stamina. extra adds to every
        step (Packet 0.13.0 Prone +1) and counts toward the cap."""
        rule = self.rules.opportunity
        limit = rule.step_limit()
        if limit and steps > limit:
            raise Unaffordable(f"an opportunity attack has at most {limit} step(s)")
        if rule.fresh_pricing():
            parts = tuple(base + extra + self.rules.surcharge.surcharge(i) for i in range(steps))
            quote = Quote(parts, Track.NONE)
        else:
            ot = self.rules.off_turn
            earlier = trackers.off_turn_costs
            parts = tuple(ot.cost(base, earlier + i) + extra for i in range(steps))
            quote = Quote(parts, Track.OFF_TURN)
        if cap is not None and quote.total > cap + tokens:
            raise Unaffordable(f"opportunity attack costs {quote.total}, cap is {cap + tokens}")
        if stamina is not None and max(0, quote.total - tokens) > stamina:
            raise Unaffordable(f"costs {quote.total}, {stamina + tokens} stamina available")
        return quote

    def oa_cap(self, finesse: int, weapon_base: int) -> int | None:
        """The most stamina one opportunity attack may cost (before the per-square rule), or
        None for no cap."""
        return self.rules.opportunity.cap(finesse, weapon_base)

    def avoid_opportunity(
        self,
        enemies: int,
        stamina: int | None = None,
        *,
        caps: Sequence[int | None] | None = None,
        trackers: Trackers = FRESH,
        on_turn: bool = True,
        extras: Sequence[int] | None = None,
    ) -> Quote:
        """Deny `enemies` enemies their OA for the square being left: one part each. extras
        (the hold rule) adds a hold's tokens to that enemy's price. As
        written, 1 each, never escalating and on no track. Variants price each at that
        enemy's cap (caps, in the same order) and put avoidance on the off-turn track.
        With avoid_debt, a shortfall is allowed (StateOps takes it from the next recovery)."""
        rule = self.rules.opportunity
        bases = [rule.avoid_part(caps[i] if caps is not None else 0) for i in range(enemies)]
        if extras is not None:
            bases = [b + extras[i] for i, b in enumerate(bases)]
        if rule.avoid_on_track(on_turn):
            ot = self.rules.off_turn
            earlier = trackers.off_turn_costs
            quote = Quote(
                tuple(ot.cost(b, earlier + i) for i, b in enumerate(bases)), Track.OFF_TURN
            )
        else:
            quote = Quote(tuple(bases))
        if rule.allows_debt():
            return quote
        return _ensure(quote, stamina)

    # --- blocks ----------------------------------------------------------------------

    def perfect_block(
        self, nth: int, ranged: bool = False, flat: bool = False, extra: int = 0
    ) -> int:
        """The nth perfect block's cost. flat: the Monk core (no escalation this attack).
        extra: flat surcharge per block (Packet 0.13.0 Prone +1)."""
        b = self.rules.blocks
        n = 1 if flat else nth
        return (b.ranged_perfect_cost(n) if ranged else b.perfect_cost(n)) + extra

    def blocks(
        self,
        perfect: int,
        grazing: int,
        stamina: int | None = None,
        prior_perfect: int = 0,
        ranged: bool = False,
        flat: bool = False,
        free_perfect: int = 0,
        extra: int = 0,
    ) -> Quote:
        """Escalation applies within this attack only; it isn't part of any track.

        prior_perfect is how many perfect blocks already count toward the escalation. It is
        0 in v0.9, where the count resets every attack; block-reset variants carry it over.
        free_perfect is perfect blocks already paid by held stamina (0.12.0 Monk Poised
        Guard): they cost 0 ready stamina and don't raise the cost of remaining perfect blocks.
        extra adds to every paid perfect block and every grazing block (0.13.0 Prone +1).
        """
        b = self.rules.blocks
        paid_perfect = max(0, perfect - free_perfect)
        first = prior_perfect + 1
        perfect_parts = tuple(
            self.perfect_block(i, ranged, flat, extra) for i in range(first, first + paid_perfect)
        )
        return _ensure(Quote(perfect_parts + (b.graze_cost + extra,) * grazing), stamina)

    # --- other -----------------------------------------------------------------------

    def draw_between_turns(self, quick_draw: bool) -> Quote:
        return Quote((self.rules.ranged.draw_cost(quick_draw),))

    def draw(
        self,
        current: "LoadoutProfile",
        new: "LoadoutProfile",
        *,
        on_turn: bool,
        used_weapon: bool,
        bow_hands: bool,
        trackers: Trackers = FRESH,
        battle_ready: bool = False,
        quick_hands: bool = False,
        duelist_locked: bool = False,
    ) -> Quote | None:
        """Switching loadouts (Packet: Drawing Weapons, Shields), or None if not allowed now.

        Under v0_9: each weapon or shield the new loadout holds that the current one doesn't is
        drawn: free on your turn until you use a weapon; otherwise 1 for a normal item and 0 for
        a quick-draw weapon. After a bow shot, no normal item can be drawn until your next turn.

        Under v0_12_1:
        - Equipping a shield is an action (base 5, disallowed after attacking/shooting on your
          turn) and removing one is an action (base 1, freeing the hand immediately), both on
          your turn only.
        - Before attacking, shooting or casting on your turn, drawing/sheathing weapons and
          changing grips are free, unless duelist_locked (Packet 0.13.4 Duelist: you moved using
          its extra Movement square this turn), which closes that free window (and the free
          two-handed grip after removing a shield).
        - Outside that free window, every weapon draw is an action costing weapon base +
          escalation: normal weapons are allowed only if you haven't attacked/shot/cast since
          your last turn started; Quick-draw weapons (base 1) are allowed either way.
          Battle-Ready allows any weapon draw or grip change as an action; Quick Hands makes
          Quick-draw draws 1 flat non-action stamina.
        Armor can't change mid-fight, so loadouts with other armor aren't offered."""
        if new.name == current.name or new.armor_name != current.armor_name:
            return None
        if self.rules.ranged.uses_modern_draw():
            return self._draw_v0_12_1(
                current,
                new,
                on_turn=on_turn,
                used_weapon=used_weapon,
                trackers=trackers,
                battle_ready=battle_ready,
                quick_hands=quick_hands,
                duelist_locked=duelist_locked,
            )
        held = {current.weapon.name if current.weapon else None, current.shield}
        if current.off_hand_weapon is not None:
            held.add(current.off_hand_weapon.name)
        drawn: list[bool] = []  # quick-draw?
        for w in (new.weapon, new.off_hand_weapon):
            if w is not None and w.name not in held:
                drawn.append(w.quick_draw)
        if new.shield is not None and new.shield not in held:
            drawn.append(False)
        if bow_hands and not all(drawn):
            return None
        if on_turn and not used_weapon:
            return Quote((0,) * len(drawn)) if drawn else Quote(())
        return Quote(tuple(self.rules.ranged.draw_cost(q) for q in drawn))

    def _draw_v0_12_1(
        self,
        current: "LoadoutProfile",
        new: "LoadoutProfile",
        *,
        on_turn: bool,
        used_weapon: bool,
        trackers: Trackers,
        battle_ready: bool = False,
        quick_hands: bool = False,
        duelist_locked: bool = False,
    ) -> Quote | None:
        r = self.rules.ranged
        action_bases: list[int] = []
        flat_parts: list[int] = []

        # 1. Shield equip / remove (on your turn only; removing frees the hand immediately).
        removing_shield = current.shield is not None and new.shield != current.shield
        equipping_shield = new.shield is not None and new.shield != current.shield
        if removing_shield or equipping_shield:
            if not on_turn:
                return None
            if equipping_shield and used_weapon:
                return None
            if removing_shield:
                action_bases.append(r.shield_remove_cost())
            if equipping_shield:
                action_bases.append(r.shield_equip_cost())

        # 2. Grip change on a retained weapon: free in the free window (or when removing a shield
        # before attacking/shooting/casting), or an action with Battle-Ready.
        free_window = on_turn and not used_weapon and not duelist_locked
        shield_free_grip = removing_shield and on_turn and not used_weapon and not duelist_locked
        if (
            current.weapon is not None
            and new.weapon is not None
            and current.weapon.name == new.weapon.name
            and current.weapon.grip != new.weapon.grip
            and not free_window
            and not shield_free_grip
        ):
            if battle_ready:
                action_bases.append(new.weapon.base)
            else:
                return None

        # 3. Newly drawn weapons (multiset difference handles drawing a 2nd copy, e.g. 2 daggers).
        cur_counts = Counter(
            w.name for w in (current.weapon, current.off_hand_weapon) if w is not None
        )
        rem_counts = Counter(cur_counts)
        new_weapons = []
        for w in (new.weapon, new.off_hand_weapon):
            if w is None:
                continue
            if rem_counts[w.name] > 0:
                rem_counts[w.name] -= 1
            else:
                new_weapons.append(w)
        if not free_window:
            for w in new_weapons:
                if w.quick_draw and quick_hands:
                    flat_parts.append(1)
                elif w.quick_draw or not used_weapon or battle_ready:
                    action_bases.append(w.base)
                else:
                    return None

        prior = trackers.actions_this_turn
        extra = current.armor_action_extra
        action_parts = tuple(
            base + extra + self.rules.surcharge.surcharge(prior + i)
            for i, base in enumerate(action_bases)
        )
        if action_parts:
            return Quote((*flat_parts, *action_parts), Track.ON_TURN, free_parts=len(flat_parts))
        if flat_parts:
            return Quote(tuple(flat_parts), Track.NONE)
        return Quote(())

    def strain_ability(
        self, stamina_cost: int, strain_cost: int, trackers: Trackers, strain_max: int
    ) -> Quote:
        """+1 stamina per point over maximum strain, counted after adding this ability's
        strain. Applies even when the ability costs no stamina (Assumptions register)."""
        over = max(0, trackers.strain + strain_cost - strain_max)
        return Quote((stamina_cost, over))
