"""Hex grid geometry for Minions of Darkness.

We use axial coordinates (q, r). Boards are 10x10 diamonds, i.e. q in 0..W-1
and r in 0..H-1. Neighbors and distance use the standard pointy/flat axial math
(orientation is purely a rendering concern; the math is identical).
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

Coord = Tuple[int, int]

# The 6 axial neighbor directions.
DIRECTIONS: List[Coord] = [
    (1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1),
]


def neighbors(c: Coord) -> List[Coord]:
    q, r = c
    return [(q + dq, r + dr) for dq, dr in DIRECTIONS]


def distance(a: Coord, b: Coord) -> int:
    aq, ar = a
    bq, br = b
    dq = aq - bq
    dr = ar - br
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


def in_diamond(c: Coord, width: int, height: int) -> bool:
    q, r = c
    return 0 <= q < width and 0 <= r < height


def diamond_coords(width: int, height: int) -> List[Coord]:
    return [(q, r) for r in range(height) for q in range(width)]


def hexes_within(center: Coord, radius: int, width: int, height: int) -> List[Coord]:
    out = []
    for c in diamond_coords(width, height):
        if distance(center, c) <= radius:
            out.append(c)
    return out


def find_path(
    start: Coord,
    goal: Coord,
    max_steps: int,
    passable_step: "callable",
    can_stop: "callable",
) -> Optional[List[Coord]]:
    """BFS shortest path from start to goal.

    ``passable_step(coord)`` returns True if the unit may *enter/pass through*
    ``coord`` as an intermediate step (friendly units are passable, enemies and
    impassable terrain are not). ``can_stop(coord)`` returns True if the unit may
    *end* its movement on ``coord``. The path length (number of steps) must be
    <= max_steps. Returns the list of coords from start..goal inclusive, or None.
    """
    if start == goal:
        return [start]
    # BFS layer by layer; first time we reach goal is the shortest.
    from collections import deque

    visited = {start}
    queue = deque([(start, [start])])
    while queue:
        cur, path = queue.popleft()
        if len(path) - 1 >= max_steps:
            continue
        for nb in neighbors(cur):
            if nb in visited:
                continue
            # to step onto nb (intermediate) it must be passable;
            # to land on goal it must satisfy can_stop.
            if nb == goal:
                if can_stop(nb):
                    return path + [nb]
                # cannot stop here; but might pass through to reach elsewhere.
                # (goal == nb means we wanted to stop; if we can't, fail this branch)
                continue
            if passable_step(nb):
                visited.add(nb)
                queue.append((nb, path + [nb]))
    return None


def reachable(
    start: Coord,
    max_steps: int,
    passable_step: "callable",
    can_stop: "callable",
) -> List[Coord]:
    """All coords the unit can legally stop on within max_steps."""
    from collections import deque

    visited = {start}
    result = set()
    queue = deque([(start, 0)])
    while queue:
        cur, dist = queue.popleft()
        if dist >= max_steps:
            continue
        for nb in neighbors(cur):
            if nb in visited:
                continue
            visited.add(nb)
            if can_stop(nb):
                result.add(nb)
            if passable_step(nb):
                queue.append((nb, dist + 1))
    result.discard(start)
    return sorted(result)
