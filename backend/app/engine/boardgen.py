"""Board creation.

The 10 real boards are photographed paper maps where units occlude terrain and
there is heavy perspective distortion, which makes faithful per-hex pixel
extraction unreliable. Instead we hand-author distinct, themed 10x10 layouts
inspired by each real board (an island, a central lake, a river, a coast, the
special-terrain boards, etc.). Layouts are deterministic per board.

If a data/boards/<name>.json file is present it overrides the themed layout, so
hand-tuned or extracted boards can be dropped in later.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Tuple

from . import hexgrid
from .state import Board, NORMAL, WATER, GRAVEYARD

Coord = Tuple[int, int]

# Special boards per spec
SPECIAL_BOARDS = {"Sorcerer's Lair", "Treacherous Pathways", "Chaos Diamond", "Apocalypse"}
MANA = "mana"  # Sorcerer's Lair special hex: controlling it yields +1 mana/turn

BOARD_NAMES = [
    "Forbidden Isle", "Midnight Lake", "Eternal Battlefield", "Puddles",
    "River Styx", "Blackened Shores", "Sorcerer's Lair", "Chaos Diamond",
    "Treacherous Pathways", "Apocalypse",
]

DATA_BOARDS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "boards")
)
W = H = 10
START = {1: (1, 1), 2: (8, 8)}


def _load_board_file(name: str) -> Optional[dict]:
    path = os.path.join(DATA_BOARDS_DIR, name.replace(" ", "_").replace("'", "") + ".json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def make_board(index: int, name: str, seed: int = 0) -> Board:
    data = _load_board_file(name)
    if data:
        return _board_from_data(index, name, data)
    terrain = _themed_terrain(name)
    # Pre-placed nonbasic terrain features on the special boards (spec: these
    # boards "have a few hexes that are special terrain types"). Only place on
    # hexes that ended up Normal and unprotected.
    protected = _protected()
    modifiers = {}
    for mod, coord in _themed_modifiers(name):
        c = tuple(coord)
        if c not in protected and terrain.get(c) == NORMAL and c not in modifiers.values():
            modifiers[mod] = c
    return Board(index=index, name=name, width=W, height=H, terrain=terrain,
                 start_hex=dict(START), modifiers=dict(modifiers),
                 base_modifiers=dict(modifiers))


def _themed_modifiers(name: str):
    """Returns a list of (terrain_type, coord) features for the special boards."""
    if name == "Chaos Diamond":
        return [("firestorm", (2, 4)), ("earthquake", (7, 5)), ("whirlwind", (5, 6))]
    if name == "Apocalypse":
        return [("firestorm", (3, 6)), ("whirlwind", (6, 3))]
    if name == "Treacherous Pathways":
        return [("earthquake", (5, 4)), ("whirlwind", (4, 6))]
    if name == "Sorcerer's Lair":
        return [("whirlwind", (6, 6))]
    return []


def _board_from_data(index: int, name: str, data: dict) -> Board:
    w = data.get("width", 10)
    h = data.get("height", 10)
    terrain = {}
    for key, t in data["terrain"].items():
        q, r = (int(x) for x in key.split(","))
        terrain[(q, r)] = t
    start = {int(s): tuple(c) for s, c in data["start_hex"].items()}
    return Board(index=index, name=name, width=w, height=h, terrain=terrain, start_hex=start)


def _blank() -> Dict[Coord, str]:
    return {c: NORMAL for c in hexgrid.diamond_coords(W, H)}


def _protected() -> set:
    p = set()
    for sc in START.values():
        p.add(sc)
        for nb in hexgrid.neighbors(sc):
            p.add(nb)
    return p


def _set(terrain, coords, t, protected):
    for c in coords:
        if c in protected:
            continue
        if hexgrid.in_diamond(c, W, H):
            terrain[c] = t


def _disc(center, radius):
    return [c for c in hexgrid.diamond_coords(W, H) if hexgrid.distance(center, c) <= radius]


def _themed_terrain(name: str) -> Dict[Coord, str]:
    t = _blank()
    p = _protected()
    if name == "Forbidden Isle":
        # ring of water around a central landmass; graveyards on the island
        for c in _disc((4, 5), 4):
            if 2 <= hexgrid.distance((4, 5), c) <= 3:
                _set(t, [c], WATER, p)
        _set(t, [(4, 5), (5, 4), (3, 5), (4, 4), (5, 5)], GRAVEYARD, p)
    elif name == "Midnight Lake":
        _set(t, _disc((4, 5), 2), WATER, p)
        _set(t, [(2, 2), (7, 7), (2, 7), (7, 2), (5, 3), (4, 6)], GRAVEYARD, p)
    elif name == "Eternal Battlefield":
        _set(t, [(2, 3), (3, 2), (2, 2), (3, 3), (6, 6), (7, 7), (6, 7), (7, 6)], GRAVEYARD, p)
    elif name == "Puddles":
        for c in [(2, 4), (5, 2), (6, 6), (3, 7), (7, 4), (4, 5), (8, 3), (1, 6)]:
            _set(t, [c], WATER, p)
        _set(t, [(3, 3), (6, 4), (4, 7), (7, 5)], GRAVEYARD, p)
    elif name == "River Styx":
        # diagonal river with two bridge gaps (kept normal)
        river = [(q, 9 - q) for q in range(10)]
        bridges = {(3, 6), (6, 3)}
        _set(t, [c for c in river if c not in bridges], WATER, p)
        _set(t, [(2, 2), (7, 7), (5, 5)], GRAVEYARD, p)
    elif name == "Blackened Shores":
        # water along the bottom-right coast
        for c in hexgrid.diamond_coords(W, H):
            if c[0] + c[1] >= 14:
                _set(t, [c], WATER, p)
        _set(t, [(2, 5), (5, 2), (4, 4), (3, 3)], GRAVEYARD, p)
    elif name == "Sorcerer's Lair":
        # mana hexes near center + a small lake
        _set(t, [(4, 5), (5, 4)], MANA, p)
        _set(t, _disc((4, 4), 1), WATER, p)
        _set(t, [(2, 6), (6, 2), (7, 6), (3, 7)], GRAVEYARD, p)
    elif name == "Chaos Diamond":
        _set(t, _disc((4, 5), 1), WATER, p)
        _set(t, [(2, 2), (7, 7), (2, 7), (7, 2), (4, 5), (5, 5)], GRAVEYARD, p)
    elif name == "Treacherous Pathways":
        # narrow land paths between water bodies
        for c in hexgrid.diamond_coords(W, H):
            if (c[0] + c[1]) % 4 == 0 and c not in p:
                _set(t, [c], WATER, p)
        _set(t, [(4, 4), (5, 5), (3, 6), (6, 3)], GRAVEYARD, p)
    elif name == "Apocalypse":
        # heavy graveyards, scattered water
        for c in [(3, 3), (3, 4), (4, 3), (6, 6), (6, 5), (5, 6), (4, 6), (6, 4),
                  (2, 5), (7, 4), (5, 2), (4, 7)]:
            _set(t, [c], GRAVEYARD, p)
        _set(t, [(4, 5), (5, 4)], WATER, p)
    else:
        _set(t, [(3, 3), (6, 6), (4, 5), (5, 4)], GRAVEYARD, p)
    return t


def make_boards(num_boards: int, seed: int = 0) -> List[Board]:
    return [make_board(i, BOARD_NAMES[i % len(BOARD_NAMES)], seed) for i in range(num_boards)]
