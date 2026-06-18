"""File-backed game registry."""
import os
import threading
from typing import Dict, Optional

from .engine.game import GameEngine, new_game
from .engine import serialize

GAMES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "games"))
os.makedirs(GAMES_DIR, exist_ok=True)

_lock = threading.RLock()
_cache: Dict[str, GameEngine] = {}


def _path(game_id: str) -> str:
    safe = "".join(c for c in game_id if c.isalnum() or c in "-_")
    return os.path.join(GAMES_DIR, f"{safe}.json")


def get(game_id: str) -> Optional[GameEngine]:
    with _lock:
        if game_id in _cache:
            return _cache[game_id]
        p = _path(game_id)
        if os.path.exists(p):
            with open(p) as f:
                eng = serialize.load_engine(f.read())
            _cache[game_id] = eng
            return eng
        return None


def get_or_create(game_id: str, num_boards: int = 2, seed: Optional[int] = None,
                  scenario: Optional[str] = None) -> GameEngine:
    with _lock:
        eng = get(game_id)
        if eng is None:
            eng = new_game(game_id, num_boards=num_boards, seed=seed, scenario=scenario)
            _cache[game_id] = eng
            save(eng)
        return eng


def create(game_id: str, num_boards: int = 2, seed: Optional[int] = None,
           scenario: Optional[str] = None) -> GameEngine:
    with _lock:
        eng = new_game(game_id, num_boards=num_boards, seed=seed, scenario=scenario)
        _cache[game_id] = eng
        save(eng)
        return eng


def save(eng: GameEngine):
    with _lock:
        _cache[eng.g.id] = eng
        tmp = _path(eng.g.id) + ".tmp"
        with open(tmp, "w") as f:
            f.write(serialize.dump_engine(eng))
        os.replace(tmp, _path(eng.g.id))
