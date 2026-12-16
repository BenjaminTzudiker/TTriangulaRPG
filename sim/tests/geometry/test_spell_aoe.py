"""Deterministic grid geometry tests for Packet v0.14.0 spell AoEs & dynamic Force Wall barriers."""

from stamina_engine.grid.battlefield import parse_map
from stamina_engine.grid.los import Cover, cover
from stamina_engine.grid.pathing import Passage
from stamina_engine.rules.ruleset import preset
from stamina_engine.spells.geometry import (
    CONE_DIRECTIONS,
    area_3x3,
    aura_cells,
    burst_1,
    cone_3,
    line_6,
    wall_cells_valid,
)

GRID = preset("v0.14.0").grid

OPEN = parse_map(
    "\n".join(
        [
            "#############",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#...........#",
            "#############",
        ]
    ),
    "open",
)

WALLED = parse_map(
    "\n".join(
        [
            "#############",
            "#...........#",
            "#.....#.....#",
            "#.....#.....#",
            "#.....#.....#",
            "#...........#",
            "#...........#",
            "#############",
        ]
    ),
    "walled",
)


def test_area_3x3_open_and_occluded() -> None:
    cells = set(area_3x3(OPEN, (6, 5)))
    assert len(cells) == 9
    assert (6, 5) in cells
    assert (5, 4) in cells and (7, 6) in cells

    # Center adjacent to wall at x=6: cells on the far side (x=7) are occluded by the wall.
    walled_cells = set(area_3x3(WALLED, (5, 3)))
    assert (5, 3) in walled_cells
    assert (4, 3) in walled_cells
    assert (6, 3) not in walled_cells

    # Dynamic Force Wall barrier excludes its own square and blocks LOS from center.
    barriers = frozenset({(7, 5)})
    b_cells = set(area_3x3(OPEN, (6, 5), barriers=barriers))
    assert (7, 5) not in b_cells
    assert len(b_cells) == 8


def test_burst_1() -> None:
    cells = set(burst_1(OPEN, (6, 5)))
    assert len(cells) == 8
    assert (6, 5) not in cells
    barriers = frozenset({(7, 5), (6, 6)})
    assert len(burst_1(OPEN, (6, 5), barriers=barriers)) == 6


def test_cone_3_all_eight_directions() -> None:
    origin = (6, 5)
    for d in CONE_DIRECTIONS:
        cells = set(cone_3(OPEN, origin, d, GRID))
        assert origin not in cells
        assert len(cells) == 7, f"direction {d} had {len(cells)} cells: {cells}"
        # Every cell in Cone 3 is at Chebyshev distance 1..3.
        assert all(1 <= max(abs(x - origin[0]), abs(y - origin[1])) <= 3 for x, y in cells)

    # Cardinal east cone: (7,5), (8,4..6), (9,4..6)
    east = set(cone_3(OPEN, origin, (1, 0), GRID))
    assert east == {(7, 5), (8, 4), (8, 5), (8, 6), (9, 4), (9, 5), (9, 6)}

    # Wall at (6, 3) blocks eastern cone from (5, 3) reaching x=7+.
    blocked = set(cone_3(WALLED, (5, 3), (1, 0), GRID))
    assert (6, 3) not in blocked
    assert (7, 3) not in blocked


def test_line_6_cardinal_diagonal_and_barrier_stop() -> None:
    origin = (2, 5)
    east = line_6(OPEN, origin, (8, 5), GRID)
    assert east == ((3, 5), (4, 5), (5, 5), (6, 5), (7, 5), (8, 5))

    diag = line_6(OPEN, (2, 2), (8, 8), GRID)
    assert diag == ((3, 3), (4, 4), (5, 5), (6, 6), (7, 7), (8, 8))

    # Stops immediately before a wall or dynamic Force Wall barrier.
    stopped_wall = line_6(WALLED, (2, 3), (9, 3), GRID)
    assert stopped_wall == ((3, 3), (4, 3), (5, 3))

    stopped_bar = line_6(OPEN, origin, (8, 5), GRID, barriers=frozenset({(5, 5)}))
    assert stopped_bar == ((3, 5), (4, 5))


def test_force_wall_placement_and_los_blocking() -> None:
    origin = (3, 5)
    valid = ((5, 4), (5, 5), (5, 6))
    assert wall_cells_valid(OPEN, origin, valid, GRID, frozenset({origin}))
    # Bent contiguous chain is also valid.
    bent = ((5, 4), (5, 5), (6, 5))
    assert wall_cells_valid(OPEN, origin, bent, GRID, frozenset({origin}))
    # Disconnected cells rejected.
    assert not wall_cells_valid(OPEN, origin, ((5, 3), (5, 5), (5, 7)), GRID, frozenset({origin}))
    # Wrong count or duplicate rejected.
    assert not wall_cells_valid(OPEN, origin, ((5, 4), (5, 5)), GRID, frozenset({origin}))
    assert not wall_cells_valid(OPEN, origin, ((5, 4), (5, 4), (5, 5)), GRID, frozenset({origin}))
    # Beyond range 5 rejected.
    assert not wall_cells_valid(OPEN, origin, ((9, 4), (9, 5), (9, 6)), GRID, frozenset({origin}))
    # Occupied square rejected.
    assert not wall_cells_valid(OPEN, origin, valid, GRID, frozenset({origin, (5, 5)}))
    # Existing barrier square rejected.
    assert not wall_cells_valid(
        OPEN, origin, valid, GRID, frozenset({origin}), barriers=frozenset({(5, 5)})
    )

    # Dynamic Force Wall blocks LOS (TOTAL cover) and blocks movement pathing!
    barriers = frozenset(valid)
    assert cover(OPEN, GRID, (3, 5), (7, 5), barriers=barriers) == Cover.TOTAL
    passage = Passage.for_mover(GRID, "A", "A", (), barriers=barriers)
    assert (5, 5) in passage.no_entry
    assert (5, 3) not in passage.no_entry


def test_aura_cells() -> None:
    cells = set(aura_cells(OPEN, (6, 5), 2, GRID))
    assert len(cells) == 25  # 5x5 Chebyshev radius 2
    assert (6, 5) in cells
    assert (8, 7) in cells
    assert (9, 5) not in cells
    # Wall square at (6, 3) itself is unwalkable and excluded from aura.
    walled_aura = set(aura_cells(WALLED, (5, 3), 2, GRID))
    assert (6, 3) not in walled_aura
    assert (5, 3) in walled_aura
