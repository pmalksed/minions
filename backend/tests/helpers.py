"""Test helpers for building tiny boards and games."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.engine.game import GameEngine, new_game
from app.engine.state import Game, Board, Side, Unit, NetherToken, NORMAL, WATER, GRAVEYARD
from app.engine import data as gamedata


def tiny_game(width=5, height=5, terrain=None, num_boards=1, seed=1):
    """Create a minimal game with a single small board and no starting units."""
    boards = []
    for i in range(num_boards):
        terr = {}
        for r in range(height):
            for q in range(width):
                terr[(q, r)] = NORMAL
        if terrain:
            for (q, r), t in terrain.items():
                terr[(q, r)] = t
        b = Board(index=i, name=f"Test{i}", width=width, height=height, terrain=terr,
                  start_hex={1: (0, 0), 2: (width - 1, height - 1)})
        boards.append(b)
    sides = {1: Side(team=1, souls=20), 2: Side(team=2, souls=20)}
    from app.engine.game import build_tech_line, build_deck
    import random
    g = Game(id="test", num_boards=num_boards, boards=boards, sides=sides,
             tech_line=build_tech_line(random.Random(seed)),
             tokens=[], vp_to_win=1, seed=seed)
    eng = GameEngine(g)
    eng._take_snapshot()
    return eng


def add_unit(eng, board_idx, utype, owner, coord):
    b = eng.g.boards[board_idx]
    u = Unit(id=eng._new_unit_id(), type=utype, owner=owner, coord=tuple(coord) if coord else None)
    b.units[u.id] = u
    return u


def snapshot(eng):
    eng._take_snapshot()
    eng.g.action_log = []


def give_spell(eng, board_idx, side, name, mana=5):
    from app.engine.state import Spell
    sp = Spell(id=eng._new_spell_id(), name=name)
    eng.g.boards[board_idx].spell_hand[side].append(sp)
    eng.g.sides[side].mana = max(eng.g.sides[side].mana, mana)
    return sp.id


def cast(eng, board_idx, side, spell_id, **params):
    a = {"type": "cast_spell", "board": board_idx, "spell_id": spell_id}
    a.update(params)
    return eng.perform(side, a)
