"""Loads the static game data (unit/necromancer/spell/token definitions)."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Dict, List

DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
)


def _load(name: str):
    with open(os.path.join(DATA_DIR, name)) as f:
        return json.load(f)


@lru_cache(maxsize=1)
def unit_defs() -> Dict[str, dict]:
    """name -> unit definition dict, including base units & necromancers."""
    defs: Dict[str, dict] = {}
    for u in _load("units.json"):
        defs[u["name"]] = dict(u)
    # Base Zombie
    defs["Zombie"] = {
        "name": "Zombie", "index": 0, "cost": 2, "rebate": 0,
        "movement": 1, "flying": False, "lumbering": True,
        "attack": 1, "range": 1, "flurry": False, "defense": 1,
        "persistent": False, "ward": False, "blink": False, "spawn": True,
        "spawns_terrain": [], "text": "Spawn, Lumbering", "abilities": [],
    }
    necros = _load("necromancers.json")
    basic = dict(necros["basic"])
    basic["cost"] = 0
    basic["rebate"] = 0
    basic["index"] = 0
    basic["is_necromancer"] = True
    defs["Necromancer"] = basic
    for n in necros["nonbasic"]:
        d = dict(n)
        d["cost"] = 0
        d["rebate"] = 0
        d["index"] = 0
        d["is_necromancer"] = True
        defs[d["name"]] = d
    # mark necromancer flag default
    for d in defs.values():
        d.setdefault("is_necromancer", False)
        d.setdefault("soul_bonus", 0)
        d.setdefault("mana_bonus", 0)
        d.setdefault("zombie_bonus", 0)
        d.setdefault("spawns_terrain", [])
    return defs


@lru_cache(maxsize=1)
def nonbasic_necromancer_names() -> List[str]:
    necros = _load("necromancers.json")
    return [n["name"] for n in necros["nonbasic"]]


@lru_cache(maxsize=1)
def spell_defs() -> Dict[str, dict]:
    return {s["name"]: dict(s) for s in _load("spells.json")}


@lru_cache(maxsize=1)
def token_defs() -> Dict[str, dict]:
    return {t["name"]: dict(t) for t in _load("tokens.json")}


# The 23 buildable non-basic units in index order (1..23).
@lru_cache(maxsize=1)
def tech_unit_names() -> List[str]:
    units = [u for u in unit_defs().values() if 1 <= u.get("index", 0) <= 23]
    units.sort(key=lambda u: u["index"])
    return [u["name"] for u in units]


# The 3 special tech abilities at positions 24, 25, 26.
SPECIAL_TECHS = ["Copycat", "Thaumaturgy", "Metamagic"]

COMMON_SPELLS = ["Fester", "Stumble", "Unsummon", "Shield", "Reposition"]
