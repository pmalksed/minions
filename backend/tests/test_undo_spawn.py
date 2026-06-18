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


def test_undo_large_cascade_needs_confirm():
    # A chain where undoing the first move cascades to 3 dependent moves.
    eng = tiny_game(width=6, height=3)
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    b = add_unit(eng, 0, "Skeleton", 1, (1, 0))
    c = add_unit(eng, 0, "Skeleton", 1, (2, 0))
    d = add_unit(eng, 0, "Skeleton", 1, (3, 0))
    snapshot(eng)
    eng.move_unit(0, a.id, (0, 1))   # frees (0,0)
    eng.move_unit(0, b.id, (0, 0))   # depends on a
    eng.move_unit(0, c.id, (1, 0))   # depends on b
    eng.move_unit(0, d.id, (2, 0))   # depends on c
    res = eng.undo_unit(0, a.id)     # should cascade to b,c,d (>2) -> needs confirm
    assert not res["ok"]
    assert res.get("needs_confirm")
    assert res["cascade"] >= 3
    # state unchanged because we didn't confirm
    assert eng.g.boards[0].units[b.id].coord == (0, 0)
    # now confirm
    res2 = eng.undo_unit(0, a.id, confirm=True)
    assert res2["ok"]
    assert eng.g.boards[0].units[a.id].coord == (0, 0)
    assert eng.g.boards[0].units[b.id].coord == (1, 0)
    assert eng.g.boards[0].units[c.id].coord == (2, 0)
    assert eng.g.boards[0].units[d.id].coord == (3, 0)


def test_undo_early_buy_keeps_later_spawn():
    # Buying X, then buying Y and spawning Y. Undoing buy-X must NOT drop the
    # independent spawn of Y (IDs must stay stable across re-simulation).
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    eng.g.sides[1].souls = 20
    src = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # spawn source
    eng.g.first_turn = False
    snapshot(eng)
    rx = eng.buy_unit(0, "Skeleton")   # X
    ry = eng.buy_unit(0, "Skeleton")   # Y
    yid = ry["result"]["unit_id"]
    eng.spawn_unit(0, yid, (2, 1))     # spawn Y
    assert eng.g.boards[0].units[yid].coord == (2, 1)
    # undo the FIRST buy (X)
    res = eng.undo_actions(lambda r: r.kind == "buy" and r.result.get("unit_id") == rx["result"]["unit_id"])
    assert res["ok"]
    assert res["cascade"] == 0  # spawn of Y must survive
    assert yid in eng.g.boards[0].units
    assert eng.g.boards[0].units[yid].coord == (2, 1)


def test_right_click_reinforcement_unbuys():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    eng.g.sides[1].souls = 10
    eng.g.first_turn = False
    snapshot(eng)
    r = eng.buy_unit(0, "Skeleton")  # cost 3 -> in reinforcements
    uid = r["result"]["unit_id"]
    assert eng.g.sides[1].souls == 7
    res = eng.undo_unit(0, uid)  # right-click reinforcement = un-buy
    assert res["ok"]
    assert eng.g.sides[1].souls == 10
    assert uid not in eng.g.boards[0].units


def test_right_click_starting_reinforcement_noop():
    eng = tiny_game()
    # a reinforcement not bought this turn
    z = add_unit(eng, 0, "Zombie", 1, None)
    snapshot(eng)
    res = eng.undo_unit(0, z.id)  # nothing to undo
    assert not res["ok"]
    assert z.id in eng.g.boards[0].units


def test_right_click_onboard_does_not_unbuy():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    eng.g.sides[1].souls = 10
    src = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    eng.g.first_turn = False
    snapshot(eng)
    r = eng.buy_unit(0, "Skeleton")
    uid = r["result"]["unit_id"]
    eng.spawn_unit(0, uid, (2, 1))
    # right-click the on-board unit -> undoes spawn (back to reinforcements), NOT the buy
    res = eng.undo_unit(0, uid)
    assert res["ok"]
    assert eng.g.boards[0].units[uid].coord is None  # back in reinforcements, still bought
    assert eng.g.sides[1].souls == 7


def test_spawn_source_cannot_attack():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    src = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # spawn source, atk 5
    enemy = add_unit(eng, 0, "Zombie", 2, (1, 2))  # adjacent
    eng.g.first_turn = False
    snapshot(eng)
    r = eng.buy_unit(0, "Skeleton")
    uid = r["result"]["unit_id"]
    eng.spawn_unit(0, uid, (2, 1))  # spawns off src
    assert src.spawned_off
    with pytest.raises(Exception):
        eng.attack(0, src.id, enemy.id)  # spawned-off source cannot attack
