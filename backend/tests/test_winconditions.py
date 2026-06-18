import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot
from app.engine.game import new_game, VP_TO_WIN
from app.engine.state import GRAVEYARD


def test_vp_thresholds():
    assert VP_TO_WIN[1] == 1
    assert VP_TO_WIN[2] == 2
    assert VP_TO_WIN[4] == 3
    assert VP_TO_WIN[8] == 5
    assert VP_TO_WIN[10] == 6


def test_resign_gives_opponent_vp():
    eng = tiny_game(num_boards=1)
    # give side 1 a necromancer so reset works; tiny_game has none. Add necros.
    add_unit(eng, 0, "Necromancer", 1, (0, 0))
    add_unit(eng, 0, "Necromancer", 2, (4, 4))
    snapshot(eng)
    eng.resign_board(0)
    eng.end_turn()
    assert eng.g.vp[2] == 1  # opponent of resigner
    # vp_to_win is 1 -> game over
    assert eng.g.phase == "gameover"
    assert eng.g.winner == 2


def test_necromancer_kill_gives_vp():
    eng = tiny_game(num_boards=2)
    for b in (0, 1):
        add_unit(eng, b, "Necromancer", 1, (0, 0))
        add_unit(eng, b, "Necromancer", 2, (4, 4))
    a = add_unit(eng, 0, "Skeleton", 1, (3, 4))  # atk 5, range 1
    nec2 = eng.g.boards[0].necromancer(2)
    nec2.damage = 5  # def 7; 5+5 kills (skull is immune, so use damage)
    snapshot(eng)
    eng.g.boards[0].necromancer(2).damage = 5
    eng.attack(0, a.id, eng.g.boards[0].necromancer(2).id)
    assert eng.g.boards[0].ended_reason == "necromancer_killed"
    eng.end_turn()
    assert eng.g.vp[1] == 1


def test_graveyard_auto_win():
    # 8 graveyards controlled at start of turn -> auto win that board
    terr = {}
    coords = [(q, 0) for q in range(8)]
    eng = tiny_game(width=10, height=3, terrain={c: GRAVEYARD for c in coords}, num_boards=2)
    for b in (0, 1):
        add_unit(eng, b, "Necromancer", 1, (0, 2))
        add_unit(eng, b, "Necromancer", 2, (9, 2))
    # place 8 side-1 units on graveyards of board 0
    for i, c in enumerate(coords):
        add_unit(eng, 0, "Skeleton", 1, c)
    snapshot(eng)
    # end side 1 turn -> side 2's turn begins -> check graveyard wins is for current side (2)
    # We need side 1 to have 8 graveyards at START of side 1's turn. Simulate by
    # ending side 2 turn so it comes back to side 1.
    eng.end_turn()  # now side 2
    eng.end_turn()  # back to side 1 -> start-of-turn graveyard check
    assert eng.g.vp[1] >= 1


def test_income_with_graveyards_and_necro():
    eng = tiny_game(num_boards=1, terrain={(1, 1): GRAVEYARD})
    add_unit(eng, 0, "Necromancer", 1, (0, 0))  # +1 soul
    add_unit(eng, 0, "Skeleton", 1, (1, 1))     # on graveyard +1
    eng.g.sides[1].souls = 0
    snapshot(eng)
    eng._collect_income(1)
    # base 2 + 1 graveyard + 1 necro = 4
    assert eng.g.sides[1].souls == 4
