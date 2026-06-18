"""Effective unit stats, accounting for duration effects and spells."""
from __future__ import annotations

from typing import Tuple

from . import data as gamedata
from .state import (
    Unit, Board, NORMAL, WATER, GRAVEYARD,
    FIRESTORM, WHIRLWIND, EARTHQUAKE, FLOOD,
)


def udef(unit: Unit) -> dict:
    return gamedata.unit_defs()[unit.type]


def base_defense(unit: Unit) -> int:
    return udef(unit)["defense"]


def base_movement(unit: Unit) -> int:
    return udef(unit)["movement"]


def is_necromancer(unit: Unit) -> bool:
    return udef(unit).get("is_necromancer", False)


def _has_effect(unit: Unit, kind: str) -> bool:
    return any(e.kind == kind for e in unit.duration_effects)


def effective_defense(unit: Unit) -> int:
    d = base_defense(unit)
    if _has_effect(unit, "shield"):
        d *= 2
    for e in unit.duration_effects:
        if e.kind == "protection":
            d += e.data.get("amount", 3)
        elif e.kind == "def_buff":
            d += e.data.get("amount", 0)
    return d


def has_ward(unit: Unit) -> bool:
    if udef(unit).get("ward"):
        return True
    return _has_effect(unit, "shield")  # Shield grants ward


def is_flying(unit: Unit) -> bool:
    if _has_effect(unit, "wingclip"):
        return False
    return udef(unit).get("flying", False)


def is_lumbering(unit: Unit) -> bool:
    if udef(unit).get("lumbering"):
        return True
    return _has_effect(unit, "lumbering")


def is_persistent(unit: Unit) -> bool:
    if udef(unit).get("persistent"):
        return True
    return _has_effect(unit, "persistent")


def has_spawn(unit: Unit) -> bool:
    if udef(unit).get("spawn"):
        return True
    return _has_effect(unit, "spawn")


def has_blink(unit: Unit) -> bool:
    return udef(unit).get("blink", False)


def effective_movement(unit: Unit) -> int:
    if _has_effect(unit, "shackle"):
        return min(1, base_movement(unit))
    if _has_effect(unit, "sticky_held"):
        return 0
    return base_movement(unit)


def effective_range(unit: Unit) -> int:
    rng = udef(unit)["range"]
    if _has_effect(unit, "shackle"):
        rng = min(1, rng)
    return rng


def can_attack(unit: Unit) -> bool:
    if _has_effect(unit, "freeze"):
        return False
    return True


def attack_value(unit: Unit):
    """Returns ('num', n) | ('unsummon', count) | ('skull', None)."""
    a = udef(unit)["attack"]
    # spell overrides
    for e in unit.duration_effects:
        if e.kind == "set_attack":
            a = e.data["value"]
    if isinstance(a, str):
        if set(a) == {"*"}:
            return ("unsummon", len(a))
        if a in ("S", "skull"):
            return ("skull", None)
    # numeric
    n = int(a)
    delta = 0
    floor = 0
    for e in unit.duration_effects:
        if e.kind == "atk_delta":
            delta += e.data.get("amount", 0)
            floor = max(floor, e.data.get("floor", 0))
    n = n + delta
    if floor:
        n = max(floor, n)
    n = max(0, n)
    return ("num", n)


def has_flurry(unit: Unit) -> bool:
    return udef(unit).get("flurry", False)


# ---------------- terrain entry rules ----------------

def can_enter_terrain(unit: Unit, board: Board, coord) -> bool:
    """Whether the unit may *enter/stop on* this hex based on terrain alone
    (ignores occupancy)."""
    terr = board.terrain_at(coord)
    flying = is_flying(unit)
    if terr == WATER:
        if not flying:
            return False
    mod = board.modifier_at(coord)
    if mod == FIRESTORM:
        if base_defense(unit) < 4:
            return False
    elif mod == WHIRLWIND:
        if not is_persistent(unit):
            return False
    elif mod == EARTHQUAKE:
        if base_movement(unit) < 2:
            return False
    elif mod == FLOOD:
        if not flying:
            return False
    return True
