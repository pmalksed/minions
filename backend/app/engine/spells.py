"""Spell casting engine. Each spell is registered with a handler. Casting is a
logged action (replay-safe). Mana cost = sorcery(1) + ward-target(+1) + Drain;
cantrips refund 1 mana. Handlers raise RuleError on illegal targets."""
from __future__ import annotations

from typing import Optional

from . import hexgrid, stats
from .data import spell_defs
from .state import Unit, GhostMarker

# import RuleError lazily to avoid cycle at import time
def _RE():
    from .game import RuleError
    return RuleError


REGISTRY = {}


def _req(rec, key):
    """Fetch a required cast parameter, raising a clean RuleError if missing."""
    if key not in rec.params or rec.params[key] is None:
        raise _RE()(f"this spell requires a {key}")
    return rec.params[key]


def spell(name):
    def deco(fn):
        REGISTRY[name] = fn
        return fn
    return deco


def apply(eng, rec, replay):
    RuleError = _RE()
    g = eng.g
    side_no = g.current_side
    side = g.sides[side_no]
    board = g.boards[rec.board]
    hand = board.spell_hand[side_no]
    sp = eng._find_spell_in(hand, rec.params["spell_id"])
    if sp is None:
        raise RuleError("spell not in hand")
    if side.spells_only_research:
        raise RuleError("Nothing New: spells can only be placed under the tech line this turn")
    name = sp.name
    sdef = spell_defs().get(name, {})
    handler = REGISTRY.get(name)
    if handler is None:
        raise RuleError(f"{name} is not implemented")

    target = None
    tid = rec.params.get("target")
    if tid is not None:
        target = board.units.get(tid)

    # mana cost
    cost = 0
    if sdef.get("sorcery"):
        cost += 1 + side.extra_sorcery_cost
    if target is not None and stats.has_ward(target):
        cost += 1
    if not side.unlimited_mana and side.mana < cost:
        raise RuleError(f"not enough mana (need {cost})")

    # apply effect (may raise)
    handler(eng, board, side_no, rec, target)

    # pay mana / cantrip refund
    if not side.unlimited_mana:
        side.mana -= cost
        if sdef.get("cantrip"):
            side.mana += 1

    # discard the card unless the handler removed/kept it
    if sp in hand:
        hand.remove(sp)
        side.discard.append(sp.name)


# ---------- helpers ----------
def _need_target(target):
    RuleError = _RE()
    if target is None or target.coord is None:
        raise RuleError("requires a target unit on the board")
    return target


def _need_damaged(target):
    RuleError = _RE()
    _need_target(target)
    if target.damage <= 0:
        raise RuleError("target must be damaged")
    return target


def _enemy(target, side_no):
    RuleError = _RE()
    if target.owner == side_no:
        raise RuleError("target must be an enemy")


def _friendly(target, side_no):
    RuleError = _RE()
    if target.owner != side_no:
        raise RuleError("target must be friendly")


# ============================================================
# Damage / removal spells
# ============================================================
@spell("Fester")
def fester(eng, board, side_no, rec, target):
    _need_damaged(target); _enemy(target, side_no)
    eng.damage_unit(board, target, 1, side_no, rec)


@spell("Mass Fester")
def mass_fester(eng, board, side_no, rec, target):
    RuleError = _RE()
    ids = rec.params.get("targets") or ([target.id] if target else [])
    if not ids:
        raise RuleError("select up to 3 damaged enemies")
    for tid in ids[:3]:
        t = board.units.get(tid)
        if t and t.coord and t.owner != side_no and t.damage > 0:
            eng.damage_unit(board, t, 1, side_no, rec)


@spell("Dismember")
def dismember(eng, board, side_no, rec, target):
    _need_damaged(target); _enemy(target, side_no)
    eng.damage_unit(board, target, 3, side_no, rec)


@spell("Critical Hit")
def critical_hit(eng, board, side_no, rec, target):
    _need_target(target); _enemy(target, side_no)
    amt = rec.params.get("amount", 1)
    eng.damage_unit(board, target, max(1, int(amt)), side_no, rec)


@spell("Wild Card")
def wild_card(eng, board, side_no, rec, target):
    RuleError = _RE()
    _need_damaged(target); _enemy(target, side_no)
    choice = rec.params.get("choice", "damage")
    if choice == "damage":
        eng.damage_unit(board, target, 1, side_no, rec)
    elif choice == "unsummon":
        eng.unsummon_unit(board, target, rec, side_no)
    elif choice == "move":
        eng.spell_move(board, target, _req(rec, "dest"), 1)
    else:
        raise RuleError("invalid choice")


# ============================================================
# Unsummon / movement spells
# ============================================================
@spell("Unsummon")
def unsummon(eng, board, side_no, rec, target):
    _need_damaged(target)
    eng.unsummon_unit(board, target, rec, side_no)


@spell("Stumble")
def stumble(eng, board, side_no, rec, target):
    _need_damaged(target)
    eng.spell_move(board, target, _req(rec, "dest"), 1)


@spell("Double Stumble")
def double_stumble(eng, board, side_no, rec, target):
    _need_damaged(target)
    eng.spell_move(board, target, _req(rec, "dest"), 2)


@spell("Trap")
def trap(eng, board, side_no, rec, target):
    _need_damaged(target); _enemy(target, side_no)
    eng.spell_move(board, target, _req(rec, "dest"), 1)
    eng.damage_unit(board, target, 1, side_no, rec)


@spell("Force Back")
def force_back(eng, board, side_no, rec, target):
    _need_damaged(target); _enemy(target, side_no)
    eng.spell_move(board, target, _req(rec, "dest"), 1)
    eng.add_duration(target, "Force Back", "cannot_be_attacked_by", {"side": side_no})


@spell("Reposition")
def reposition(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.spell_move(board, target, _req(rec, "dest"), 1, leave_ghost=True)
    target.has_attacked = True
    target.spawned_off = True


@spell("Retreat")
def retreat(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.spell_move(board, target, _req(rec, "dest"), 1, leave_ghost=True)
    target.has_attacked = True


@spell("Teleport")
def teleport(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.spell_move(board, target, _req(rec, "dest"), 2, leave_ghost=True)
    target.has_attacked = True
    target.spawned_off = True


@spell("Portal")
def portal(eng, board, side_no, rec, target):
    RuleError = _RE()
    _need_target(target); _friendly(target, side_no)
    t2 = board.units.get(rec.params.get("target2"))
    if t2 is None or t2.coord is None or t2.owner != side_no:
        raise RuleError("need two friendly units")
    target.coord, t2.coord = t2.coord, target.coord
    for u in (target, t2):
        u.has_attacked = True
        u.spawned_off = True


# ============================================================
# Duration / buff / debuff spells
# ============================================================
@spell("Shield")
def shield(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Shield", "shield")


@spell("Protection")
def protection(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Protection", "protection", {"amount": 3})


@spell("Weaken")
def weaken(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Weaken", "atk_delta", {"amount": -1, "floor": 0})


@spell("Nerf")
def nerf(eng, board, side_no, rec, target):
    _need_target(target); _enemy(target, side_no)
    eng.add_duration(target, "Nerf", "atk_delta", {"amount": -2, "floor": 1})


@spell("Ray of Enfeeblement")
def ray_enfeeble(eng, board, side_no, rec, target):
    _need_target(target); _enemy(target, side_no)
    eng.add_duration(target, "Ray of Enfeeblement", "set_attack", {"value": 1})


@spell("Freeze Ray")
def freeze_ray(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Freeze Ray", "freeze")


@spell("Shackle")
def shackle(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Shackle", "shackle")


@spell("Lumbering")
def lumbering(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Lumbering", "lumbering")


@spell("Persistent")
def persistent(eng, board, side_no, rec, target):
    _need_target(target)
    eng.add_duration(target, "Persistent", "persistent")


@spell("Spawn")
def spawn_spell(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Spawn", "spawn")


@spell("Wing Clip")
def wing_clip(eng, board, side_no, rec, target):
    RuleError = _RE()
    _need_target(target); _enemy(target, side_no)
    if board.terrain_at(target.coord) == "water":
        raise RuleError("cannot wing-clip a unit on water")
    eng.add_duration(target, "Wing Clip", "wingclip")


@spell("Absorb")
def absorb(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Absorb", "absorb")


@spell("Counterattack")
def counterattack(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Counterattack", "counterattack")


@spell("Thorns")
def thorns(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Thorns", "thorns", {"amount": 1})


@spell("Taunt")
def taunt(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Taunt", "taunt")


@spell("Sticky")
def sticky(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Sticky", "sticky")


@spell("Soul Catcher")
def soul_catcher(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Soul Catcher", "soul_catcher")


@spell("Undying")
def undying(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Undying", "undying")


@spell("Impending Doom")
def impending_doom(eng, board, side_no, rec, target):
    _need_damaged(target); _enemy(target, side_no)
    eng.add_duration(target, "Impending Doom", "impending_doom", {"by": side_no})


@spell("Undead Fortitude")
def undead_fortitude(eng, board, side_no, rec, target):
    # zombies you control gain +1 defense (duration)
    for u in board.units_on_board(side_no):
        if u.type == "Zombie":
            eng.add_duration(u, "Undead Fortitude", "def_buff", {"amount": 1})


@spell("Unholy Might")
def unholy_might(eng, board, side_no, rec, target):
    RuleError = _RE()
    _need_target(target); _enemy(target, side_no)
    nec = board.necromancer(side_no)
    if nec is None or nec.coord is None:
        raise RuleError("need a necromancer")
    if hexgrid.distance(nec.coord, target.coord) > 1:
        raise RuleError("target not adjacent to your necromancer")
    eng.unsummon_unit(board, target, rec, side_no)


@spell("Into the Void")
def into_the_void(eng, board, side_no, rec, target):
    RuleError = _RE()
    # target friendly makes an extra unsummon attack on an enemy in range
    _need_target(target); _friendly(target, side_no)
    enemy = board.units.get(rec.params.get("target2"))
    if enemy is None or enemy.coord is None or enemy.owner == side_no:
        raise RuleError("need an enemy target")
    if hexgrid.distance(target.coord, enemy.coord) > stats.effective_range(target):
        raise RuleError("enemy out of range")
    eng.unsummon_unit(board, enemy, rec, side_no)


@spell("Cleave")
def cleave(eng, board, side_no, rec, target):
    _extra_strike(eng, board, side_no, rec, target, 1)


@spell("Sunder")
def sunder(eng, board, side_no, rec, target):
    _extra_strike(eng, board, side_no, rec, target, 2)


def _extra_strike(eng, board, side_no, rec, target, strength):
    RuleError = _RE()
    _need_target(target); _friendly(target, side_no)
    enemy = board.units.get(rec.params.get("target2"))
    if enemy is None or enemy.coord is None or enemy.owner == side_no:
        raise RuleError("need an enemy target")
    if hexgrid.distance(target.coord, enemy.coord) > stats.effective_range(target):
        raise RuleError("enemy out of range")
    eng.damage_unit(board, enemy, strength, side_no, rec)


# ============================================================
# Terrain spells
# ============================================================
def _grant_terrain(eng, board, side_no, rec, target, terr, req=None):
    RuleError = _RE()
    _need_target(target); _friendly(target, side_no)
    dest = tuple(_req(rec, "dest"))
    if board.terrain_at(dest) != "normal":
        raise RuleError("terrain must go on an empty normal hex")
    if board.occupant(dest) is not None:
        raise RuleError("hex occupied")
    if hexgrid.distance(target.coord, dest) > 1:
        raise RuleError("must place adjacent to target unit")
    board.modifiers[terr] = dest


@spell("Firestorm")
def firestorm(eng, board, side_no, rec, target):
    _grant_terrain(eng, board, side_no, rec, target, "firestorm")


@spell("Whirlwind")
def whirlwind(eng, board, side_no, rec, target):
    _grant_terrain(eng, board, side_no, rec, target, "whirlwind")


@spell("Earthquake")
def earthquake(eng, board, side_no, rec, target):
    _grant_terrain(eng, board, side_no, rec, target, "earthquake")


@spell("Flood")
def flood(eng, board, side_no, rec, target):
    _grant_terrain(eng, board, side_no, rec, target, "flood")


@spell("Terraform")
def terraform(eng, board, side_no, rec, target):
    RuleError = _RE()
    terr = rec.params.get("terrain")
    if terr not in ("firestorm", "whirlwind", "earthquake", "flood"):
        raise RuleError("choose a terrain type")
    _grant_terrain(eng, board, side_no, rec, target, terr)


@spell("Normalize")
def normalize(eng, board, side_no, rec, target):
    RuleError = _RE()
    terr = rec.params.get("terrain")
    if terr in board.modifiers:
        del board.modifiers[terr]
    else:
        raise RuleError("no such terrain on the map")


@spell("Blockade")
def blockade(eng, board, side_no, rec, target):
    RuleError = _RE()
    dest = tuple(_req(rec, "dest"))
    if board.terrain_at(dest) != "normal" or board.occupant(dest) is not None:
        raise RuleError("must be an empty normal hex")
    board.ghosts.append(GhostMarker(coord=dest, unit_type="Blockade", owner=side_no))


# ============================================================
# Spawn-granting spells
# ============================================================
@spell("Raise Zombie")
def raise_zombie(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Raise Zombie", "free_zombie")
    eng._make_unit(board, side_no, "Zombie", coord=None)


@spell("Lesser Spawn")
def lesser_spawn(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Lesser Spawn", "spawn")


@spell("Farspawn")
def farspawn(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    eng.add_duration(target, "Farspawn", "farspawn")


@spell("Blink")
def blink_spell(eng, board, side_no, rec, target):
    _need_target(target); _friendly(target, side_no)
    if stats.is_persistent(target):
        # Persistent can't leave the board -> takes 1 damage instead (no ghost).
        eng.damage_unit(board, target, 1, side_no, rec)
        return
    if target.coord is not None:
        board.ghosts.append(GhostMarker(coord=target.coord, unit_type=target.type, owner=target.owner))
    eng._return_to_reinforcements(board, target, rec)


# ============================================================
# Mana / card spells
# ============================================================
@spell("Mana Well")
def mana_well(eng, board, side_no, rec, target):
    side = eng.g.sides[side_no]
    side.unlimited_mana = True
    side.mana = 99


@spell("Drain")
def drain(eng, board, side_no, rec, target):
    opp = 2 if side_no == 1 else 1
    eng.g.sides[opp].extra_sorcery_cost += 1


@spell("Repeat")
def repeat(eng, board, side_no, rec, target):
    RuleError = _RE()
    # return a spell played (discarded) this turn to your hand
    name = rec.params.get("spell_name")
    side = eng.g.sides[side_no]
    if name and name in side.discard:
        side.discard.remove(name)
        sp = Unit  # placeholder to avoid lint; real spell created below
        from .state import Spell
        new = Spell(id=eng._new_spell_id(), name=name)
        board.spell_hand[side_no].append(new)
    else:
        raise RuleError("no such spell played this turn")


@spell("Steal")
def steal(eng, board, side_no, rec, target):
    RuleError = _RE()
    import random
    opp = 2 if side_no == 1 else 1
    # take a random card from opponent's hand on this board
    opp_hand = board.spell_hand[opp]
    if not opp_hand:
        raise RuleError("opponent has no cards on this board")
    idx = rec.result.get("stolen_idx")
    if idx is None:
        rng = random.Random(eng.g.seed * 91 + eng.g.turn_number * 7 + len(eng.g.action_log))
        idx = rng.randrange(len(opp_hand))
        rec.result["stolen_idx"] = idx
    idx = min(idx, len(opp_hand) - 1)
    card = opp_hand.pop(idx)
    board.spell_hand[side_no].append(card)


@spell("Transfer")
def transfer(eng, board, side_no, rec, target):
    RuleError = _RE()
    raise RuleError("Transfer is not supported in the online version")


@spell("Stored Strength")
def stored_strength(eng, board, side_no, rec, target):
    # Simplified: gain 2 mana.
    side = eng.g.sides[side_no]
    if not side.unlimited_mana:
        side.mana += 2
