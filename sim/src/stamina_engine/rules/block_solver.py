"""The defender's block choice: an exact search over (perfect, grazing) pairs.

Minimizes w x injury + stamina, never accepting an avoidable incapacitation; w is the
stamina value of 1 HP (3 by default; 1.5 and 6 for sensitivity, as in the review). Ties go
to the cheaper pair, then the one with fewer perfect blocks, which is the review
simulator's order. Costs come from Pricing and injury from exchange.resolve, so the solver
prices blocks exactly as the engine charges them.
"""

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache

from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet

cites = ("Packet: Blocking", "Ledger CB-3", "Ledger CB-4", "Ledger GM-1")

DEFAULT_W = Fraction(3)


@dataclass(frozen=True)
class BlockChoice:
    blocks: Blocks
    cost: int
    injury: int
    incapacitated: bool
    score: Fraction  # w x injury + cost

    def key(self) -> tuple[bool, Fraction, int]:
        return (self.incapacitated, self.score, self.cost)


def _needed(damage: int, defense: int) -> int | None:
    """Blocks needed to stop all of damage before leaks, or None if blocks stop nothing."""
    if defense <= 0:
        return None if damage > 0 else 0
    return -(-damage // defense)


def best_block(
    damage: int,
    crit_dice: int,
    defense: int,
    armor: int,
    stamina: int,
    hp: int,
    rules: RuleSet,
    w: Fraction = DEFAULT_W,
    prior_perfect: int = 0,
    ranged: bool = False,
    flat: bool = False,
    limit: int | None = None,
    free_perfect: int = 0,
    block_extra: int = 0,
    incap_hp: int = 0,
) -> BlockChoice:
    """ranged prices perfect blocks as against a ranged attack (blocks.ranged_flat); flat
    stops their escalation (the legacy Monk core); limit is a shot's aim limit; free_perfect
    is perfect blocks already paid by held stamina (0.12.0 Monk Poised Guard); block_extra
    adds to every paid block (0.13.0 Prone +1)."""
    pricing = Pricing(rules)
    graze = rules.blocks.graze_cost + block_extra
    needed = _needed(damage, defense)
    best: BlockChoice | None = None
    p = free_perfect
    perfect_cost = 0
    while perfect_cost <= stamina:
        g = 0
        while perfect_cost + g * graze <= stamina:
            blocks = Blocks(p, g)
            out = resolve(damage, crit_dice, defense, armor, blocks, rules, limit)
            cost = perfect_cost + g * graze  # == pricing.blocks(p, g, ...).total
            choice = BlockChoice(
                blocks, cost, out.injury, (hp - out.injury) <= incap_hp, w * out.injury + cost
            )
            if best is None or choice.key() < best.key():
                best = choice
            # Once everything is stopped and soaked, more grazes only cost more.
            if needed is not None and p + g >= needed and out.after_armor == 0:
                break
            g += 1
        p += 1
        perfect_cost += pricing.perfect_block(
            prior_perfect + p - free_perfect, ranged, flat, block_extra
        )
    assert best is not None  # (free_perfect, 0) is always affordable
    return best


def best_mental_block(
    total: int,
    defense: int,
    mental_armor: int,
    stamina: int,
    rules: RuleSet,
    spell: str | None = None,
    *,
    crit_dice: int = 0,
    has_holds: bool = False,
    prior_perfect: int = 0,
    block_extra: int = 0,
    existing_bind: int = 0,
    same_bind_caster: bool = False,
) -> BlockChoice:
    """Optimal Mental Defense block choice minimizing `tier_penalty(unblocked) + cost`
    (Packet 0.14.0: Mental Defense progressive thresholds and Bind Person recasts)."""
    pricing = Pricing(rules)
    graze = rules.blocks.graze_cost + block_extra
    needed = _needed(total, defense)
    hold_tax = Fraction(3) if has_holds else Fraction(0)

    def _bind_score_pen(score: int) -> Fraction:
        if score <= 0:
            return Fraction(0)
        if score <= 4:
            return Fraction(score)
        if score <= 9:
            return Fraction(6 + score)
        return Fraction(24) + hold_tax

    def _mental_penalty(unblocked: int) -> Fraction:
        if unblocked <= 0:
            return Fraction(0)
        if spell == "dazzling_rebuke":
            if unblocked <= 2:
                return Fraction(1, 2) + hold_tax
            if unblocked <= 4:
                return Fraction(5) + hold_tax
            return Fraction(8) + hold_tax
        if spell == "bind_person":
            if existing_bind > 0:
                if same_bind_caster:
                    new_score = min(12, existing_bind + unblocked)
                    delta = _bind_score_pen(new_score) - _bind_score_pen(existing_bind)
                    return max(Fraction(0), delta) + Fraction(unblocked, 2)
                if unblocked <= existing_bind:
                    return Fraction(0)
                return max(
                    Fraction(0),
                    _bind_score_pen(min(12, unblocked)) - _bind_score_pen(existing_bind),
                )
            return _bind_score_pen(min(12, unblocked))
        if spell == "compel_step":
            if rules.resources.spell_catalog_version() == "v0_14_0":
                if unblocked == 1:
                    return Fraction(2)
                if unblocked <= 3:
                    return Fraction(4)
                return Fraction(9)
            if unblocked <= 2:
                return Fraction(2)
            if unblocked <= 4:
                return Fraction(4)
            return Fraction(9)
        # Rebuke (and default progressive mental spell)
        if rules.resources.spell_catalog_version() == "v0_14_0":
            if unblocked == 1:
                return Fraction(3, 2)
            if unblocked <= 3:
                return Fraction(5) + hold_tax
            return Fraction(9) + hold_tax
        if unblocked <= 2:
            return Fraction(3, 2)
        if unblocked <= 4:
            return Fraction(5) + hold_tax
        return Fraction(9) + hold_tax

    best: BlockChoice | None = None
    p = 0
    perfect_cost = 0
    while perfect_cost <= stamina:
        g = 0
        while perfect_cost + g * graze <= stamina:
            blocks = Blocks(p, g)
            out = resolve(total, crit_dice, defense, mental_armor, blocks, rules, None)
            cost = perfect_cost + g * graze
            score = _mental_penalty(out.injury) + cost
            choice = BlockChoice(blocks, cost, out.injury, False, score)
            if best is None or choice.key() < best.key():
                best = choice
            if needed is not None and p + g >= needed and out.after_armor == 0:
                break
            g += 1
        p += 1
        perfect_cost += pricing.perfect_block(prior_perfect + p, False, False, block_extra)
    assert best is not None
    return best


def cheapest_zero_injury(
    damage: int,
    crit_dice: int,
    defense: int,
    armor: int,
    rules: RuleSet,
    stamina: int | None = None,
    prior_perfect: int = 0,
    ranged: bool = False,
    limit: int | None = None,
    block_extra: int = 0,
) -> BlockChoice | None:
    """The cheapest blocks that leave no injury, or None if none exist (within stamina)."""
    pricing = Pricing(rules)
    needed = _needed(damage, defense)
    most = needed if needed is not None else 0
    best: BlockChoice | None = None
    for p in range(most + 1):
        for g in range(most - p + 1):
            cost = pricing.blocks(
                p, g, prior_perfect=prior_perfect, ranged=ranged, extra=block_extra
            ).total
            if stamina is not None and cost > stamina:
                continue
            out = resolve(damage, crit_dice, defense, armor, Blocks(p, g), rules, limit)
            if out.injury == 0 and (best is None or cost < best.cost):
                best = BlockChoice(Blocks(p, g), cost, 0, False, Fraction(cost))
    return best


@lru_cache(maxsize=1 << 16)
def block_frontier(
    damage: int,
    crit_dice: int,
    defense: int,
    armor: int,
    stamina: int,
    rules: RuleSet,
    ranged: bool = False,
    limit: int | None = None,
    block_extra: int = 0,
) -> tuple[tuple[int, int], ...]:
    """The affordable (stamina, injury) pairs no other affordable pair beats on both, by
    rising cost (falling injury): every block choice worth considering."""
    pricing = Pricing(rules)
    graze = rules.blocks.graze_cost + block_extra
    needed = _needed(damage, defense)
    points: set[tuple[int, int]] = set()
    p, perfect_cost = 0, 0
    while perfect_cost <= stamina:
        g = 0
        while perfect_cost + g * graze <= stamina:
            out = resolve(damage, crit_dice, defense, armor, Blocks(p, g), rules, limit)
            points.add((perfect_cost + g * graze, out.injury))
            if needed is not None and p + g >= needed and out.after_armor == 0:
                break
            g += 1
        p += 1
        perfect_cost += pricing.perfect_block(p, ranged, extra=block_extra)
    out_: list[tuple[int, int]] = []
    for cost, injury in sorted(points):
        if not out_ or injury < out_[-1][1]:
            out_.append((cost, injury))
    return tuple(out_)


@dataclass(frozen=True)
class BlockOptions:
    """How many choices a Blocks decision offers (F11): every affordable (perfect, grazing)
    pair, and the pairs no other affordable pair beats on both stamina and injury."""

    affordable: int
    nondominated: int


@lru_cache(maxsize=1 << 16)
def block_options(
    damage: int,
    crit_dice: int,
    defense: int,
    armor: int,
    stamina: int,
    rules: RuleSet,
    prior_perfect: int = 0,
    ranged: bool = False,
    flat: bool = False,
    limit: int | None = None,
    free_perfect: int = 0,
    block_extra: int = 0,
) -> BlockOptions:
    pricing = Pricing(rules)
    graze = rules.blocks.graze_cost + block_extra
    affordable = 0
    points: list[tuple[int, int]] = []  # (cost, injury)
    needed = _needed(damage, defense)
    p, perfect_cost = free_perfect, 0
    while perfect_cost <= stamina:
        affordable += (stamina - perfect_cost) // graze + 1
        g = 0
        while perfect_cost + g * graze <= stamina:
            out = resolve(damage, crit_dice, defense, armor, Blocks(p, g), rules, limit)
            points.append((perfect_cost + g * graze, out.injury))
            if needed is not None and p + g >= needed and out.after_armor == 0:
                break  # the rest of this row costs more for no less injury
            g += 1
        p += 1
        perfect_cost += pricing.perfect_block(
            prior_perfect + p - free_perfect, ranged, flat, block_extra
        )
    distinct = set(points)
    frontier = {
        (c, i)
        for c, i in distinct
        if not any(c2 <= c and i2 <= i and (c2, i2) != (c, i) for c2, i2 in distinct)
    }
    nondominated = sum(1 for pt in points if pt in frontier)
    return BlockOptions(affordable, nondominated)
