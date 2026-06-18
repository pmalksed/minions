"""A dedicated behavioral test for every remaining spell (the ones not already
covered in test_spells.py). Catches regressions across the full spell set."""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot, give_spell, cast
from app.engine import stats


def test_mass_fester():
    eng = tiny_game(width=6, height=4)
    e1 = add_unit(eng, 0, "Skeleton", 2, (2, 0)); e1.damage = 1
    e2 = add_unit(eng, 0, "Skeleton", 2, (3, 0)); e2.damage = 1
    sid = give_spell(eng, 0, 1, "Mass Fester")
    snapshot(eng)
    cast(eng, 0, 1, sid, targets=[e1.id, e2.id])
    assert e1.damage == 2 and e2.damage == 2


def test_critical_hit():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2))
    sid = give_spell(eng, 0, 1, "Critical Hit")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id, amount=2)
    assert e.damage == 2


def test_wild_card_damage():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2)); e.damage = 1
    sid = give_spell(eng, 0, 1, "Wild Card")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id, choice="damage")
    assert e.damage == 2


def test_wild_card_unsummon():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2)); e.damage = 1
    sid = give_spell(eng, 0, 1, "Wild Card")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id, choice="unsummon")
    assert e.coord is None


def test_double_stumble_two_hexes():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2)); e.damage = 1
    sid = give_spell(eng, 0, 1, "Double Stumble")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id, dest=[2, 0])  # distance 2
    assert e.coord == (2, 0)


def test_trap_moves_and_damages():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2)); e.damage = 1
    sid = give_spell(eng, 0, 1, "Trap")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id, dest=[2, 1])
    assert e.coord == (2, 1) and e.damage == 2


def test_retreat_moves_friendly():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Retreat")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert f.coord == (1, 2) and f.has_attacked


def test_portal_swaps():
    eng = tiny_game()
    a = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    b = add_unit(eng, 0, "Witch", 1, (3, 3))
    sid = give_spell(eng, 0, 1, "Portal")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=a.id, target2=b.id)
    assert a.coord == (3, 3) and b.coord == (1, 1)


def test_nerf_reduces_attack_floor_one():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2))  # atk 5
    sid = give_spell(eng, 0, 1, "Nerf")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id)
    assert stats.attack_value(e) == ("num", 3)


def test_lumbering_spell():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Lumbering")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert stats.is_lumbering(f)


def test_persistent_spell():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Persistent")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert stats.is_persistent(f)


def test_spawn_spell_grants_spawn():
    eng = tiny_game()
    f = add_unit(eng, 0, "Witch", 1, (1, 1))  # no spawn normally
    sid = give_spell(eng, 0, 1, "Spawn")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert stats.has_spawn(f)


def test_wing_clip_removes_flying():
    eng = tiny_game()
    e = add_unit(eng, 0, "Gargoyle", 2, (2, 2))  # flying
    sid = give_spell(eng, 0, 1, "Wing Clip")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id)
    assert not stats.is_flying(e)


def test_absorb_nullifies_first_attack():
    eng = tiny_game()
    f = add_unit(eng, 0, "Vampire", 1, (1, 1))  # persistent so it survives
    sid = give_spell(eng, 0, 1, "Absorb")
    e = add_unit(eng, 0, "Skeleton", 2, (1, 2))
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    eng.g.current_side = 2
    snapshot(eng)
    eng.attack(0, e.id, f.id)
    assert f.damage == 0  # absorbed


def test_sticky_holds_enemy():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    e = add_unit(eng, 0, "Warg", 2, (1, 2))  # move 3
    sid = give_spell(eng, 0, 1, "Sticky")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    eng.g.current_side = 2
    snapshot(eng)
    with pytest.raises(Exception):
        eng.move_unit(0, e.id, (2, 2))


def test_soul_catcher_unsummons_instead_of_death():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # def 2
    sid = give_spell(eng, 0, 1, "Soul Catcher")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    # apply lethal damage via an enemy
    e = add_unit(eng, 0, "Skeleton", 2, (1, 2))
    eng.g.current_side = 2
    snapshot(eng)
    eng.attack(0, e.id, f.id)
    assert f.coord is None  # unsummoned, not dead
    assert f.id in eng.g.boards[0].units


def test_undying_resummons_at_full():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # def 2
    sid = give_spell(eng, 0, 1, "Undying")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    e = add_unit(eng, 0, "Skeleton", 2, (1, 2))
    eng.g.current_side = 2
    snapshot(eng)
    eng.attack(0, e.id, f.id)  # lethal
    assert f.id in eng.g.boards[0].units
    assert f.coord == (1, 1)
    assert f.damage == 0  # resummoned at full health


def test_impending_doom_destroys_at_end_of_owner_turn():
    eng = tiny_game()
    e = add_unit(eng, 0, "Skeleton", 2, (2, 2)); e.damage = 1
    sid = give_spell(eng, 0, 1, "Impending Doom")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id)
    assert any(de.kind == "impending_doom" for de in e.duration_effects)
    # end side 1, then end side 2 (e's owner) -> destroyed at end of side 2 turn
    eng.end_turn()  # side 2
    eng.end_turn()  # side 2's turn ends -> doom resolves
    assert e.id not in eng.g.boards[0].units


def test_into_the_void_unsummons():
    eng = tiny_game()
    f = add_unit(eng, 0, "Witch", 1, (1, 1))  # range 3
    e = add_unit(eng, 0, "Skeleton", 2, (3, 1))
    sid = give_spell(eng, 0, 1, "Into the Void")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, target2=e.id)
    assert e.coord is None


def test_cleave_extra_strike():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    e = add_unit(eng, 0, "Warg", 2, (1, 2))  # def 5
    sid = give_spell(eng, 0, 1, "Cleave")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, target2=e.id)
    assert e.damage == 1


def test_sunder_extra_strike():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    e = add_unit(eng, 0, "Warg", 2, (1, 2))  # def 5
    sid = give_spell(eng, 0, 1, "Sunder")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, target2=e.id)
    assert e.damage == 2


def test_unholy_might_unsummons_adjacent_to_necro():
    eng = tiny_game()
    nec = add_unit(eng, 0, "Necromancer", 1, (1, 1))
    e = add_unit(eng, 0, "Skeleton", 2, (1, 2))  # adjacent
    sid = give_spell(eng, 0, 1, "Unholy Might")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=e.id)
    assert e.coord is None


def test_whirlwind_terrain():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Whirlwind")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert eng.g.boards[0].modifiers["whirlwind"] == (1, 2)


def test_earthquake_terrain():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Earthquake")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert eng.g.boards[0].modifiers["earthquake"] == (1, 2)


def test_flood_terrain():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Flood")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, dest=[1, 2])
    assert eng.g.boards[0].modifiers["flood"] == (1, 2)


def test_terraform_chosen_terrain():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Terraform")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id, terrain="firestorm", dest=[1, 2])
    assert eng.g.boards[0].modifiers["firestorm"] == (1, 2)


def test_normalize_removes_terrain():
    eng = tiny_game()
    eng.g.boards[0].modifiers["firestorm"] = (3, 3)
    sid = give_spell(eng, 0, 1, "Normalize")
    snapshot(eng)
    cast(eng, 0, 1, sid, terrain="firestorm")
    assert "firestorm" not in eng.g.boards[0].modifiers


def test_blockade_blocks_hex():
    eng = tiny_game()
    sid = give_spell(eng, 0, 1, "Blockade")
    snapshot(eng)
    cast(eng, 0, 1, sid, dest=[2, 2])
    assert any(g.coord == (2, 2) for g in eng.g.boards[0].ghosts)


def test_raise_zombie_adds_reinforcement():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Raise Zombie")
    snapshot(eng)
    before = len(eng.g.boards[0].reinforcements(1))
    cast(eng, 0, 1, sid, target=f.id)
    assert len(eng.g.boards[0].reinforcements(1)) == before + 1


def test_lesser_spawn_grants_spawn():
    eng = tiny_game()
    f = add_unit(eng, 0, "Witch", 1, (1, 1))
    sid = give_spell(eng, 0, 1, "Lesser Spawn")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert stats.has_spawn(f)


def test_farspawn_effect():
    eng = tiny_game()
    f = add_unit(eng, 0, "Skeleton", 1, (1, 1))  # has spawn
    sid = give_spell(eng, 0, 1, "Farspawn")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert any(e.kind == "farspawn" for e in f.duration_effects)


def test_mana_well_unlimited():
    eng = tiny_game()
    sid = give_spell(eng, 0, 1, "Mana Well", mana=0)
    snapshot(eng)
    cast(eng, 0, 1, sid)
    assert eng.g.sides[1].unlimited_mana


def test_drain_raises_opponent_sorcery_cost():
    eng = tiny_game()
    sid = give_spell(eng, 0, 1, "Drain", mana=0)  # cantrip
    snapshot(eng)
    cast(eng, 0, 1, sid)
    assert eng.g.sides[2].extra_sorcery_cost == 1


def test_stored_strength_gives_mana():
    eng = tiny_game()
    eng.g.sides[1].mana = 0
    sid = give_spell(eng, 0, 1, "Stored Strength", mana=0)
    snapshot(eng)
    cast(eng, 0, 1, sid)
    assert eng.g.sides[1].mana == 2


def test_undead_fortitude_buffs_zombies():
    eng = tiny_game()
    z = add_unit(eng, 0, "Zombie", 1, (1, 1))  # def 1
    sid = give_spell(eng, 0, 1, "Undead Fortitude")
    snapshot(eng)
    cast(eng, 0, 1, sid)
    assert stats.effective_defense(z) == 2


def test_steal_takes_opponent_card():
    eng = tiny_game()
    from app.engine.state import Spell
    opp_card = Spell(id=eng._new_spell_id(), name="Fester")
    eng.g.boards[0].spell_hand[2].append(opp_card)
    sid = give_spell(eng, 0, 1, "Steal")
    snapshot(eng)
    cast(eng, 0, 1, sid)
    assert any(s.name == "Fester" for s in eng.g.boards[0].spell_hand[1])
    assert len(eng.g.boards[0].spell_hand[2]) == 0


def test_repeat_returns_played_spell():
    eng = tiny_game()
    eng.g.sides[1].discard.append("Fester")  # a spell "played this turn"
    sid = give_spell(eng, 0, 1, "Repeat")
    snapshot(eng)
    cast(eng, 0, 1, sid, spell_name="Fester")
    assert any(s.name == "Fester" for s in eng.g.boards[0].spell_hand[1])


def test_persistent_cannot_blink_keyword():
    eng = tiny_game()
    s = add_unit(eng, 0, "Sorcerer", 1, (1, 1))  # persistent + blink
    snapshot(eng)
    with pytest.raises(Exception):
        eng.blink_ability(0, s.id)  # persistent can't blink to reinforcements
    assert s.coord == (1, 1)


def test_blink_spell_on_persistent_deals_damage():
    eng = tiny_game()
    f = add_unit(eng, 0, "Warg", 1, (1, 1))  # persistent, def 5
    sid = give_spell(eng, 0, 1, "Blink")
    snapshot(eng)
    cast(eng, 0, 1, sid, target=f.id)
    assert f.coord == (1, 1)  # not returned
    assert f.damage == 1      # took 1 damage instead
    assert not any(g.coord == (1, 1) for g in eng.g.boards[0].ghosts)


def test_blink_keyword_nonpersistent_works():
    eng = tiny_game()
    h = add_unit(eng, 0, "Horror", 1, (1, 1))  # blink, NOT persistent
    snapshot(eng)
    eng.blink_ability(0, h.id)
    assert h.coord is None  # returned to reinforcements
