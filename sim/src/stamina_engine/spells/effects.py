"""Pure read-only queries for active Packet v0.14.0 spell modifiers on BattleState.

Every procedure (`melee.py`, `ranged.py`, `magic.py`, `stateops.py`, `timeline.py`, `movement.py`)
and AI agent reads ongoing spell effects through these helpers so there is one source of truth.
"""

from __future__ import annotations

from stamina_engine.grid.battlefield import Battlefield
from stamina_engine.grid.geometry import distance
from stamina_engine.model.state import BattleState, CombatantState, SustainedSpell
from stamina_engine.rules.components.grid import GridRule

cites = ("Packet: Magic", "Packet: Spells", "Packet: Mental Defense", "Packet: Will")


def _within(
    field: Battlefield | None,
    grid: GridRule,
    a: CombatantState,
    b: CombatantState,
    max_dist: int,
) -> bool:
    if a.id == b.id:
        return True
    if field is None:
        return True
    if a.pos is None or b.pos is None:
        return False
    return distance(a.pos, b.pos, grid) <= max_dist


def active_sustains_on(state: BattleState, target: CombatantState) -> list[SustainedSpell]:
    """All unsuppressed sustained targeted spells currently affecting `target`."""
    out: list[SustainedSpell] = []
    for c in state.combatants:
        if not c.active or not c.sustained:
            continue
        for s in c.sustained:
            if not s.suppressed and target.id in s.targets:
                out.append(s)
    return out


def in_aura_of_protection(
    state: BattleState,
    field: Battlefield | None,
    grid: GridRule,
    target: CombatantState,
) -> bool:
    """Whether `target` is inside an ally's (or its own) active Aura of Protection (Aura 2)."""
    for c in state.combatants:
        if not c.active or c.team != target.team or not c.sustained:
            continue
        if any(
            s.spell_id == "aura_of_protection" and not s.suppressed for s in c.sustained
        ) and _within(field, grid, c, target, 2):
            return True
    return False


def effective_armor(state: BattleState, target: CombatantState) -> int:
    """Physical armor after Mage Ward (physical armor is at least 1, non-stacking)."""
    armor = target.gear.armor
    if armor < 1 and any(s.spell_id == "mage_ward" for s in active_sustains_on(state, target)):
        return 1
    return armor


def effective_defense_bonuses(
    state: BattleState,
    field: Battlefield | None,
    grid: GridRule,
    target: CombatantState,
) -> tuple[int, int, int]:
    """Return `(melee_delta, ranged_delta, mental_delta)` from active spells on `target`."""
    md = rd = mental = 0
    warding_shell = False
    warding_shell_mental = False
    blessed = False
    for s in active_sustains_on(state, target):
        if s.spell_id == "warding_shell":
            warding_shell = True
            if s.stat_value >= 3:
                warding_shell_mental = True
        elif s.spell_id == "bless":
            blessed = True
    if warding_shell:
        md += 1
        rd += 1
    if warding_shell_mental:
        mental += 1
    if blessed:
        mental += 1
    if in_aura_of_protection(state, field, grid, target):
        mental += 1
    if target.bolster_resolve_turns > 0:
        mental += 1
    if target.guiding_ward_turns > 0:
        md += 2
        rd += 2
        mental += 2
    if target.guiding_bolt_turns > 0:
        md -= 1
        rd -= 1
        mental -= 1
    if target.dazzling_rebuke_next or target.dazzling_rebuke_turns > 0:
        md -= 1
        rd -= 1
    return md, rd, mental


def effective_hold_resilience(
    state: BattleState,
    field: Battlefield | None,
    grid: GridRule,
    target: CombatantState,
) -> int:
    """HP loss from a single attack that does not break `target`'s holds/sustained spells."""
    base = target.gear.hold_resilience
    if in_aura_of_protection(state, field, grid, target):
        return base + 1
    return base


def bless_damage_bonus(state: BattleState, attacker: CombatantState) -> int:
    """Bless (Cleric T1): +STAT (minimum +2) damage once per attack (melee, ranged, or damage
    spell)."""
    bonuses = [
        max(2, s.stat_value) for s in active_sustains_on(state, attacker) if s.spell_id == "bless"
    ]
    return max(bonuses, default=0)


def aura_damage_reduction(
    state: BattleState,
    field: Battlefield | None,
    grid: GridRule,
    target: CombatantState,
) -> int:
    """Aura of Protection: reduce first incoming damage each round by 2 before blocks."""
    if target.aura_prot_used_round:
        return 0
    if in_aura_of_protection(state, field, grid, target):
        return 2
    return 0


def active_spirit_guardians(
    state: BattleState,
    field: Battlefield | None,
    grid: GridRule,
    enemy: CombatantState,
) -> list[tuple[CombatantState, SustainedSpell]]:
    """Active enemy Spirit Guardians (Aura 2) currently overlapping `enemy`."""
    out: list[tuple[CombatantState, SustainedSpell]] = []
    if not enemy.active:
        return out
    for c in state.combatants:
        if not c.active or c.team == enemy.team or not c.sustained:
            continue
        for s in c.sustained:
            if (
                s.spell_id == "spirit_guardians"
                and not s.suppressed
                and _within(field, grid, c, enemy, 2)
            ):
                out.append((c, s))
    return out
