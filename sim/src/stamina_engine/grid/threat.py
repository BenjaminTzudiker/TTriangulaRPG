"""Who threatens a square, and who may pass whom (Packet: Triggers; Defined Terms).

A threatened square is a square within an enemy's melee reach. Readings (Assumptions
register):
- Every ready melee weapon in the current loadout threatens its reach, main hand and off hand.
  A bow, a sheathed weapon or no weapon threatens nothing.
- Threat is geometric: it doesn't depend on whether the enemy can afford an OA.
- Incapacitated and dead creatures threaten nothing.
- Passing through squares follows `grid.occupancy` for the living and `grid.bodies` for the
  incapacitated and dead; nobody ends a move in an occupied square.

Bodies are plain records, so the engine (from battle state) and agents (from observations)
build them the same way.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import reach_cells
from stamina_engine.model.derive import LoadoutProfile, WeaponProfile
from stamina_engine.rules.components.grid import GridRule

cites = ("Packet: Triggers", "Packet: Weapon Table", "Packet: Defined Terms", "Ledger MV-3")


@dataclass(frozen=True)
class Body:
    id: str
    team: str
    pos: Cell
    reaches: tuple[int, ...]  # one per ready melee weapon; empty if it threatens nothing
    active: bool


def melee_weapons(gear: LoadoutProfile) -> tuple[WeaponProfile, ...]:
    """The ready melee weapons: main weapon, off-hand weapon (if melee), and unarmed strike
    when a free hand is available (Packet 0.12.4)."""
    return tuple(
        w
        for w in (gear.weapon, gear.off_hand_weapon, gear.unarmed)
        if w is not None and not w.ranged
    )


def primary_melee_weapon(gear: LoadoutProfile) -> WeaponProfile | None:
    """The creature's main melee weapon, or unarmed strike when holding no melee weapon with
    a free hand (Packet 0.12.4)."""
    if gear.weapon is not None and not gear.weapon.ranged:
        return gear.weapon
    return gear.unarmed


def ranged_weapon_for(gear: LoadoutProfile, hand: str = "") -> tuple[WeaponProfile, str] | None:
    """Active ranged attack profile and its hand tag ('bow', 'main', or 'off'), or None.
    Supports both dedicated ranged weapons (bows) and Thrown melee weapons (Packet 0.13.3)."""
    if gear.weapon is not None and gear.weapon.ranged:
        return (gear.weapon, "bow")
    main_t = gear.weapon.thrown if gear.weapon is not None else None
    off_t = gear.off_hand_weapon.thrown if gear.off_hand_weapon is not None else None
    if hand == "off":
        return (off_t, "off") if off_t is not None else None
    if hand == "main":
        return (main_t, "main") if main_t is not None else None
    if main_t is not None and off_t is not None and main_t.name == off_t.name:
        return (off_t, "off")
    if main_t is not None:
        return (main_t, "main")
    if off_t is not None:
        return (off_t, "off")
    return None


def body(cid: str, team: str, pos: Cell, gear: LoadoutProfile, active: bool) -> Body:
    return Body(cid, team, pos, tuple(w.reach for w in melee_weapons(gear)), active)


def threatened_by(
    field: Battlefield,
    rule: GridRule,
    b: Body,
    barriers: frozenset[Cell] = frozenset(),
) -> frozenset[Cell]:
    if not b.active:
        return frozenset()
    out: frozenset[Cell] = frozenset()
    for reach in sorted(set(b.reaches)):
        out |= reach_cells(field, b.pos, reach, rule, barriers=barriers)
    return out


def threatening(
    field: Battlefield,
    rule: GridRule,
    bodies: Iterable[Body],
    team: str,
    cell: Cell,
    barriers: frozenset[Cell] = frozenset(),
) -> tuple[str, ...]:
    """Enemies of `team` that threaten `cell`, in the order given."""
    return tuple(
        b.id
        for b in bodies
        if b.team != team and cell in threatened_by(field, rule, b, barriers=barriers)
    )


def can_pass(rule: GridRule, mover_team: str, other: Body) -> bool:
    """May a creature of mover_team move through other's square?"""
    if not other.active:
        return rule.body_mode() in ("passable", "open")
    mode = rule.occupancy_mode()
    if other.team == mover_team:
        return mode in ("allies_only", "anyone")
    return mode == "anyone"


def blocked_squares(
    rule: GridRule, mover: str, mover_team: str, bodies: Sequence[Body]
) -> tuple[frozenset[Cell], frozenset[Cell]]:
    """(squares the mover can't enter at all, squares it can pass but not stop in)."""
    no_entry, no_stop = set(), set()
    for b in bodies:
        if b.id == mover:
            continue
        if b.active or rule.bodies_block_stop():
            no_stop.add(b.pos)
        if not can_pass(rule, mover_team, b):
            no_entry.add(b.pos)
    return frozenset(no_entry), frozenset(no_stop)
