"""Tests that exercise the perform() dispatch layer used by the HTTP API,
including team-permission gating and combat through the public path."""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot


def test_perform_rejects_wrong_team():
    eng = tiny_game()
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.perform(2, {"type": "move", "board": 0, "unit": u.id, "dest": [1, 0]})


def test_perform_move_attack_undo_cycle():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    enemy = add_unit(eng, 0, "Zombie", 2, (2, 0))
    snapshot(eng)
    eng.perform(1, {"type": "move", "board": 0, "unit": a.id, "dest": [1, 0]})
    assert eng.g.boards[0].units[a.id].coord == (1, 0)
    # now adjacent -> attack
    eng.perform(1, {"type": "attack", "board": 0, "unit": a.id, "target": enemy.id})
    assert enemy.id not in eng.g.boards[0].units
    # undo the whole unit's turn -> move and attack reverted, enemy restored
    res = eng.perform(1, {"type": "undo_unit", "board": 0, "unit": a.id})
    assert res["ok"]
    assert eng.g.boards[0].units[a.id].coord == (0, 0)
    assert enemy.id in eng.g.boards[0].units


def test_perform_flurry_amount():
    eng = tiny_game()
    a = add_unit(eng, 0, "Imp", 1, (1, 1))  # atk 4 flurry
    d1 = add_unit(eng, 0, "Zombie", 2, (2, 1))
    d2 = add_unit(eng, 0, "Zombie", 2, (1, 2))
    snapshot(eng)
    eng.perform(1, {"type": "attack", "board": 0, "unit": a.id, "target": d1.id, "amount": 1})
    eng.perform(1, {"type": "attack", "board": 0, "unit": a.id, "target": d2.id, "amount": 1})
    assert d1.id not in eng.g.boards[0].units
    assert d2.id not in eng.g.boards[0].units


def test_perform_unknown_action():
    eng = tiny_game()
    snapshot(eng)
    with pytest.raises(Exception):
        eng.perform(1, {"type": "frobnicate"})
