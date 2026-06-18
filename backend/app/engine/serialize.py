"""Lossless JSON (de)serialization of the engine state, so games persist across
server reloads. Uses a tagged-object scheme to round-trip dataclasses, tuples,
and dicts with non-string keys."""
from __future__ import annotations

import dataclasses
import json
from typing import Any

from . import state as S
from .game import GameEngine

_CLASSES = {
    "Game": S.Game, "Board": S.Board, "Side": S.Side, "Unit": S.Unit,
    "Spell": S.Spell, "TechCard": S.TechCard, "NetherToken": S.NetherToken,
    "DurationEffect": S.DurationEffect, "GhostMarker": S.GhostMarker,
    "ActionRecord": S.ActionRecord,
}
_NAME = {v: k for k, v in _CLASSES.items()}


def _enc(o: Any) -> Any:
    if isinstance(o, tuple):
        return {"__t__": [_enc(x) for x in o]}
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        cls = _NAME[type(o)]
        return {"__c__": cls, "f": {k: _enc(v) for k, v in o.__dict__.items()}}
    if isinstance(o, dict):
        # keys may be ints or tuples
        items = [[_enc(k), _enc(v)] for k, v in o.items()]
        if all(isinstance(k, str) for k in o.keys()):
            return {"__d__": items, "s": True}
        return {"__d__": items, "s": False}
    if isinstance(o, list):
        return [_enc(x) for x in o]
    return o


def _dec(o: Any) -> Any:
    if isinstance(o, dict):
        if "__t__" in o:
            return tuple(_dec(x) for x in o["__t__"])
        if "__c__" in o:
            cls = _CLASSES[o["__c__"]]
            inst = cls.__new__(cls)
            for k, v in o["f"].items():
                setattr(inst, k, _dec(v))
            # forward-compat: fill any fields added since this game was saved
            for f in dataclasses.fields(cls):
                if not hasattr(inst, f.name):
                    if f.default is not dataclasses.MISSING:
                        setattr(inst, f.name, f.default)
                    elif f.default_factory is not dataclasses.MISSING:  # type: ignore
                        setattr(inst, f.name, f.default_factory())
                    else:
                        setattr(inst, f.name, None)
            return inst
        if "__d__" in o:
            return {_dec(k): _dec(v) for k, v in o["__d__"]}
        return o
    if isinstance(o, list):
        return [_dec(x) for x in o]
    return o


def dump_engine(eng: GameEngine) -> str:
    obj = {"game": _enc(eng.g), "snapshot": _enc(eng._snapshot)}
    return json.dumps(obj)


def load_engine(text: str) -> GameEngine:
    obj = json.loads(text)
    g = _dec(obj["game"])
    eng = GameEngine(g)
    eng._snapshot = _dec(obj["snapshot"])
    return eng
