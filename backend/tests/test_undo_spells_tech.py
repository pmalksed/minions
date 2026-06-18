import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot
from app.engine.state import Spell


def pool_spell(eng, side, name):
    sp = Spell(id=eng._new_spell_id(), name=name)
    eng.g.sides[side].drawn_pool.append(sp)
    return sp.id


def test_undo_claim_spell():
    eng = tiny_game(num_boards=2)
    sid = pool_spell(eng, 1, "Fester")
    pool_spell(eng, 1, "Shield")  # keep enough to reserve for 2 boards
    pool_spell(eng, 1, "Stumble")
    snapshot(eng)
    eng.claim_spell(0, sid)
    assert any(s.id == sid for s in eng.g.boards[0].spell_hand[1])
    res = eng.undo_actions(lambda r: r.kind == "claim_spell")
    assert res["ok"]
    assert not any(s.id == sid for s in eng.g.boards[0].spell_hand[1])
    assert any(s.id == sid for s in eng.g.sides[1].drawn_pool)


def test_undo_place_and_tech():
    eng = tiny_game(num_boards=1)
    # need extra spells beyond reservation (1 board reserves 1)
    s1 = pool_spell(eng, 1, "Fester")
    s2 = pool_spell(eng, 1, "Shield")
    s3 = pool_spell(eng, 1, "Stumble")
    tc = eng.g.tech_line[0]
    snapshot(eng)
    eng.place_spell_under_tech(s1)
    assert tc.spells_under[1] == 1
    eng.tech_to(tc.index, s2)
    assert tc.teched_by == 1
    # undo the tech
    res = eng.undo_actions(lambda r: r.kind == "tech_to")
    assert res["ok"]
    assert eng.g.tech_line[0].teched_by is None
    # the place is still applied
    assert eng.g.tech_line[0].spells_under[1] == 1


def test_undo_buy_spell_refunds():
    eng = tiny_game(num_boards=1)
    eng.g.sides[1].deck = ["Fester"] * 5
    eng.g.sides[1].souls = 10
    snapshot(eng)
    eng.buy_spell()  # cost 4*1 = 4
    assert eng.g.sides[1].souls == 6
    res = eng.undo_actions(lambda r: r.kind == "buy_spell")
    assert res["ok"]
    assert eng.g.sides[1].souls == 10


def test_undo_discard_for_mana():
    eng = tiny_game(num_boards=1)
    sp = Spell(id=eng._new_spell_id(), name="Fester")
    eng.g.boards[0].spell_hand[1].append(sp)
    eng.g.sides[1].mana = 0
    snapshot(eng)
    eng.discard_for_mana(0, sp.id)
    assert eng.g.sides[1].mana == 1
    res = eng.undo_actions(lambda r: r.kind == "discard_for_mana")
    assert res["ok"]
    assert eng.g.sides[1].mana == 0
    assert any(s.id == sp.id for s in eng.g.boards[0].spell_hand[1])
