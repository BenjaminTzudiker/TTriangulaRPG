"""The shared block agent: the exact solver, memoized (ENGINE_PLAN, agent family 1)."""

from fractions import Fraction
from functools import lru_cache

from stamina_engine.agents.decisions import BlocksRequest
from stamina_engine.model.state import min_active_hp
from stamina_engine.rules.block_solver import (
    DEFAULT_W,
    BlockChoice,
    best_block,
    best_mental_block,
)
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import RuleSet

cites = ("Packet: Blocking", "Ledger CB-3", "Ledger CB-4", "Ledger GM-1")


@lru_cache(maxsize=1 << 18)
def cached_best_block(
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
    return best_block(
        damage,
        crit_dice,
        defense,
        armor,
        stamina,
        hp,
        rules,
        w,
        prior_perfect,
        ranged,
        flat,
        limit,
        free_perfect,
        block_extra,
        incap_hp,
    )


def solver_blocks(request: BlocksRequest, rules: RuleSet, w: Fraction = DEFAULT_W) -> Blocks:
    """Minimize w x injury + stamina (or Mental threshold penalty + stamina for mental spells),
    never taking an avoidable incapacitation."""
    if request.defense_kind == "mental":
        me = request.observation.me
        has_holds = bool(me.holds) or me.reach_hold > 0 or bool(me.sustained)
        return best_mental_block(
            request.damage,
            request.defense,
            request.armor,
            request.stamina,
            rules,
            request.spell,
            crit_dice=request.crit_dice,
            has_holds=has_holds,
            prior_perfect=request.prior_perfect,
            block_extra=request.block_extra,
            existing_bind=me.bind_score,
            same_bind_caster=(me.bind_caster == request.attacker),
        ).blocks
    me = request.observation.me
    incap_hp = (
        min_active_hp(
            me.profile.abilities,
            me.gear.attributes.WIL,
            me.profile.level,
            me.profile.hp_max,
            rules,
        )
        - 1
    )
    return cached_best_block(
        request.damage,
        request.crit_dice,
        request.defense,
        request.armor,
        request.stamina,
        me.hp,
        rules,
        w,
        request.prior_perfect,
        request.ranged,
        request.flat_perfect,
        request.limit,
        request.free_perfect,
        request.block_extra,
        incap_hp,
    ).blocks
