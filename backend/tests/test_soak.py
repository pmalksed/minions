"""Randomized soak test: play many full turns making legal-ish actions,
periodically undoing, and assert the engine never crashes unexpectedly and
stays serializable. Catches integration bugs unit tests miss."""
import os, sys, random
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.engine.game import new_game, RuleError
from app.engine import hexgrid, serialize, stats


def _legal_moves(eng, b, u):
    return hexgrid.reachable(
        u.coord, max(0, stats.effective_movement(u) - u.move_used),
        eng._passable_step(b, u), eng._can_stop(b, u),
    )


def _invariants(eng):
    g = eng.g
    # serialization round-trips
    eng2 = serialize.load_engine(serialize.dump_engine(eng))
    assert eng2.g.turn_number == g.turn_number
    # souls never negative; units have valid state
    for s in (1, 2):
        assert g.sides[s].souls >= 0, f"negative souls side {s}"
    for b in g.boards:
        coords = [u.coord for u in b.units_on_board()]
        assert len(coords) == len(set(coords)), "two units on the same hex"
        for u in b.units.values():
            if u.coord is not None:
                assert hexgrid.in_diamond(u.coord, b.width, b.height)


def _take_random_actions(eng, rng):
    g = eng.g
    side = g.current_side
    for b in g.boards:
        if b.ended_reason is not None:
            continue
        my_units = [u for u in b.units_on_board(side) if not u.fresh]
        rng.shuffle(my_units)
        for u in my_units[:4]:
            act = rng.random()
            try:
                if act < 0.45:
                    moves = _legal_moves(eng, b, u)
                    if moves:
                        eng.perform(side, {"type": "move", "board": b.index,
                                           "unit": u.id, "dest": list(rng.choice(moves))})
                elif act < 0.75:
                    # attack a random enemy in range
                    enemies = [e for e in b.units_on_board(3 - side)
                               if hexgrid.distance(u.coord, e.coord) <= stats.effective_range(u)]
                    if enemies:
                        eng.perform(side, {"type": "attack", "board": b.index, "unit": u.id,
                                           "target": rng.choice(enemies).id})
            except RuleError:
                pass
        # occasionally buy + spawn a zombie
        if rng.random() < 0.5 and g.sides[side].souls >= 2 and not g.first_turn:
            try:
                r = eng.perform(side, {"type": "buy", "board": b.index, "utype": "Zombie"})
                uid = r.get("result", {}).get("unit_id")
                if uid is not None:
                    # find a legal spawn hex
                    for src in b.units_on_board(side):
                        if src.fresh or not stats.has_spawn(src):
                            continue
                        done = False
                        for nb in hexgrid.neighbors(src.coord):
                            if b.occupant(nb) is None and hexgrid.in_diamond(nb, b.width, b.height) \
                               and b.terrain_at(nb) == "normal":
                                try:
                                    eng.perform(side, {"type": "spawn", "board": b.index,
                                                       "unit": uid, "dest": list(nb)})
                                    done = True
                                    break
                                except RuleError:
                                    pass
                        if done:
                            break
            except RuleError:
                pass
        # occasionally cast a spell from this board's hand
        hand = list(b.spell_hand[side])
        if hand and rng.random() < 0.4:
            sp = rng.choice(hand)
            try:
                eng.perform(side, {"type": "cast_spell", "board": b.index, "spell_id": sp.id})
            except RuleError:
                pass
    # tech-line / spell-pool actions from the drawn pool
    pool = list(g.sides[side].drawn_pool)
    if pool and rng.random() < 0.5:
        sp = rng.choice(pool)
        choice = rng.random()
        try:
            if choice < 0.4:
                eng.perform(side, {"type": "claim_spell", "board": rng.randrange(len(g.boards)),
                                   "spell_id": sp.id})
            elif choice < 0.7:
                eng.perform(side, {"type": "place_spell_under_tech", "spell_id": sp.id})
            else:
                tc = rng.choice(g.tech_line)
                eng.perform(side, {"type": "tech_to", "tech_index": tc.index, "spell_id": sp.id})
        except RuleError:
            pass
    # token pennying / relinquish / use
    for i, tok in enumerate(g.tokens):
        if tok.on_board and rng.random() < 0.3:
            try:
                eng.perform(side, {"type": "set_penny", "token": i,
                                   "value": rng.randint(0, 3)})
            except RuleError:
                pass
        if tok.owner == side and not tok.used and rng.random() < 0.4:
            try:
                eng.perform(side, {"type": "use_token", "token": i,
                                   "board": rng.randrange(len(g.boards)),
                                   "tech_index": rng.choice(g.tech_line).index,
                                   "unit": "Zombie", "pos": rng.randint(0, 24),
                                   "target_token": rng.randrange(len(g.tokens))})
            except RuleError:
                pass
    # occasionally buy a spell
    if rng.random() < 0.2 and g.sides[side].souls >= 4 * g.num_boards:
        try:
            eng.perform(side, {"type": "buy_spell"})
        except RuleError:
            pass
    # occasionally undo the last unit that acted
    if eng.g.action_log and rng.random() < 0.3:
        rec = rng.choice(eng.g.action_log)
        if rec.actor is not None and rec.board is not None:
            try:
                eng.perform(side, {"type": "undo_unit", "board": rec.board,
                                   "unit": rec.actor, "confirm": True})
            except RuleError:
                pass


def test_soak_random_play():
    rng = random.Random(20260618)
    eng = new_game("soak", num_boards=2, seed=99)
    for turn in range(40):
        if eng.g.phase == "gameover":
            break
        _take_random_actions(eng, rng)
        _invariants(eng)
        if eng.g.phase == "gameover":
            break
        eng.perform(eng.g.current_side, {"type": "end_turn"})
        _invariants(eng)
    # game either ended or ran 40 turns without an unexpected exception
    assert eng.g.turn_number >= 1


def test_soak_many_seeds():
    for seed in range(5):
        rng = random.Random(seed)
        eng = new_game(f"soak{seed}", num_boards=rng.randint(1, 3), seed=seed)
        for _ in range(15):
            if eng.g.phase == "gameover":
                break
            _take_random_actions(eng, rng)
            if eng.g.phase == "gameover":
                break
            eng.perform(eng.g.current_side, {"type": "end_turn"})
        _invariants(eng)
