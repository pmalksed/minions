import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot
from app.engine.state import NetherToken


def give_token(eng, name, side=1):
    tok = NetherToken(name=name, owner=side, used=False)
    eng.g.tokens.append(tok)
    return len(eng.g.tokens) - 1


def use(eng, idx, side=1, **params):
    a = {"type": "use_token", "token": idx}
    a.update(params)
    return eng.perform(side, a)


def test_limbo():
    eng = tiny_game()
    idx = give_token(eng, "Limbo")
    snapshot(eng)
    eng.g.sides[1].souls = 0
    use(eng, idx)
    assert eng.g.sides[1].souls == 20


def test_mana_well():
    eng = tiny_game()
    idx = give_token(eng, "Mana Well")
    snapshot(eng)
    eng.g.sides[1].mana = 0
    use(eng, idx)
    assert eng.g.sides[1].mana == 2


def test_domination_vp():
    eng = tiny_game(num_boards=1)
    idx = give_token(eng, "Domination")
    snapshot(eng)
    use(eng, idx)
    assert eng.g.vp[1] == 1


def test_reinforce_free_unit():
    eng = tiny_game()
    eng.g.sides[1].teched = ["Skeleton"]
    idx = give_token(eng, "Reinforce")
    add_unit(eng, 0, "Skeleton", 1, (1, 1))
    snapshot(eng)
    eng.g.first_turn = False
    use(eng, idx)
    souls = eng.g.sides[1].souls
    eng.buy_unit(0, "Skeleton")  # should be free
    assert eng.g.sides[1].souls == souls


def test_zombies_rise():
    eng = tiny_game(num_boards=2)
    idx = give_token(eng, "Zombies Rise")
    snapshot(eng)
    use(eng, idx)
    for b in (0, 1):
        assert len(eng.g.boards[b].reinforcements(1)) == 2


def test_shadowlord_to_board():
    eng = tiny_game(num_boards=2)
    idx = give_token(eng, "Shadowlord")
    snapshot(eng)
    use(eng, idx, board=1)
    reinf = eng.g.boards[1].reinforcements(1)
    assert any(u.type == "Shadowlord" for u in reinf)


def test_treason_bans_unit():
    eng = tiny_game()
    idx = give_token(eng, "Treason")
    snapshot(eng)
    use(eng, idx, unit="Skeleton")
    assert eng.g.sides[2].banned_unit == "Skeleton"


def test_tech_lock():
    eng = tiny_game()
    idx = give_token(eng, "Tech Lock")
    snapshot(eng)
    ti = eng.g.tech_line[3].index
    use(eng, idx, tech_index=ti)
    assert 1 in eng.g.tech_line[3].tech_locked_by


def test_dark_ages_doubles_spell_cost():
    eng = tiny_game(num_boards=2)
    idx = give_token(eng, "Dark Ages")
    snapshot(eng)
    use(eng, idx)
    assert eng.g.sides[2].spell_cost_multiplier == 2.0


def test_secrets_halves():
    eng = tiny_game()
    idx = give_token(eng, "Secrets")
    snapshot(eng)
    use(eng, idx)
    assert eng.g.sides[1].spell_cost_multiplier == 0.5


def test_silence_draw_penalty():
    eng = tiny_game()
    idx = give_token(eng, "Silence")
    snapshot(eng)
    use(eng, idx)
    assert eng.g.sides[2].draw_penalty == 1


def test_lock_token():
    eng = tiny_game()
    idx = give_token(eng, "Lock")
    other = give_token(eng, "Limbo", side=2)
    snapshot(eng)
    use(eng, idx, target_token=other)
    assert eng.g.tokens[other].locked


def test_manipulate_swap():
    eng = tiny_game()
    idx = give_token(eng, "Manipulate")
    snapshot(eng)
    before = [eng.g.tech_line[5].name, eng.g.tech_line[6].name]
    use(eng, idx, pos=5)
    after = [eng.g.tech_line[5].name, eng.g.tech_line[6].name]
    assert after == [before[1], before[0]]


def test_token_used_flag_and_undo():
    eng = tiny_game()
    idx = give_token(eng, "Limbo")
    eng.g.sides[1].souls = 5
    snapshot(eng)
    use(eng, idx)
    assert eng.g.tokens[idx].used
    assert eng.g.sides[1].souls == 25
    res = eng.undo_actions(lambda r: r.kind == "use_token")
    assert res["ok"]
    assert not eng.g.tokens[idx].used
    assert eng.g.sides[1].souls == 5


def test_spellcraft_draws():
    eng = tiny_game(num_boards=2)
    eng.g.sides[1].deck = ["Fester"] * 10
    idx = give_token(eng, "Spellcraft")
    snapshot(eng)
    before = len(eng.g.sides[1].drawn_pool)
    use(eng, idx)
    assert len(eng.g.sides[1].drawn_pool) == before + 2


def test_penny_survives_undo_of_other_action():
    eng = tiny_game()
    from app.engine.state import NetherToken
    tok = NetherToken(name="Limbo", on_board=True, facing=1, pennies={1: 0, 2: 0})
    eng.g.tokens.append(tok)
    eng.g.sides[1].souls = 20
    f = add_unit(eng, 0, "Skeleton", 1, (0, 0))
    snapshot(eng)
    eng.set_penny(len(eng.g.tokens) - 1, 3)
    assert eng.g.tokens[-1].pennies[1] == 3
    assert eng.g.sides[1].souls == 17
    eng.move_unit(0, f.id, (1, 0))
    res = eng.undo_unit(0, f.id)
    assert res["ok"]
    assert eng.g.tokens[-1].pennies[1] == 3  # penny preserved through re-sim
    assert eng.g.sides[1].souls == 17


def test_nothing_new_restricts_opponent():
    eng = tiny_game()
    idx = give_token(eng, "Nothing New")
    snapshot(eng)
    use(eng, idx)
    assert eng.g.sides[2].spells_only_research is True


def test_nothing_new_blocks_cast_and_claim():
    from app.engine.state import Spell
    eng = tiny_game(num_boards=1)
    eng.g.sides[1].spells_only_research = True
    sp = Spell(id=eng._new_spell_id(), name="Fester")
    eng.g.boards[0].spell_hand[1].append(sp)
    pooled = Spell(id=eng._new_spell_id(), name="Shield")
    eng.g.sides[1].drawn_pool.append(pooled)
    add_unit(eng, 0, "Skeleton", 2, (2, 2)).damage = 1
    snapshot(eng)
    with pytest.raises(Exception):
        eng.claim_spell(0, pooled.id)
    with pytest.raises(Exception):
        eng.perform(1, {"type": "cast_spell", "board": 0, "spell_id": sp.id,
                        "target": [u for u in eng.g.boards[0].units.values() if u.owner == 2][0].id})
