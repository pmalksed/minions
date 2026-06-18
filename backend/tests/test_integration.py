"""Small full-cycle integration tests on tiny boards."""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from app.engine.game import new_game


def test_full_game_setup():
    eng = new_game("itest", num_boards=2, seed=11)
    g = eng.g
    # each board: necromancer + 6 zombies per side, +1 reinforcement zombie
    for b in g.boards:
        for s in (1, 2):
            on = b.units_on_board(s)
            assert b.necromancer(s) is not None
            zombies = [u for u in on if u.type == "Zombie"]
            assert len(zombies) == 6
            assert len(b.reinforcements(s)) == 1  # starting extra zombie
    # second player starts with +6/board
    assert g.sides[2].souls == 12
    assert g.sides[1].souls == 0
    # first player drew N+1 spells
    assert len(g.sides[1].drawn_pool) == 3
    assert g.first_turn
    assert g.current_side == 1


def test_first_turn_no_spawn():
    eng = new_game("itest2", num_boards=1, seed=3)
    g = eng.g
    b = g.boards[0]
    g.sides[1].souls += 10
    r = eng.buy_unit(0, "Zombie")
    uid = r["result"]["unit_id"]
    # find any empty hex adjacent to a friendly spawn source
    import app.engine.hexgrid as hx
    dest = _free_spawn_hex(eng, b, 1)
    with pytest.raises(Exception):
        eng.spawn_unit(0, uid, dest)


def _free_spawn_hex(eng, b, side):
    import app.engine.hexgrid as hx
    from app.engine import stats
    for u in b.units_on_board(side):
        if not stats.has_spawn(u):
            continue
        for nb in hx.neighbors(u.coord):
            if hx.in_diamond(nb, b.width, b.height) and b.occupant(nb) is None \
               and b.terrain_at(nb) == "normal":
                return nb
    return None


def test_turn_cycle_income_and_alternation():
    eng = new_game("itest3", num_boards=1, seed=4)
    g = eng.g
    assert g.current_side == 1
    eng.end_turn()
    assert g.current_side == 2
    assert not g.first_turn
    s2_souls_before = g.sides[2].souls
    eng.end_turn()
    assert g.current_side == 1
    # side 2 collected income (base 2 + necro 1 = 3 on 1 board)
    assert g.sides[2].souls == s2_souls_before + 3


def test_spawn_on_later_turn():
    eng = new_game("itest4", num_boards=1, seed=8)
    g = eng.g
    eng.end_turn()  # side 2
    eng.end_turn()  # back to side 1, not first turn
    b = g.boards[0]
    g.sides[1].souls += 10
    r = eng.buy_unit(0, "Zombie")
    uid = r["result"]["unit_id"]
    dest = _free_spawn_hex(eng, b, 1)
    eng.spawn_unit(0, uid, dest)
    u = b.units[uid]
    assert u.coord == dest
    assert u.fresh
    # fresh unit cannot move
    with pytest.raises(Exception):
        eng.move_unit(0, uid, b.necromancer(1).coord)


def test_persistence_roundtrip_midgame():
    from app.engine import serialize
    eng = new_game("itest5", num_boards=2, seed=2)
    eng.end_turn()
    text = serialize.dump_engine(eng)
    eng2 = serialize.load_engine(text)
    assert eng2.g.current_side == eng.g.current_side
    assert eng2.g.turn_number == eng.g.turn_number
    # can continue playing after reload
    eng2.end_turn()
    assert eng2.g.current_side == 1


def test_unit_spawns_terrain():
    from tests.helpers import tiny_game, add_unit, snapshot
    eng = tiny_game(num_boards=1)
    g = add_unit(eng, 0, "Goblin", 1, (2, 2))  # spawns Earthquake
    snapshot(eng)
    eng.spawn_terrain(0, g.id, "earthquake", [2, 3])
    assert eng.g.boards[0].modifiers["earthquake"] == (2, 3)


def test_unit_cannot_spawn_unauthorized_terrain():
    from tests.helpers import tiny_game, add_unit, snapshot
    import pytest as _pt
    eng = tiny_game(num_boards=1)
    g = add_unit(eng, 0, "Goblin", 1, (2, 2))  # only Earthquake
    snapshot(eng)
    with _pt.raises(Exception):
        eng.spawn_terrain(0, g.id, "firestorm", [2, 3])


def test_end_turn_spell_distribution():
    from app.engine.game import new_game
    eng = new_game("dist", num_boards=2, seed=3)
    g = eng.g
    # side 1 drew 3 spells; claim 2 to board 0, none to board 1
    pool = list(g.sides[1].drawn_pool)
    eng.claim_spell(0, pool[0].id)
    eng.claim_spell(0, pool[1].id)
    eng.end_turn()
    # board 1 (got nothing this turn) should have received one; board 0 keeps its 2
    assert len(g.boards[0].spell_hand[1]) == 2
    assert len(g.boards[1].spell_hand[1]) == 1


def test_deserialize_tolerates_missing_field():
    from app.engine import serialize
    from app.engine.game import new_game
    import json
    eng = new_game("evo", num_boards=1, seed=1)
    text = serialize.dump_engine(eng)
    obj = json.loads(text)
    # simulate an old save lacking a newer field
    for s in obj["game"]["f"]["sides"]["__d__"]:
        s[1]["f"].pop("claimed_this_turn", None)
    eng2 = serialize.load_engine(json.dumps(obj))
    assert eng2.g.sides[1].claimed_this_turn == {}


def test_skirmish_scenario_enables_necro_kill():
    from app.engine.game import new_game
    from app.engine import hexgrid
    eng = new_game("sk", num_boards=2, seed=5, scenario="skirmish")
    b = eng.g.boards[0]
    enemy_necro = b.necromancer(2)
    # a side-1 Shadowlord should be adjacent to the enemy necromancer
    sl = next((u for u in b.units_on_board(1) if u.type == "Shadowlord"), None)
    assert sl is not None
    assert hexgrid.distance(sl.coord, enemy_necro.coord) == 1
    # it can one-shot the necromancer (atk 7 == def 7) -> board ends
    eng.g.first_turn = False  # allow if needed (attacks are fine on first turn anyway)
    eng.attack(0, sl.id, enemy_necro.id)
    assert b.ended_reason == "necromancer_killed"
    eng.end_turn()
    assert eng.g.vp[1] == 1
    # 2-board game -> not over yet, board reset with fresh necromancers
    assert eng.g.phase == "main"
    assert eng.g.boards[0].necromancer(1) is not None


def test_scenario_graveyards_autowin():
    from app.engine.game import new_game
    eng = new_game("gy", num_boards=1, seed=5, scenario="graveyards")
    b = eng.g.boards[0]
    gy_units = [u for u in b.units_on_board(1) if b.terrain_at(u.coord) == "graveyard"]
    assert len(gy_units) >= 8
    # vp_to_win for 1 board is 1; end turn twice -> side 1's turn start auto-wins
    eng.end_turn()  # side 2
    eng.end_turn()  # back to side 1 -> graveyard check -> auto win -> game over
    assert eng.g.vp[1] >= 1


def test_scenario_cascade_setup():
    from app.engine.game import new_game
    eng = new_game("cs", num_boards=1, seed=5, scenario="cascade")
    b = eng.g.boards[0]
    line = [u for u in b.units_on_board(1) if u.coord and u.coord[1] == 4 and 1 <= u.coord[0] <= 4]
    assert len(line) == 4
    assert not eng.g.first_turn
    # drive the chain and confirm >2 cascade
    ids = {u.coord[0]: u.id for u in line}
    eng.move_unit(0, ids[1], (0, 4))
    eng.move_unit(0, ids[2], (1, 4))
    eng.move_unit(0, ids[3], (2, 4))
    eng.move_unit(0, ids[4], (3, 4))
    res = eng.undo_unit(0, ids[1])  # undo first -> cascade
    assert res.get("needs_confirm")
    assert res["cascade"] >= 3


def test_scenario_skirmish_has_goblin_and_spawn_allowed():
    from app.engine.game import new_game
    eng = new_game("sk2", num_boards=1, seed=5, scenario="skirmish")
    b = eng.g.boards[0]
    assert any(u.type == "Goblin" for u in b.units_on_board(1))
    assert not eng.g.first_turn  # spawning allowed this turn
