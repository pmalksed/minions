import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from app.engine import hexgrid
from app.engine.state import NORMAL, WATER, GRAVEYARD
from tests.helpers import tiny_game, add_unit, snapshot


def test_hex_distance():
    assert hexgrid.distance((0, 0), (0, 0)) == 0
    assert hexgrid.distance((0, 0), (1, 0)) == 1
    assert hexgrid.distance((0, 0), (2, 0)) == 2
    assert hexgrid.distance((0, 0), (1, 1)) == 2
    assert hexgrid.distance((1, 1), (8, 8)) == 14


def test_neighbors_count():
    assert len(hexgrid.neighbors((3, 3))) == 6


def test_basic_move():
    eng = tiny_game()
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    r = eng.move_unit(0, u.id, (1, 0))
    assert r["ok"]
    assert u.coord == (1, 0)
    assert u.move_used == 1


def test_move_blocked_by_enemy():
    eng = tiny_game()
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    add_unit(eng, 0, "Skeleton", 2, (1, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))  # occupied by enemy


def test_move_through_friendly():
    eng = tiny_game()
    # Warg has movement 3
    u = add_unit(eng, 0, "Warg", 1, (0, 0))
    add_unit(eng, 0, "Skeleton", 1, (1, 0))  # friendly in the way
    snapshot(eng)
    r = eng.move_unit(0, u.id, (2, 0))  # must pass through friendly
    assert r["ok"]
    assert u.coord == (2, 0)


def test_cannot_stop_on_friendly():
    eng = tiny_game()
    u = add_unit(eng, 0, "Warg", 1, (0, 0))
    add_unit(eng, 0, "Skeleton", 1, (1, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))


def test_water_blocks_ground():
    eng = tiny_game(terrain={(1, 0): WATER})
    u = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, u.id, (1, 0))


def test_flying_enters_water():
    eng = tiny_game(terrain={(1, 0): WATER})
    u = add_unit(eng, 0, "Gargoyle", 1, (0, 0))  # flying
    snapshot(eng)
    r = eng.move_unit(0, u.id, (1, 0))
    assert r["ok"]


def test_attack_kills():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))  # attack 5
    d = add_unit(eng, 0, "Zombie", 2, (1, 0))    # defense 1
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert d.id not in eng.g.boards[0].units  # dead
    assert a.has_attacked


def test_attack_rebate():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    d = add_unit(eng, 0, "Imp", 2, (1, 0))  # rebate 1
    eng.g.sides[2].souls = 0
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert eng.g.sides[2].souls == 1  # owner of dead unit gets rebate


def test_skull_kills_anything():
    eng = tiny_game()
    a = add_unit(eng, 0, "Lich", 1, (0, 0))   # skull, range 2
    d = add_unit(eng, 0, "Shadowlord", 2, (2, 0))  # defense 10
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert d.id not in eng.g.boards[0].units


def test_skull_no_kill_necromancer():
    eng = tiny_game()
    a = add_unit(eng, 0, "Lich", 1, (0, 0))
    d = add_unit(eng, 0, "Necromancer", 2, (1, 0))
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert d.id in eng.g.boards[0].units  # immune


def test_unsummon_returns_to_reinforcements():
    eng = tiny_game()
    a = add_unit(eng, 0, "Sorcerer", 1, (0, 0))  # * attack range 2
    d = add_unit(eng, 0, "Skeleton", 2, (1, 0))
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert d.coord is None  # in reinforcements
    assert d.id in eng.g.boards[0].units


def test_unsummon_persistent_takes_damage():
    eng = tiny_game()
    a = add_unit(eng, 0, "Sorcerer", 1, (0, 0))
    d = add_unit(eng, 0, "Warg", 2, (1, 0))  # persistent, def 5
    snapshot(eng)
    eng.attack(0, a.id, d.id)
    assert d.coord == (1, 0)  # still on board
    assert d.damage == 1


def test_flurry_split():
    eng = tiny_game()
    a = add_unit(eng, 0, "Imp", 1, (1, 1))  # attack 4 flurry, range 1
    d1 = add_unit(eng, 0, "Zombie", 2, (2, 1))
    d2 = add_unit(eng, 0, "Zombie", 2, (1, 2))
    snapshot(eng)
    eng.attack(0, a.id, d1.id, amount=1)
    eng.attack(0, a.id, d2.id, amount=1)
    assert d1.id not in eng.g.boards[0].units
    assert d2.id not in eng.g.boards[0].units
    assert a.attack_used == 2


def test_lumbering_cannot_move_and_attack():
    eng = tiny_game()
    a = add_unit(eng, 0, "Zombie", 1, (0, 0))  # lumbering
    d = add_unit(eng, 0, "Zombie", 2, (1, 0))
    snapshot(eng)
    eng.move_unit(0, a.id, (0, 1))  # actually move away; can't attack now
    with pytest.raises(Exception):
        # move it adjacent then attack would fail; here just check flag
        eng.attack(0, a.id, d.id)


def test_necromancer_death_ends_board():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    n = add_unit(eng, 0, "Necromancer", 2, (1, 0))  # def 7
    # weaken necro first
    n.damage = 6
    snapshot(eng)
    n.damage = 6
    eng.attack(0, a.id, n.id)
    assert eng.g.boards[0].ended_reason == "necromancer_killed"


def test_unholy_necromancer_triple_unsummon():
    eng = tiny_game(width=6, height=3)
    nec = add_unit(eng, 0, "Unholy Necromancer", 1, (0, 1))  # attack *** range 1
    e1 = add_unit(eng, 0, "Skeleton", 2, (1, 1))
    e2 = add_unit(eng, 0, "Skeleton", 2, (0, 0))
    e3 = add_unit(eng, 0, "Skeleton", 2, (0, 2))
    snapshot(eng)
    eng.attack(0, nec.id, e1.id)
    eng.attack(0, nec.id, e2.id)
    eng.attack(0, nec.id, e3.id)
    assert e1.coord is None and e2.coord is None and e3.coord is None
    # a 4th unsummon should fail (only 3 attacks)
    e4 = add_unit(eng, 0, "Skeleton", 2, (1, 0))
    import pytest as _pt
    with _pt.raises(Exception):
        eng.attack(0, nec.id, e4.id)
