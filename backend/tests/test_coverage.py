import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot, give_spell, cast
from app.engine import data as gamedata
from app.engine import spells as spell_mod
from app.engine import tokens as token_mod
from app.engine.stats import udef


UNIT_NAMES = [u["name"] for u in [v for v in gamedata.unit_defs().values() if 1 <= v.get("index", 0) <= 23]]


@pytest.mark.parametrize("name", UNIT_NAMES)
def test_every_unit_loads_and_places(name):
    d = gamedata.unit_defs()[name]
    assert d["cost"] >= 0
    assert d["defense"] >= 1
    assert d["movement"] >= 1
    eng = tiny_game(width=6, height=6)
    u = add_unit(eng, 0, name, 1, (2, 2))
    snapshot(eng)
    # unit can be summarized via stats without error
    from app.engine import stats
    stats.effective_defense(u); stats.attack_value(u); stats.effective_movement(u)
    assert u.type == name


@pytest.mark.parametrize("name", list(gamedata.nonbasic_necromancer_names()))
def test_every_necromancer_loads(name):
    d = gamedata.unit_defs()[name]
    assert d["is_necromancer"]
    assert d["defense"] >= 10 or d["defense"] == 999
    assert d["persistent"]


# Every spell in the deck must have an implementation (or be explicitly cut).
CUT_SPELLS = {"Transfer"}


@pytest.mark.parametrize("name", list(gamedata.spell_defs().keys()))
def test_every_spell_registered(name):
    if name in CUT_SPELLS:
        return
    assert name in spell_mod.REGISTRY, f"{name} has no handler"


@pytest.mark.parametrize("name", list(gamedata.token_defs().keys()))
def test_every_token_registered(name):
    # token_defs uses 'Nothing New' canonical; registry keyed by same
    canon = name
    assert canon in token_mod.REGISTRY, f"{name} has no handler"


def test_attack_types_present():
    # ensure we have units of each special attack type
    attacks = {str(udef_v["attack"]) for udef_v in gamedata.unit_defs().values()}
    assert "*" in attacks   # unsummon
    assert "S" in attacks   # skull


def test_flurry_unit_exists():
    assert any(u.get("flurry") for u in gamedata.unit_defs().values())


def test_tech_line_structure():
    import random
    from app.engine.game import build_tech_line
    for seed in range(6):
        tl = build_tech_line(random.Random(seed))
        assert len(tl) == 26
        # first 23 are units, exactly the 23 unit indices once each
        assert all(t.is_unit for t in tl[:23])
        assert sorted(t.index for t in tl[:23]) == list(range(1, 24))
        # the 3 specials are appended at the end in index order
        assert [t.name for t in tl[23:]] == ["Copycat", "Thaumaturgy", "Metamagic"]
