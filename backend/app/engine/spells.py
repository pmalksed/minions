"""Spell casting. Each spell has an implementation registered in SPELL_IMPLS.
Filled in incrementally; unimplemented spells raise a clear error."""
from __future__ import annotations

from .game import RuleError


def cast(eng, action: dict) -> dict:
    raise RuleError("spell casting not yet implemented")
