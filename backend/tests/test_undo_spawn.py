import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from tests.helpers import tiny_game, add_unit, snapshot


def test_buy_and_spawn():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    src = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # has Spawn
    snapshot(eng)
    eng.g.first_turn = False
    r = eng.buy_unit(0, "Skeleton")
    uid = r["result"]["unit_id"]
    eng.spawn_unit(0, uid, (2, 1))
    u = eng.g.boards[0].units[uid]
    assert u.coord == (2, 1)
    assert u.fresh
    assert src.spawned_off


def test_spawn_requires_adjacency():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    eng.g.first_turn = False
    r = eng.buy_unit(0, "Skeleton")
    uid = r["result"]["unit_id"]
    with pytest.raises(Exception):
        eng.spawn_unit(0, uid, (3, 3))  # far from any spawn source


def test_undo_independent_moves():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    b = add_unit(eng, 0, "Skeleton", 1, (4, 4))
    snapshot(eng)
    eng.move_unit(0, a.id, (1, 0))
    eng.move_unit(0, b.id, (3, 4))
    # undo unit a's move; b should remain moved
    res = eng.undo_unit(0, a.id)
    assert res["ok"]
    assert res["cascade"] == 0
    aa = eng.g.boards[0].units[a.id]
    bb = eng.g.boards[0].units[b.id]
    assert aa.coord == (0, 0)
    assert bb.coord == (3, 4)


def test_undo_dependent_cascade():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    b = add_unit(eng, 0, "Skeleton", 1, (0, 1))
    snapshot(eng)
    eng.move_unit(0, a.id, (1, 0))   # a vacates (0,0)
    # b moves onto (0,0) which a vacated -- depends on a
    eng.move_unit(0, b.id, (0, 0))
    res = eng.undo_unit(0, a.id)
    assert res["ok"]
    # b's move depended on a vacating, so b should be dropped (cascade 1)
    assert res["cascade"] == 1
    aa = eng.g.boards[0].units[a.id]
    bb = eng.g.boards[0].units[b.id]
    assert aa.coord == (0, 0)
    assert bb.coord == (0, 1)  # back to start


def test_undo_attack_keeps_independent():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    enemy = add_unit(eng, 0, "Zombie", 2, (1, 0))
    b = add_unit(eng, 0, "Skeleton", 1, (4, 4))
    enemy2 = add_unit(eng, 0, "Zombie", 2, (3, 4))
    snapshot(eng)
    eng.attack(0, a.id, enemy.id)
    eng.attack(0, b.id, enemy2.id)
    res = eng.undo_unit(0, a.id)
    assert res["ok"]
    assert enemy.id in eng.g.boards[0].units    # restored
    assert enemy2.id not in eng.g.boards[0].units  # still dead


def test_undo_spawn_sends_back():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    src = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    snapshot(eng)
    eng.g.first_turn = False
    r = eng.buy_unit(0, "Skeleton")
    uid = r["result"]["unit_id"]
    eng.spawn_unit(0, uid, (2, 1))
    res = eng.undo_unit(0, uid)
    assert res["ok"]
    assert eng.g.boards[0].units[uid].coord is None  # back to reinforcements


def test_unbuy_refunds():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    eng.g.sides[1].souls = 10
    snapshot(eng)
    eng.g.first_turn = False
    r = eng.buy_unit(0, "Skeleton")  # cost 3
    uid = r["result"]["unit_id"]
    assert eng.g.sides[1].souls == 7
    res = eng.undo_actions(lambda rec: rec.kind == "buy" and rec.actor == uid)
    assert res["ok"]
    assert eng.g.sides[1].souls == 10
    assert uid not in eng.g.boards[0].units
