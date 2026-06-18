"""Mutable game-state dataclasses for Minions of Darkness.

Everything here is plain data; the rules live in game.py. State is fully
serializable to JSON (coords become [q, r] lists). copy.deepcopy is used for
turn-start snapshots that power the re-simulation undo system.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

from . import data as gamedata

Coord = Tuple[int, int]

# Terrain
NORMAL = "normal"
WATER = "water"
GRAVEYARD = "graveyard"
BASE_TERRAINS = {NORMAL, WATER, GRAVEYARD}

# Nonbasic terrain modifiers
FIRESTORM = "firestorm"
WHIRLWIND = "whirlwind"
EARTHQUAKE = "earthquake"
FLOOD = "flood"
NONBASIC_TERRAINS = [FIRESTORM, WHIRLWIND, EARTHQUAKE, FLOOD]


@dataclass
class DurationEffect:
    """A spell effect on a unit that expires at the caster's next turn."""
    spell: str                 # spell name
    caster: int                # side that cast it
    kind: str                  # effect tag, e.g. "shield", "freeze", "weaken"
    data: dict = field(default_factory=dict)


@dataclass
class Unit:
    id: int
    type: str                  # unit definition name
    owner: int                 # 1 (yellow) or 2 (blue)
    coord: Optional[Coord] = None      # None => in reinforcements
    damage: int = 0            # damage taken this turn
    move_used: int = 0         # movement points spent this turn
    attack_used: int = 0       # attack points spent this turn (flurry tracking)
    has_attacked: bool = False
    has_moved: bool = False
    spawned_off: bool = False  # used as a spawn source this turn
    fresh: bool = False        # spawned this turn -> cannot act
    duration_effects: List[DurationEffect] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["coord"] = list(self.coord) if self.coord is not None else None
        return d


@dataclass
class GhostMarker:
    """A phantom left when a unit repositions/blinks out during the spawn phase;
    blocks new units from entering that hex for the rest of the turn."""
    coord: Coord
    unit_type: str
    owner: int


@dataclass
class Spell:
    """An instance of a spell card in a hand or pool."""
    id: int
    name: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name}


@dataclass
class TechCard:
    index: int                 # 1..26
    name: str                  # unit name or special tech name
    is_unit: bool
    # per-side stack of spell-card ids placed under this tech (for "earliest
    # empty slot" logic). teched_by records who has unlocked it.
    spells_under: Dict[int, int] = field(default_factory=lambda: {1: 0, 2: 0})
    teched_by: Optional[int] = None
    tech_locked_by: List[int] = field(default_factory=list)  # sides who locked it (extra cost)

    def to_dict(self) -> dict:
        return {
            "index": self.index, "name": self.name, "is_unit": self.is_unit,
            "spells_under": dict(self.spells_under), "teched_by": self.teched_by,
            "tech_locked_by": list(self.tech_locked_by),
        }


@dataclass
class Board:
    index: int
    name: str
    width: int = 10
    height: int = 10
    terrain: Dict[Coord, str] = field(default_factory=dict)
    modifiers: Dict[str, Coord] = field(default_factory=dict)  # terrain-type -> coord
    base_modifiers: Dict[str, Coord] = field(default_factory=dict)  # restored on board reset
    units: Dict[int, Unit] = field(default_factory=dict)       # id -> Unit (on board OR reinforcement)
    start_hex: Dict[int, Coord] = field(default_factory=dict)  # side -> coord
    spell_hand: Dict[int, List[Spell]] = field(default_factory=lambda: {1: [], 2: []})
    ghosts: List[GhostMarker] = field(default_factory=list)
    ended_reason: Optional[str] = None   # set during the turn; resolved at end
    ended_by: Optional[int] = None       # side that caused the end
    # When a board was reset, which side must take the first/only move next.
    first_mover_after_reset: Optional[int] = None
    # necromancer-pick state after reset: side -> list of 3 choices (None until offered)
    necro_choices: Dict[int, Optional[List[str]]] = field(default_factory=lambda: {1: None, 2: None})

    # ---- derived helpers ----
    def occupant(self, c: Coord) -> Optional[Unit]:
        for u in self.units.values():
            if u.coord == c:
                return u
        return None

    def units_on_board(self, owner: Optional[int] = None) -> List[Unit]:
        out = [u for u in self.units.values() if u.coord is not None]
        if owner is not None:
            out = [u for u in out if u.owner == owner]
        return out

    def reinforcements(self, owner: int) -> List[Unit]:
        return [u for u in self.units.values() if u.coord is None and u.owner == owner]

    def necromancer(self, owner: int) -> Optional[Unit]:
        for u in self.units_on_board(owner):
            if gamedata.unit_defs()[u.type].get("is_necromancer"):
                return u
        return None

    def terrain_at(self, c: Coord) -> str:
        return self.terrain.get(c, NORMAL)

    def modifier_at(self, c: Coord) -> Optional[str]:
        for mod, coord in self.modifiers.items():
            if coord == c:
                return mod
        return None

    def to_dict(self) -> dict:
        return {
            "index": self.index, "name": self.name,
            "width": self.width, "height": self.height,
            "terrain": {f"{q},{r}": t for (q, r), t in self.terrain.items()},
            "modifiers": {m: list(c) for m, c in self.modifiers.items()},
            "units": [u.to_dict() for u in self.units.values()],
            "start_hex": {str(s): list(c) for s, c in self.start_hex.items()},
            "spell_hand": {str(s): [sp.to_dict() for sp in h] for s, h in self.spell_hand.items()},
            "ghosts": [asdict(g) | {"coord": list(g.coord)} for g in self.ghosts],
            "ended_reason": self.ended_reason,
            "ended_by": self.ended_by,
            "first_mover_after_reset": self.first_mover_after_reset,
            "necro_choices": {str(s): v for s, v in self.necro_choices.items()},
        }


@dataclass
class NetherToken:
    name: str
    owner: Optional[int] = None          # which side currently holds it (after relinquish)
    on_board: bool = False               # is it flipped/active on the table being pennied?
    facing: Optional[int] = None         # side it points toward (responsible for proactive penny)
    pennies: Dict[int, int] = field(default_factory=lambda: {1: 0, 2: 0})
    used: bool = False                   # one-time ability consumed
    locked: bool = False                 # Lock token effect

    def to_dict(self) -> dict:
        return {
            "name": self.name, "owner": self.owner, "on_board": self.on_board,
            "facing": self.facing, "pennies": dict(self.pennies),
            "used": self.used, "locked": self.locked,
        }


@dataclass
class Side:
    team: int
    souls: int = 0
    mana: int = 0
    teched: List[str] = field(default_factory=list)     # unit/ability names unlocked (buildable)
    pending_tech: List[str] = field(default_factory=list)  # teched this turn; buildable next turn
    copycat: bool = False
    thaumaturgy: bool = False
    metamagic: bool = False
    deck: List[str] = field(default_factory=list)       # draw pile (spell names)
    discard: List[str] = field(default_factory=list)
    drawn_pool: List[Spell] = field(default_factory=list)  # spells drawn this turn, unassigned
    claimed_this_turn: Dict[int, int] = field(default_factory=dict)  # board idx -> spells claimed this turn
    unlimited_mana: bool = False
    free_unit_pending: bool = False                     # Reinforce token: next unit free
    # transient per-turn flags from tokens/spells imposed by opponent
    extra_sorcery_cost: int = 0                         # Drain: extra mana to power sorceries
    spell_cost_multiplier: float = 1.0                  # Dark Ages etc
    banned_unit: Optional[str] = None                   # Treason
    draw_penalty: int = 0                               # Silence
    spells_only_research: bool = False                  # Nothing New

    def to_dict(self) -> dict:
        d = asdict(self)
        d["drawn_pool"] = [s.to_dict() for s in self.drawn_pool]
        return d


@dataclass
class ActionRecord:
    """A recorded player action used for the re-simulation undo system."""
    seq: int
    kind: str
    actor: Optional[int] = None        # unit id primarily responsible (for right-click undo)
    board: Optional[int] = None
    params: dict = field(default_factory=dict)
    result: dict = field(default_factory=dict)   # recorded outcomes (RNG, created ids)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Game:
    id: str
    num_boards: int
    boards: List[Board]
    sides: Dict[int, Side]
    tech_line: List[TechCard]
    tokens: List[NetherToken] = field(default_factory=list)
    current_side: int = 1
    turn_number: int = 1
    vp: Dict[int, int] = field(default_factory=lambda: {1: 0, 2: 0})
    vp_to_win: int = 1
    phase: str = "main"        # "main" | "gameover"
    winner: Optional[int] = None
    timer_seconds: int = 120
    turn_deadline: Optional[float] = None   # epoch seconds
    ended_turn: Dict[int, bool] = field(default_factory=dict)  # board index -> ended flag
    first_turn: bool = True    # the very first turn (no spawning for first player)
    log: List[str] = field(default_factory=list)
    # undo machinery (not serialized to client beyond a summary)
    action_log: List[ActionRecord] = field(default_factory=list)
    next_unit_id: int = 1
    next_spell_id: int = 1
    seed: int = 0

    def board(self, index: int) -> Board:
        return self.boards[index]

    def to_dict(self, include_hidden_for: Optional[int] = None) -> dict:
        """Serialize. Opponent spell hands are hidden (only counts shown) unless
        include_hidden_for matches the owner."""
        boards = []
        for b in self.boards:
            bd = b.to_dict()
            # hide opponent hands
            hand = {}
            for s in (1, 2):
                cards = b.spell_hand[s]
                if include_hidden_for == s:
                    hand[str(s)] = [c.to_dict() for c in cards]
                else:
                    hand[str(s)] = [{"id": c.id, "name": "?"} for c in cards]
            bd["spell_hand"] = hand
            boards.append(bd)
        sides = {}
        for s in (1, 2):
            sd = self.sides[s].to_dict()
            if include_hidden_for != s:
                # hide deck/discard contents and exact drawn pool from opponent
                sd["deck"] = []
                sd["discard"] = []
                sd["drawn_pool"] = [{"id": c["id"], "name": "?"} for c in sd["drawn_pool"]]
            sd["deck_count"] = len(self.sides[s].deck)
            sd["discard_count"] = len(self.sides[s].discard)
            sides[str(s)] = sd
        return {
            "id": self.id,
            "num_boards": self.num_boards,
            "boards": boards,
            "sides": sides,
            "tech_line": [t.to_dict() for t in self.tech_line],
            "tokens": [t.to_dict() for t in self.tokens],
            "current_side": self.current_side,
            "turn_number": self.turn_number,
            "vp": dict(self.vp),
            "vp_to_win": self.vp_to_win,
            "phase": self.phase,
            "winner": self.winner,
            "timer_seconds": self.timer_seconds,
            "turn_deadline": self.turn_deadline,
            "ended_turn": dict(self.ended_turn),
            "first_turn": self.first_turn,
            "log": self.log[-200:],
            "action_count": len(self.action_log),
        }
