"""Board creation. Real board terrain is loaded from data/boards/*.json when
available; otherwise a procedurally generated diamond is used so the game is
always playable."""
from __future__ import annotations

import json
import os
import random
from typing import List, Optional

from . import hexgrid
from .state import Board, NORMAL, WATER, GRAVEYARD

BOARD_NAMES = [
    "Forbidden Isle", "Midnight Lake", "Eternal Battlefield", "Puddles",
    "River Styx", "Blackened Shores", "Sorcerer's Lair", "Chaos Diamond",
    "Treacherous Pathways", "Apocalypse",
]

DATA_BOARDS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "boards")
)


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
    return _generate_diamond(index, name, seed)


def _board_from_data(index: int, name: str, data: dict) -> Board:
    w = data.get("width", 10)
    h = data.get("height", 10)
    terrain = {}
    for key, t in data["terrain"].items():
        q, r = (int(x) for x in key.split(","))
        terrain[(q, r)] = t
    start = {int(s): tuple(c) for s, c in data["start_hex"].items()}
    b = Board(index=index, name=name, width=w, height=h, terrain=terrain, start_hex=start)
    return b


def _generate_diamond(index: int, name: str, seed: int) -> Board:
    rng = random.Random((seed << 8) ^ (index * 2654435761) ^ hash(name) & 0xFFFFFFFF)
    w = h = 10
    terrain = {}
    for c in hexgrid.diamond_coords(w, h):
        terrain[c] = NORMAL
    # Start hexes near opposite corners.
    start = {1: (1, 1), 2: (w - 2, h - 2)}
    protected = set()
    for s, sc in start.items():
        protected.add(sc)
        for nb in hexgrid.neighbors(sc):
            protected.add(nb)

    # A central lake of water for some boards.
    water_centers = []
    if index % 3 == 0:
        water_centers = [(w // 2, h // 2)]
    for wc in water_centers:
        for c in hexgrid.hexes_within(wc, 1 + (index % 2), w, h):
            if c not in protected and hexgrid.in_diamond(c, w, h):
                terrain[c] = WATER

    # Scatter graveyards (avoiding starts and water), aiming for ~10.
    candidates = [c for c in hexgrid.diamond_coords(w, h)
                  if c not in protected and terrain[c] == NORMAL]
    rng.shuffle(candidates)
    for c in candidates[:10]:
        terrain[c] = GRAVEYARD

    return Board(index=index, name=name, width=w, height=h, terrain=terrain, start_hex=start)


def make_boards(num_boards: int, seed: int = 0) -> List[Board]:
    return [make_board(i, BOARD_NAMES[i % len(BOARD_NAMES)], seed) for i in range(num_boards)]
