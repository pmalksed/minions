import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot
from app.engine.state import WATER, GRAVEYARD


def with_mod(modtype, coord=(1, 0)):
    eng = tiny_game()
    eng.g.boards[0].modifiers[modtype] = coord
    return eng


def test_firestorm_blocks_low_defense():
    eng = with_mod("firestorm")
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))  # def 2 < 4
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))


def test_firestorm_allows_high_defense():
    eng = with_mod("firestorm")
    u = add_unit(eng, 0, "Gargoyle", 1, (0, 0))  # def 4
    snapshot(eng)
    assert eng.move_unit(0, u.id, (1, 0))["ok"]


def test_whirlwind_persistent_only():
    eng = with_mod("whirlwind")
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))  # not persistent
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))
    eng2 = with_mod("whirlwind")
    p = add_unit(eng2, 0, "Warg", 1, (0, 0))  # persistent
    snapshot(eng2)
    assert eng2.move_unit(0, p.id, (1, 0))["ok"]


def test_earthquake_movement_two():
    eng = with_mod("earthquake")
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))  # move 1
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))
    eng2 = with_mod("earthquake")
    s = add_unit(eng2, 0, "Spectre", 1, (0, 0))  # move 2 flying
    snapshot(eng2)
    assert eng2.move_unit(0, s.id, (1, 0))["ok"]


def test_flood_flying_only():
    eng = with_mod("flood")
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))
    eng2 = with_mod("flood")
    f = add_unit(eng2, 0, "Gargoyle", 1, (0, 0))  # flying
    snapshot(eng2)
    assert eng2.move_unit(0, f.id, (1, 0))["ok"]


def test_water_only_flying():
    eng = tiny_game(terrain={(1, 0): WATER})
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))


def test_range_two_attack():
    eng = tiny_game()
    a = add_unit(eng, 0, "Witch", 1, (0, 0))  # range 3
    d = add_unit(eng, 0, "Zombie", 2, (3, 0))
    snapshot(eng)
    assert eng.attack(0, a.id, d.id)["ok"]


def test_range_one_cannot_reach_two():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))  # range 1
    d = add_unit(eng, 0, "Zombie", 2, (2, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.attack(0, a.id, d.id)
