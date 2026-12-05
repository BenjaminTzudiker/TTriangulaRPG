"""Registered timing-window abilities for Packet Candidate Abilities (Packet: Candidate Abilities).

Timing windows used:
- declare_attack: Cornered (Barbarian T3 unlock: +1 free final step vs a holder, +1 escalation).
- ally_attacked: Interpose (Fighter T1: base-1 action to lend shield defense to adjacent ally).
- resist_forced_move: Stand Your Ground (Fighter T3 unlock: 2 non-action stam/sq to resist).
- drive_through: Drive Through (Barbarian T3: free step into adjacent shoved target's old square).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from stamina_engine.abilities.framework import Ability, Facts, register

if TYPE_CHECKING:
    from stamina_engine.engine.battle import Battle
    from stamina_engine.model.state import CombatantState

cites = ("Packet: Candidate Abilities", "Packet: Holds", "Packet: Forced Movement")


def effective_hold_on(
    b: Battle,
    holder: CombatantState,
    target: CombatantState,
    *,
    in_reach: bool | None = None,
) -> int:
    """Stamina `holder` currently holds on `target`, including Hold the Line reach holds when
    `target` is within `holder`'s melee reach."""
    total = holder.holds.get(target.id, 0)
    if holder.reach_hold > 0 and holder.active:
        if in_reach is None:
            if b.field is None:
                in_reach = True
            elif target.pos is not None:
                in_reach = holder.id in b.arena.threatening(b.state, target, target.pos)
            else:
                in_reach = False
        if in_reach:
            total += holder.reach_hold
    return total


def spend_effective_hold(
    b: Battle, holder: CombatantState, target_id: str, amount: int
) -> None:
    """Spend `amount` held stamina against `target_id`: individual hold first, then reach_hold."""
    if amount <= 0:
        return
    indiv = min(holder.holds.get(target_id, 0), amount)
    if indiv:
        b.ops.spend_hold(holder, target_id, indiv)
    rem = amount - indiv
    if rem:
        b.ops.spend_reach_hold(holder, rem)


def _cornered_usable(b: Battle, c: CombatantState, window: str, facts: Facts) -> bool:
    """Barbarian Tier 3 unlock (Cornered): once per turn, when attacking a creature that holds
    you (must pay >=1 step), add one free step at the end of the attack (+1 escalation)."""
    if c.cornered_used or not c.active:
        return False
    tid = str(facts.get("target", ""))
    if not tid:
        return False
    target = b.state.get(tid)
    return effective_hold_on(b, target, c) > 0


def _noop(b: Battle, c: CombatantState, window: str, facts: Facts) -> None:
    """The effect is applied by the procedure that opened this window."""


CORNERED = register(
    Ability(
        "cornered",
        frozenset({"declare_attack"}),
        strain=0,
        stamina=0,
        usable=_cornered_usable,
        apply=_noop,
        cites=("Packet: Candidate Abilities",),
    )
)


def _interpose_usable(b: Battle, c: CombatantState, window: str, facts: Facts) -> bool:
    """Fighter Tier 1 (Interpose): while using a shield, spend a base-1 action (+ escalation
    + armor shortfall) to lend shield defense bonus to an adjacent unshielded ally."""
    if not c.active or c.gear.shield is None:
        return False
    tid = str(facts.get("target", ""))
    if not tid or tid == c.id:
        return False
    target = b.state.get(tid)
    if target.team != c.team or not target.active or target.gear.shield is not None:
        return False
    use_melee = bool(facts.get("use_melee", 1))
    bonus = c.gear.shield_melee_bonus if use_melee else c.gear.shield_ranged_bonus
    if bonus <= 0:
        return False
    if b.field is not None:
        if c.pos is None or target.pos is None:
            return False
        from stamina_engine.grid.geometry import distance

        if distance(c.pos, target.pos, b.rules.grid) > 1:
            return False
    return True


INTERPOSE = register(
    Ability(
        "interpose",
        frozenset({"ally_attacked"}),
        strain=0,
        stamina=1,
        usable=_interpose_usable,
        apply=_noop,
        cites=("Packet: Candidate Abilities", "Packet: Shields"),
        action=True,
        escalates=True,
    )
)


def _stand_your_ground_usable(b: Battle, c: CombatantState, window: str, facts: Facts) -> bool:
    """Fighter Tier 3 unlock (Stand Your Ground): spend 2 non-action stamina per square
    (here 1 square = 2 stamina) to resist Forced Movement."""
    return c.active and int(facts.get("squares", 1)) == 1


STAND_YOUR_GROUND = register(
    Ability(
        "stand_your_ground",
        frozenset({"resist_forced_move"}),
        strain=0,
        stamina=2,
        usable=_stand_your_ground_usable,
        apply=_noop,
        cites=("Packet: Candidate Abilities", "Packet: Forced Movement"),
    )
)


def _drive_through_usable(b: Battle, c: CombatantState, window: str, facts: Facts) -> bool:
    """Barbarian Tier 3 (Drive Through): step freely into the adjacent square vacated by Shove."""
    return c.active


DRIVE_THROUGH = register(
    Ability(
        "drive_through",
        frozenset({"drive_through"}),
        strain=0,
        stamina=0,
        usable=_drive_through_usable,
        apply=_noop,
        cites=("Packet: Candidate Abilities", "Packet: Forced Movement"),
    )
)
