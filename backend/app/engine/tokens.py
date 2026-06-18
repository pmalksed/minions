"""Netherworld token one-time abilities. Using a token is a logged (undoable,
replay-safe) action. Effects that hamper the opponent set transient flags that
are cleared at the end of that opponent's next turn."""
from __future__ import annotations


def _RE():
    from .game import RuleError
    return RuleError


REGISTRY = {}


def token(name):
    def deco(fn):
        REGISTRY[name] = fn
        return fn
    return deco


def apply(eng, rec, replay):
    RuleError = _RE()
    g = eng.g
    side_no = g.current_side
    idx = rec.params["token"]
    tok = g.tokens[idx]
    if tok.owner != side_no:
        raise RuleError("you do not own this token")
    if tok.used:
        raise RuleError("token already used")
    handler = REGISTRY.get(tok.name)
    if handler is None:
        raise RuleError(f"{tok.name} not implemented")
    handler(eng, rec, side_no)
    tok.used = True
    if not replay:
        g.log.append(f"Side {side_no} used Netherworld token: {tok.name}.")


OPP = {1: 2, 2: 1}


@token("Limbo")
def limbo(eng, rec, side_no):
    eng.g.sides[side_no].souls += 20


@token("Mana Well")
def mana_well(eng, rec, side_no):
    s = eng.g.sides[side_no]
    if not s.unlimited_mana:
        s.mana += 2


@token("Domination")
def domination(eng, rec, side_no):
    eng.g.vp[side_no] = eng.g.vp.get(side_no, 0) + 1
    eng._check_win()


@token("Reinforce")
def reinforce(eng, rec, side_no):
    eng.g.sides[side_no].free_unit_pending = True


@token("Secrets")
def secrets(eng, rec, side_no):
    eng.g.sides[side_no].spell_cost_multiplier = 0.5


@token("Dark Ages")
def dark_ages(eng, rec, side_no):
    eng.g.sides[OPP[side_no]].spell_cost_multiplier = 2.0


@token("Silence")
def silence(eng, rec, side_no):
    eng.g.sides[OPP[side_no]].draw_penalty += 1


@token("Nothing New")
def nothing_new(eng, rec, side_no):
    eng.g.sides[OPP[side_no]].spells_only_research = True


@token("Treason")
def treason(eng, rec, side_no):
    RuleError = _RE()
    unit = rec.params.get("unit")
    if not unit:
        raise RuleError("choose a unit type to ban")
    eng.g.sides[OPP[side_no]].banned_unit = unit


@token("Zombies Rise")
def zombies_rise(eng, rec, side_no):
    # spawn 2 free zombies into every board's reinforcements
    for b in eng.g.boards:
        if b.ended_reason is None:
            for _ in range(2):
                eng._make_unit(b, side_no, "Zombie", coord=None)


@token("Shadowlord")
def shadowlord(eng, rec, side_no):
    RuleError = _RE()
    bidx = rec.params.get("board")
    if bidx is None:
        raise RuleError("choose a board for the Shadowlord")
    eng._make_unit(eng.g.boards[bidx], side_no, "Shadowlord", coord=None)


@token("Spellcraft")
def spellcraft(eng, rec, side_no):
    # draw one extra spell per board into the pool
    for _ in range(eng.g.num_boards):
        eng._draw_one(side_no, to_pool=True)


@token("Tech Lock")
def tech_lock(eng, rec, side_no):
    RuleError = _RE()
    ti = rec.params.get("tech_index")
    tc = next((t for t in eng.g.tech_line if t.index == ti), None)
    if tc is None:
        raise RuleError("choose a tech card")
    tc.tech_locked_by.append(side_no)


@token("Lock")
def lock(eng, rec, side_no):
    RuleError = _RE()
    ti = rec.params.get("target_token")
    if ti is None:
        raise RuleError("choose a token to lock")
    eng.g.tokens[ti].locked = True


@token("Manipulate")
def manipulate(eng, rec, side_no):
    RuleError = _RE()
    # swap two adjacent un-reached tech cards on the tech line
    i = rec.params.get("pos")
    if i is None or i < 0 or i + 1 >= len(eng.g.tech_line):
        raise RuleError("choose two adjacent tech positions")
    a, b = eng.g.tech_line[i], eng.g.tech_line[i + 1]
    if a.teched_by or b.teched_by or a.spells_under[1] or a.spells_under[2] or b.spells_under[1] or b.spells_under[2]:
        raise RuleError("can only swap un-reached tech cards")
    eng.g.tech_line[i], eng.g.tech_line[i + 1] = b, a
