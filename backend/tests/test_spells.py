import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot, give_spell, cast
from app.engine.stats import effective_defense, effective_movement, attack_value, effective_range, can_attack, has_ward


def setup(enemy_type="Skeleton", enemy_coord=(2, 2), dmg=0):
    eng = tiny_game()
    snapshot(eng)
    e = add_unit(eng, 0, enemy_type, 2, enemy_coord)
    e.damage = dmg
    return eng, e


def test_fester():
    eng, e = setup(dmg=1)
    sid = give_spell(eng, 0, 1, "Fester")
    cast(eng, 0, 1, sid, target=e.id)
    assert e.damage == 2


def test_fester_requires_damaged():
    eng, e = setup(dmg=0)
    sid = give_spell(eng, 0, 1, "Fester")
    with pytest.raises(Exception):
        cast(eng, 0, 1, sid, target=e.id)


def test_dismember_kills():
    eng, e = setup("Zombie", dmg=0)
    e.damage = 1  # zombie def 1 already dead? def 1, dmg1 -> would be dead. use skeleton
    eng, e = setup("Skeleton", dmg=1)  # def 2
    sid = give_spell(eng, 0, 1, "Dismember")
    cast(eng, 0, 1, sid, target=e.id)
    assert e.id not in eng.g.boards[0].units


def test_unsummon():
    eng, e = setup("Skeleton", dmg=1)
    sid = give_spell(eng, 0, 1, "Unsummon")
    cast(eng, 0, 1, sid, target=e.id)
    assert e.coord is None


def test_shield_doubles_defense():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # def 2
    sid = give_spell(eng, 0, 1, "Shield")
    cast(eng, 0, 1, sid, target=f.id)
    assert effective_defense(f) == 4
    assert has_ward(f)


def test_weaken_reduces_attack():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # atk 5
    sid = give_spell(eng, 0, 1, "Weaken")
    cast(eng, 0, 1, sid, target=f.id)
    assert attack_value(f) == ("num", 4)


def test_freeze_ray_prevents_attack():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Freeze Ray")
    cast(eng, 0, 1, sid, target=f.id)
    assert not can_attack(f)


def test_shackle_reduces_movement_range():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Warg", 1, (1, 1))  # move 3
    sid = give_spell(eng, 0, 1, "Shackle")
    cast(eng, 0, 1, sid, target=f.id)
    assert effective_movement(f) == 1


def test_stumble_moves():
    eng, e = setup("Skeleton", (2, 2), dmg=1)
    sid = give_spell(eng, 0, 1, "Stumble")
    cast(eng, 0, 1, sid, target=e.id, dest=[2, 1])
    assert e.coord == (2, 1)


def test_mana_cost_sorcery():
    eng, e = setup("Skeleton", dmg=1)
    eng.g.sides[1].mana = 0
    sid = give_spell(eng, 0, 1, "Dismember", mana=0)
    with pytest.raises(Exception):
        cast(eng, 0, 1, sid, target=e.id)  # sorcery needs 1 mana


def test_cantrip_gives_mana():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    eng.g.sides[1].mana = 0
    sid = give_spell(eng, 0, 1, "Protection", mana=0)  # cantrip
    cast(eng, 0, 1, sid, target=f.id)
    assert eng.g.sides[1].mana == 1
    assert effective_defense(f) == 5


def test_ward_costs_extra_mana():
    eng = tiny_game()
    snapshot(eng)
    e = add_unit(eng, 0, "Gargoyle", 2, (2, 2))  # has ward
    eng.g.sides[1].mana = 0
    sid = give_spell(eng, 0, 1, "Shackle", mana=1)  # not sorcery/cantrip; ward => cost 1
    cast(eng, 0, 1, sid, target=e.id)
    assert eng.g.sides[1].mana == 0


def test_firestorm_terrain():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Firestorm")
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert eng.g.boards[0].modifiers["firestorm"] == (1, 2)


def test_reposition_leaves_ghost():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Reposition")
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert f.coord == (1, 2)
    assert any(g.coord == (1, 1) for g in eng.g.boards[0].ghosts)
    assert f.has_attacked


def test_thorns_retaliates():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Vampire", 1, (1, 1))  # def 6 persistent
    sid = give_spell(eng, 0, 1, "Thorns")
    cast(eng, 0, 1, sid, target=f.id)
    enemy = add_unit(eng, 0, "Skeleton", 2, (1, 2))  # adjacent, def 2
    # switch to side 2 to attack
    eng.g.current_side = 2
    snapshot(eng)
    # re-add thorns since snapshot reset? No: snapshot copies current state incl effect
    eng.attack(0, enemy.id, f.id)
    assert enemy.damage == 1  # thorns dealt 1 back


def test_blink_spell_to_reinforcements():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Blink")
    cast(eng, 0, 1, sid, target=f.id)
    assert f.coord is None
    assert any(g.coord == (1, 1) for g in eng.g.boards[0].ghosts)


def test_undo_spell_cast():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2))
    e.damage = 1
    sid = give_spell(eng, 0, 1, "Fester")
    snapshot(eng)  # enemy + spell present at snapshot for re-sim
    cast(eng, 0, 1, sid, target=e.id)
    assert e.damage == 2
    # undo the cast
    res = eng.undo_actions(lambda r: r.kind == "cast_spell")
    assert res["ok"]
    assert eng.g.boards[0].units[e.id].damage == 1  # restored
    # spell back in hand
    assert any(s.id == sid for s in eng.g.boards[0].spell_hand[1])


def test_counterattack_deals_back():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Vampire", 1, (1, 1))  # atk 2, def 6 persistent
    sid = give_spell(eng, 0, 1, "Counterattack")
    cast(eng, 0, 1, sid, target=f.id)
    enemy = add_unit(eng, 0, "Warg", 2, (1, 2))  # atk 1, def 5
    eng.g.current_side = 2
    snapshot(eng)
    eng.attack(0, enemy.id, f.id)
    assert enemy.damage == 2  # counterattack dealt vampire's attack (2) back


def test_taunt_forces_target():
    eng = tiny_game()
    snapshot(eng)
    taunter = add_unit(eng, 0, "Vampire", 1, (1, 1))
    other = add_unit(eng, 0, "Skeleton", 1, (2, 1))
    sid = give_spell(eng, 0, 1, "Taunt")
    cast(eng, 0, 1, sid, target=taunter.id)
    enemy = add_unit(eng, 0, "Skeleton", 2, (1, 2))  # adjacent to taunter
    eng.g.current_side = 2
    snapshot(eng)
    with pytest.raises(Exception):
        eng.attack(0, enemy.id, other.id)  # must hit taunter


def test_force_back_blocks_attack():
    eng, e = setup("Skeleton", (2, 2), dmg=1)
    sid = give_spell(eng, 0, 1, "Force Back")
    cast(eng, 0, 1, sid, target=e.id, dest=[2, 1])
    assert e.coord == (2, 1)
    # side 1 can't attack it now
    a = add_unit(eng, 0, "Skeleton", 1, (2, 0))
    snapshot(eng)
    # reapply force back effect lost by snapshot? it persists on unit in snapshot copy
    with pytest.raises(Exception):
        eng.attack(0, a.id, e.id)


def test_protection_adds_defense():
    eng = tiny_game()
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # def 2
    sid = give_spell(eng, 0, 1, "Protection")
    cast(eng, 0, 1, sid, target=f.id)
    assert effective_defense(f) == 5


def test_ray_of_enfeeblement_sets_attack_one():
    eng = tiny_game()
    snapshot(eng)
    e = add_unit(eng, 0, "Shadowlord", 2, (2, 2))  # atk 7
    sid = give_spell(eng, 0, 1, "Ray of Enfeeblement")
    cast(eng, 0, 1, sid, target=e.id)
    assert attack_value(e) == ("num", 1)


def test_teleport_two_hexes():
    eng = tiny_game(width=7, height=7)
    snapshot(eng)
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Teleport")
    cast(eng, 0, 1, sid, target=f.id, dest=[3, 1])
    assert f.coord == (3, 1)
    assert f.has_attacked
