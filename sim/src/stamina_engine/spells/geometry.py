"""Deterministic 5 ft grid templates for Packet v0.14.0 spells (Packet: Magic, Spells).

Templates implemented:
- 3x3 area (Fireball, Shatterburst, Flashfire): Chebyshev radius 1 around center square.
- Burst 1 (Thunderwave): all 8 adjacent squares around caster.
- Cone 3 (Burning Hands): 8 cardinal/diagonal directions, 1 -> 3 -> 3 (7 squares), LOS-checked.
- Line 6 (Lightning Line): exact integer supercover ray from caster up to distance 6, stopping
  at walls/pillars/barriers.
- Force Wall: 3 distinct contiguous empty squares within range 5 of caster.
- Aura 2 (Aura of Protection, Spirit Guardians): Chebyshev distance <= 2 from caster.
"""

from __future__ import annotations

from fractions import Fraction

from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import crosses_inside, distance
from stamina_engine.grid.los import Cover, cover
from stamina_engine.rules.components.grid import GridRule

cites = ("Packet: Magic", "Packet: Spells", "Packet: Cover")

CONE_DIRECTIONS: tuple[Cell, ...] = (
    (0, -1),
    (1, -1),
    (1, 0),
    (1, 1),
    (0, 1),
    (-1, 1),
    (-1, 0),
    (-1, -1),
)


def area_3x3(
    field: Battlefield,
    center: Cell,
    barriers: frozenset[Cell] = frozenset(),
) -> tuple[Cell, ...]:
    """Walkable squares in the 3x3 Chebyshev-radius-1 area around `center`."""
    cx, cy = center
    out: list[Cell] = []
    for y in range(cy - 1, cy + 2):
        for x in range(cx - 1, cx + 2):
            c = (x, y)
            if field.in_bounds(c) and field.walkable(c) and c not in barriers:
                out.append(c)
    return tuple(out)


def burst_1(
    field: Battlefield,
    origin: Cell,
    barriers: frozenset[Cell] = frozenset(),
) -> tuple[Cell, ...]:
    """All walkable adjacent squares (Chebyshev distance 1) around `origin`."""
    ox, oy = origin
    out: list[Cell] = []
    for y in range(oy - 1, oy + 2):
        for x in range(ox - 1, ox + 2):
            c = (x, y)
            if c == origin:
                continue
            if field.in_bounds(c) and field.walkable(c) and c not in barriers:
                out.append(c)
    return tuple(out)


def cone_3(
    field: Battlefield,
    origin: Cell,
    direction: Cell,
    rule: GridRule,
    barriers: frozenset[Cell] = frozenset(),
) -> tuple[Cell, ...]:
    """3-square cone in one of 8 cardinal/diagonal directions (1 -> 3 -> 3 = 7 squares max).

    Squares blocked by total cover from `origin` (walls, pillars, barriers) are excluded.
    """
    dx, dy = direction
    if direction not in CONE_DIRECTIONS:
        return ()
    ox, oy = origin
    raw: list[Cell] = []
    if dx == 0 or dy == 0:
        px, py = -dy, dx
        raw.append((ox + dx, oy + dy))
        for dist in (2, 3):
            for lat in (-1, 0, 1):
                raw.append((ox + dist * dx + lat * px, oy + dist * dy + lat * py))
    else:
        for i in range(1, 4):
            for j in range(1, 4):
                if abs(i - j) <= 1:
                    raw.append((ox + i * dx, oy + j * dy))
    out: list[Cell] = []
    for c in raw:
        if not field.in_bounds(c) or not field.walkable(c) or c in barriers:
            continue
        if cover(field, rule, origin, c, barriers=barriers) < Cover.TOTAL:
            out.append(c)
    return tuple(out)


def _ray_entry_t(origin: Cell, target: Cell, cell: Cell) -> Fraction | None:
    """Earliest parameter t > 0 where ray from origin center through target center enters cell."""
    ox, oy = origin
    tx, ty = target
    dx, dy = 2 * (tx - ox), 2 * (ty - oy)
    if dx == 0 and dy == 0:
        return None
    sx, sy = 2 * ox + 1, 2 * oy + 1
    cx, cy = cell
    x0, x1, y0, y1 = 2 * cx, 2 * cx + 2, 2 * cy, 2 * cy + 2
    t_min = Fraction(0)
    t_max = Fraction(10**9)
    for s, d, lo, hi in ((sx, dx, x0, x1), (sy, dy, y0, y1)):
        if d == 0:
            if not (lo < s < hi):
                return None
        else:
            a = Fraction(lo - s, d)
            b = Fraction(hi - s, d)
            if a > b:
                a, b = b, a
            t_min = max(t_min, a)
            t_max = min(t_max, b)
            if t_min >= t_max:
                return None
    if t_max <= 0:
        return None
    return max(Fraction(0), t_min)


def line_6(
    field: Battlefield,
    origin: Cell,
    target: Cell,
    rule: GridRule,
    *,
    length: int = 6,
    barriers: frozenset[Cell] = frozenset(),
) -> tuple[Cell, ...]:
    """Straight supercover ray from `origin` toward `target` up to `length` squares, stopping at
    walls, pillars, barriers, or map edges (Packet: Spells — Lightning Line)."""
    if target == origin:
        return ()
    ox, oy = origin
    dx, dy = target[0] - ox, target[1] - oy
    step_span = max(abs(dx), abs(dy))
    # Extend the segment endpoint to at least `length` squares in Chebyshev distance.
    scale = (length + step_span - 1) // step_span + 1
    p = (2 * ox + 1, 2 * oy + 1)
    q = (2 * ox + 1 + 2 * dx * scale, 2 * oy + 1 + 2 * dy * scale)
    candidates: list[tuple[Fraction, int, Cell]] = []
    for y in range(max(0, oy - length), min(field.height, oy + length + 1)):
        for x in range(max(0, ox - length), min(field.width, ox + length + 1)):
            c = (x, y)
            if c == origin:
                continue
            d = distance(origin, c, rule)
            if d > length:
                continue
            if not crosses_inside(p, q, (2 * x, 2 * x + 2, 2 * y, 2 * y + 2)):
                continue
            t = _ray_entry_t(origin, target, c)
            if t is not None:
                candidates.append((t, d, c))
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    out: list[Cell] = []
    for _, _, c in candidates:
        if field.tall(c) or c in barriers:
            break
        if field.walkable(c):
            out.append(c)
    return tuple(out)


def wall_cells_valid(
    field: Battlefield,
    origin: Cell,
    cells: tuple[Cell, ...],
    rule: GridRule,
    occupied: frozenset[Cell],
    *,
    barriers: frozenset[Cell] = frozenset(),
    max_range: int = 5,
    length: int = 3,
) -> bool:
    """Whether `cells` is a valid Force Wall placement: `length` distinct contiguous empty
    walkable squares within `max_range` squares and visible from `origin`."""
    if len(cells) != length or len(set(cells)) != length:
        return False
    for c in cells:
        if not field.in_bounds(c) or not field.walkable(c):
            return False
        if c in occupied or c in barriers:
            return False
        if distance(origin, c, rule) > max_range:
            return False
        if cover(field, rule, origin, c, barriers=barriers) >= Cover.TOTAL:
            return False
    # Check connectivity under Chebyshev adjacency (distance 1).
    visited = {cells[0]}
    frontier = [cells[0]]
    cell_set = set(cells)
    while frontier:
        cur = frontier.pop()
        for nxt in cell_set - visited:
            if distance(cur, nxt, rule) == 1:
                visited.add(nxt)
                frontier.append(nxt)
    return len(visited) == length


def aura_cells(
    field: Battlefield,
    origin: Cell,
    radius: int,
    rule: GridRule,
) -> tuple[Cell, ...]:
    """All walkable in-bounds squares within Chebyshev distance `radius` of `origin`."""
    ox, oy = origin
    out: list[Cell] = []
    for y in range(max(0, oy - radius), min(field.height, oy + radius + 1)):
        for x in range(max(0, ox - radius), min(field.width, ox + radius + 1)):
            c = (x, y)
            if field.walkable(c) and distance(origin, c, rule) <= radius:
                out.append(c)
    return tuple(out)
