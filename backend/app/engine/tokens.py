"""Netherworld token abilities. Filled in incrementally."""
from __future__ import annotations

from .game import RuleError


def use(eng, action: dict) -> dict:
    raise RuleError("token use not yet implemented")
