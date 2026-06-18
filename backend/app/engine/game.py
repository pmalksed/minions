"""The Minions of Darkness rules engine.

A GameEngine wraps a Game state object and exposes validated actions. The undo
system works by snapshotting the state at the start of a turn and re-simulating
the recorded action log (minus the undone action), dropping any action that has
become illegal. This naturally yields a minimal cascade.
"""
from __future__ import annotations

import copy
import random
import time
from typing import Callable, Dict, List, Optional, Tuple

from . import data as gamedata
from . import hexgrid
from . import stats
from .state import (
    Game, Board, Side, Unit, Spell, TechCard, NetherToken, DurationEffect,
    GhostMarker, ActionRecord,
    NORMAL, WATER, GRAVEYARD, FIRESTORM, WHIRLWIND, EARTHQUAKE, FLOOD,
    NONBASIC_TERRAINS,
)
from . import boardgen

Coord = Tuple[int, int]

VP_TO_WIN = {1: 1, 2: 2, 3: 3, 4: 3, 5: 4, 6: 4, 7: 5, 8: 5, 9: 6, 10: 6}

OPP = {1: 2, 2: 1}


class RuleError(Exception):
    pass


# ============================================================
# Setup
# ============================================================

def build_tech_line(rng: random.Random) -> List[TechCard]:
    """26 tech cards. Per the spec the first 23 positions are the units (split
    into a group of 12 and a group of 11 at random, each sorted by index, then
    re-interleaved ABAB... to keep games fresh), and the 3 special abilities
    (Copycat, Thaumaturgy, Metamagic) are appended at the end."""
    units = gamedata.tech_unit_names()      # 23 unit names in index order (1..23)
    name_of = {i: n for i, n in enumerate(units, start=1)}
    for j, n in enumerate(gamedata.SPECIAL_TECHS, start=24):
        name_of[j] = n                       # 24 Copycat, 25 Thaumaturgy, 26 Metamagic

    unit_idxs = list(range(1, 24))           # 1..23
    rng.shuffle(unit_idxs)
    group_a = sorted(unit_idxs[:12])
    group_b = sorted(unit_idxs[12:])         # 11
    order: List[int] = []
    for i in range(12):
        order.append(group_a[i])
        if i < len(group_b):
            order.append(group_b[i])
    order += [24, 25, 26]                    # specials at the end, in index order

    return [TechCard(index=idx, name=name_of[idx], is_unit=(idx <= 23)) for idx in order]


def build_deck(rng: random.Random) -> List[str]:
    deck: List[str] = []
    for name, sdef in gamedata.spell_defs().items():
        copies = 2 if sdef.get("rare") else 10
        deck.extend([name] * copies)
    rng.shuffle(deck)
    return deck


def new_game(game_id: str, num_boards: int = 2, seed: Optional[int] = None,
             scenario: Optional[str] = None) -> "GameEngine":
    if seed is None:
        seed = random.randrange(1 << 30)
    rng = random.Random(seed)
    boards = boardgen.make_boards(num_boards, seed)
    sides = {1: Side(team=1), 2: Side(team=2)}
    for s in (1, 2):
        sides[s].deck = build_deck(random.Random(seed * 7 + s))
    tech_line = build_tech_line(rng)
    tokens = [NetherToken(name=n) for n in gamedata.token_defs().keys()]
    rng.shuffle(tokens)
    g = Game(
        id=game_id, num_boards=num_boards, boards=boards, sides=sides,
        tech_line=tech_line, tokens=tokens, vp_to_win=VP_TO_WIN[num_boards],
        seed=seed,
    )
    eng = GameEngine(g)
    eng._initial_setup()
    if scenario:
        eng.apply_scenario(scenario)
    return eng


class GameEngine:
    def __init__(self, game: Game):
        self.g = game
        self._snapshot: Optional[Game] = None
        # During replay these hold the recorded created-id queues for the action
        # currently being dispatched, so IDs stay stable across re-simulation
        # even when an earlier id-allocating action was removed.
        self._cur_rec: Optional[ActionRecord] = None
        self._cur_replay: bool = False
        self._unit_id_q: Optional[List[int]] = None
        self._spell_id_q: Optional[List[int]] = None

    # ---------- ids ----------
    def _new_unit_id(self) -> int:
        # reuse a recorded id during replay so references stay valid
        if self._cur_replay and self._unit_id_q:
            uid = self._unit_id_q.pop(0)
            self.g.next_unit_id = max(self.g.next_unit_id, uid + 1)
            return uid
        i = self.g.next_unit_id
        self.g.next_unit_id += 1
        if self._cur_rec is not None and not self._cur_replay:
            self._cur_rec.result.setdefault("created_unit_ids", []).append(i)
        return i

    def _new_spell_id(self) -> int:
        if self._cur_replay and self._spell_id_q:
            sid = self._spell_id_q.pop(0)
            self.g.next_spell_id = max(self.g.next_spell_id, sid + 1)
            return sid
        i = self.g.next_spell_id
        self.g.next_spell_id += 1
        if self._cur_rec is not None and not self._cur_replay:
            self._cur_rec.result.setdefault("created_spell_ids", []).append(i)
        return i

    # ---------- initial setup ----------
    def _initial_setup(self):
        g = self.g
        for b in g.boards:
            for s in (1, 2):
                self._place_starting_force(b, s, necro_type="Necromancer")
            # extra zombie in reinforcements at game start (each board, each side)
            for s in (1, 2):
                self._make_unit(b, s, "Zombie", coord=None)
        # second player gets +6 souls per board
        g.sides[2].souls += 6 * g.num_boards
        g.log.append(f"New game: {g.num_boards} board(s), first to {g.vp_to_win} VP.")
        self.begin_turn(initial=True)

    def _place_starting_force(self, board: Board, side: int, necro_type: str):
        start = board.start_hex[side]
        necro = self._make_unit(board, side, necro_type, coord=start)
        # 6 zombies around the necromancer on legal empty hexes
        placed = 0
        for nb in hexgrid.neighbors(start):
            if placed >= 6:
                break
            if not hexgrid.in_diamond(nb, board.width, board.height):
                continue
            if board.occupant(nb) is not None:
                continue
            z = Unit(id=0, type="Zombie", owner=side, coord=nb)
            if not stats.can_enter_terrain(z, board, nb):
                continue
            self._make_unit(board, side, "Zombie", coord=nb)
            placed += 1
        return necro

    def _make_unit(self, board: Board, side: int, utype: str, coord: Optional[Coord]) -> Unit:
        u = Unit(id=self._new_unit_id(), type=utype, owner=side, coord=coord)
        board.units[u.id] = u
        return u

    # ---------- debug / QA scenarios ----------
    def apply_scenario(self, name: str):
        """Set up a hand-crafted situation for QA. Re-snapshots afterwards so the
        scenario becomes the new turn-start baseline (undo-safe)."""
        g = self.g
        if name == "skirmish":
            self._scenario_skirmish()
        elif name == "graveyards":
            self._scenario_graveyards()
        elif name == "cascade":
            self._scenario_cascade()
        # re-snapshot so the scenario is the undo baseline
        self._take_snapshot()
        g.action_log = []

    def _free_adj(self, b, coord, owner_to_remove=None):
        """A hex adjacent to coord that is empty (optionally after removing a
        friendly guard zombie of owner_to_remove)."""
        for nb in hexgrid.neighbors(coord):
            occ = b.occupant(nb)
            if occ is None and hexgrid.in_diamond(nb, b.width, b.height) and b.terrain_at(nb) != WATER:
                return nb
        if owner_to_remove is not None:
            for nb in hexgrid.neighbors(coord):
                occ = b.occupant(nb)
                if occ and occ.owner == owner_to_remove and occ.type == "Zombie":
                    del b.units[occ.id]
                    return nb
        return None

    def _scenario_skirmish(self):
        g = self.g
        # allow spawning immediately (so QA can test the spawn phase this turn)
        g.first_turn = False
        # On EVERY board: a side-1 Shadowlord adjacent to side 2's Necromancer.
        for b in g.boards:
            enemy_necro = b.necromancer(2)
            if enemy_necro is None:
                continue
            freed = self._free_adj(b, enemy_necro.coord, owner_to_remove=2)
            if freed is not None:
                self._make_unit(b, 1, "Shadowlord", coord=freed)
        b0 = g.boards[0]
        necro1 = b0.necromancer(1)
        # Flurry demo: an Imp (atk 4 Flurry) next to two 1-defense enemy zombies.
        spot = next((nb for nb in hexgrid.neighbors(necro1.coord)
                     if b0.occupant(nb) is None and b0.terrain_at(nb) != WATER), None)
        if spot is not None:
            self._make_unit(b0, 1, "Imp", coord=spot)
            placed = 0
            for nb in hexgrid.neighbors(spot):
                if placed >= 2:
                    break
                if b0.occupant(nb) is None and hexgrid.in_diamond(nb, b0.width, b0.height) \
                   and b0.terrain_at(nb) != WATER:
                    self._make_unit(b0, 2, "Zombie", coord=nb)
                    placed += 1
        # A Goblin (spawns the Earthquake terrain) for the terrain-spawn demo.
        gspot = next((c for c in hexgrid.diamond_coords(b0.width, b0.height)
                      if b0.occupant(c) is None and b0.terrain_at(c) == NORMAL
                      and 3 <= hexgrid.distance(c, necro1.coord) <= 4), None)
        if gspot is not None:
            self._make_unit(b0, 1, "Goblin", coord=gspot)
        g.sides[1].teched = ["Skeleton", "Imp", "Lich", "Sorcerer", "Goblin", "Shrieker"]
        g.sides[1].souls = 30
        g.log.append("Scenario 'skirmish': kill side 2's Necromancer (Shadowlord), flurry-split "
                     "with the Imp, spawn a unit or Earthquake terrain (Goblin), reach VP to win.")

    def _scenario_graveyards(self):
        """Side 1 controls 8 graveyards. End turn twice (each side) and the
        8-graveyard auto-win fires at the start of side 1's next turn."""
        g = self.g
        b = g.boards[0]
        # clear the board and rebuild a clean setup
        b.units = {}
        b.modifiers = dict(getattr(b, "base_modifiers", {}))
        # 8 graveyard hexes in a block near side 1's start, each holding a side-1 unit
        gy_hexes = [(q, r) for r in range(1, 3) for q in range(1, 5)]  # 2x4 = 8
        for c in gy_hexes:
            b.terrain[c] = GRAVEYARD
        # side 1 necromancer + zombies occupy all 8 graveyards
        self._make_unit(b, 1, "Necromancer", coord=gy_hexes[0])
        for c in gy_hexes[1:]:
            self._make_unit(b, 1, "Zombie", coord=c)
        # side 2 necromancer in the far corner with a couple of guards
        n2 = (b.width - 2, b.height - 2)
        b.terrain[n2] = NORMAL
        self._make_unit(b, 2, "Necromancer", coord=n2)
        g.sides[1].souls = 20
        g.log.append("Scenario 'graveyards': side 1 holds 8 graveyards. End Turn (side 1), "
                     "End Turn (side 2); at the start of side 1's next turn the board auto-wins.")

    def _scenario_cascade(self):
        """A clean line of 4 side-1 units so QA can chain dependent moves and
        trigger the >2-cascade undo confirmation."""
        g = self.g
        g.first_turn = False
        b = g.boards[0]
        # clear a horizontal strip on row r=4 and place 4 units at q=1..4 (q=0 open)
        row = 4
        for q in range(0, 6):
            occ = b.occupant((q, row))
            if occ:
                del b.units[occ.id]
            if b.terrain.get((q, row)) != NORMAL:
                b.terrain[(q, row)] = NORMAL
        for q in range(1, 5):
            self._make_unit(b, 1, "Skeleton", coord=(q, row))
        g.sides[1].souls = 20
        g.log.append("Scenario 'cascade': move (1,4)->(0,4), then (2,4)->(1,4), (3,4)->(2,4), "
                     "(4,4)->(3,4). Right-click the unit on (0,4) to undo -> a >2-cascade "
                     "confirmation dialog appears.")

    # ============================================================
    # Turn lifecycle
    # ============================================================
    def begin_turn(self, initial: bool = False):
        g = self.g
        side = g.sides[g.current_side]
        # reset per-turn unit flags & damage for ALL units on ALL boards
        for b in g.boards:
            for u in list(b.units.values()):
                u.damage = 0
                u.move_used = 0
                u.attack_used = 0
                u.has_attacked = False
                u.has_moved = False
                u.spawned_off = False
                u.fresh = False
        # expire duration effects cast BY the side now starting its turn
        for b in g.boards:
            for u in b.units_on_board():
                u.duration_effects = [e for e in u.duration_effects if e.caster != g.current_side]
        # clear resignation lock for the side that now takes its first move
        for b in g.boards:
            if b.first_mover_after_reset == g.current_side:
                b.first_mover_after_reset = None
        # merge teched-this-turn into buildable set
        if side.pending_tech:
            for name in side.pending_tech:
                if name not in side.teched:
                    side.teched.append(name)
            side.pending_tech = []
        # mana reset
        side.mana = 0
        if any(stats.udef(b.necromancer(g.current_side)).get("mana_bonus", 0) > 0
               for b in g.boards if b.necromancer(g.current_side)):
            side.unlimited_mana = True
            side.mana = 99
        else:
            side.unlimited_mana = False
            # Sorcerer's Lair mana hexes: +1 mana per controlled mana hex
            for b in g.boards:
                if b.ended_reason is not None:
                    continue
                for u in b.units_on_board(g.current_side):
                    if b.terrain_at(u.coord) == "mana":
                        side.mana += 1
        # zombie necromancer bonus
        for b in g.boards:
            nec = b.necromancer(g.current_side)
            if nec and stats.udef(nec).get("zombie_bonus", 0):
                for _ in range(stats.udef(nec)["zombie_bonus"]):
                    self._make_unit(b, g.current_side, "Zombie", coord=None)
        # draw spells: N+1 minus penalties
        draw_n = g.num_boards + 1 - side.draw_penalty
        side.draw_penalty = 0
        side.drawn_pool = []
        side.claimed_this_turn = {}
        for _ in range(max(0, draw_n)):
            self._draw_one(g.current_side)
        # flip one new netherworld token toward this side
        self._flip_token(g.current_side)
        # auto-penny tokens for this side
        self._auto_penny(g.current_side)
        # snapshot for undo
        self._take_snapshot()
        g.action_log = []
        g.turn_deadline = None if g.timer_seconds <= 0 else time.time() + g.timer_seconds

    def check_timer(self) -> bool:
        """If the turn timer has expired, auto-resolve necro choices and end the
        turn. Returns True if the turn was force-ended."""
        g = self.g
        if g.phase == "gameover":
            return False
        if g.turn_deadline is not None and time.time() >= g.turn_deadline:
            self._auto_resolve_necro_choices()
            self.end_turn()
            return True
        return False

    def _auto_resolve_necro_choices(self):
        """At time-out, randomly pick necromancers for boards awaiting a choice
        for the side whose turn it is."""
        g = self.g
        for b in g.boards:
            choices = b.necro_choices.get(g.current_side)
            if choices:
                rng = random.Random(g.seed * 13 + b.index + g.turn_number)
                self.choose_necromancer(b.index, rng.choice(choices))

    def _draw_one(self, side_no: int, to_pool: bool = True) -> Optional[Spell]:
        side = self.g.sides[side_no]
        if not side.deck:
            # reshuffle discard
            if side.discard:
                side.deck = list(side.discard)
                side.discard = []
                random.Random(self.g.seed * 13 + self.g.turn_number * 17 + side_no).shuffle(side.deck)
            else:
                # give a blank placeholder
                sp = Spell(id=self._new_spell_id(), name="Blank")
                if to_pool:
                    side.drawn_pool.append(sp)
                return sp
        name = side.deck.pop()
        sp = Spell(id=self._new_spell_id(), name=name)
        if to_pool:
            side.drawn_pool.append(sp)
        return sp

    def _flip_token(self, side_no: int):
        for tok in self.g.tokens:
            if not tok.on_board and tok.owner is None and not tok.used and not tok.locked:
                tok.on_board = True
                tok.facing = side_no
                tok.pennies = {1: 0, 2: 0}
                self.g.log.append(f"Side {side_no} flipped Netherworld token: {tok.name}.")
                return

    def _auto_penny(self, side_no: int):
        """At start of turn, penny all this side's relevant tokens minimally,
        drawing from the bank earliest-first."""
        g = self.g
        side = g.sides[side_no]
        opp = OPP[side_no]
        for tok in g.tokens:
            if not tok.on_board:
                continue
            # required to keep: if facing us, need strictly more than opp; else >= opp
            need = tok.pennies[opp] + (1 if tok.facing == side_no else 0)
            cur = tok.pennies[side_no]
            if cur >= need:
                continue
            delta = need - cur
            if side.souls >= delta:
                side.souls -= delta
                tok.pennies[side_no] = need

    def _take_snapshot(self):
        snap = copy.deepcopy(self.g)
        snap.action_log = []
        self._snapshot = snap

    # ============================================================
    # Action framework (validate -> apply -> log; re-sim for undo)
    # ============================================================
    def _record(self, kind: str, actor: Optional[int], board: Optional[int],
                params: dict, result: dict):
        rec = ActionRecord(seq=len(self.g.action_log), kind=kind, actor=actor,
                           board=board, params=params, result=result)
        self.g.action_log.append(rec)
        return rec

    def _dispatch(self, rec: ActionRecord, replay: bool):
        fn = getattr(self, "_do_" + rec.kind)
        self._cur_rec = rec
        self._cur_replay = replay
        self._unit_id_q = list(rec.result.get("created_unit_ids", [])) if replay else None
        self._spell_id_q = list(rec.result.get("created_spell_ids", [])) if replay else None
        try:
            fn(rec, replay)
        finally:
            self._cur_rec = None
            self._cur_replay = False
            self._unit_id_q = None
            self._spell_id_q = None

    def _resimulate(self, kept_log: List[ActionRecord]) -> int:
        """Restore the turn-start snapshot and replay kept_log, dropping any
        action that becomes illegal. Returns the number of dropped actions."""
        assert self._snapshot is not None
        restored = copy.deepcopy(self._snapshot)
        restored.action_log = []
        # keep meta that lives on the live object
        restored.log = self.g.log
        self.g = restored
        dropped = 0
        new_log: List[ActionRecord] = []
        for rec in kept_log:
            try:
                self._dispatch(rec, replay=True)
                rec.seq = len(new_log)
                new_log.append(rec)
            except RuleError:
                dropped += 1
        self.g.action_log = new_log
        return dropped

    def undo_actions(self, predicate: Callable[[ActionRecord], bool],
                     confirm: bool = False) -> dict:
        """Remove all actions matching predicate, re-simulate. If the cascade of
        additionally-dropped actions would exceed 2 and confirm is False, abort
        and report the count."""
        target = [r for r in self.g.action_log if predicate(r)]
        if not target:
            return {"ok": False, "error": "nothing to undo"}
        kept = [r for r in self.g.action_log if not predicate(r)]
        # dry-run on a copy to count cascade
        saved = copy.deepcopy(self.g)
        dropped = self._resimulate([copy.deepcopy(r) for r in kept])
        cascade = dropped
        if cascade > 2 and not confirm:
            # revert
            self.g = saved
            return {"ok": False, "needs_confirm": True, "cascade": cascade + len(target)}
        return {"ok": True, "undone": len(target), "cascade": cascade}

    def undo_unit(self, board_idx: int, unit_id: int, confirm: bool = False) -> dict:
        """Right-click undo. For a unit in reinforcements, un-buy it (only if it
        was bought this turn). For a unit on the board, undo its move/attack/
        spawn/terrain actions this turn (but not the buy that created it)."""
        board = self.g.boards[board_idx]
        unit = board.units.get(unit_id)
        if unit is not None and unit.coord is None:
            return self.undo_actions(
                lambda r: r.actor == unit_id and r.board == board_idx and r.kind == "buy",
                confirm,
            )
        return self.undo_actions(
            lambda r: r.actor == unit_id and r.board == board_idx
            and r.kind in ("move", "attack", "spawn", "spawn_terrain", "blink_ability"),
            confirm,
        )

    def undo_last(self, confirm: bool = False) -> dict:
        if not self.g.action_log:
            return {"ok": False, "error": "nothing to undo"}
        last_seq = self.g.action_log[-1].seq
        return self.undo_actions(lambda r: r.seq == last_seq, confirm)

    # ============================================================
    # Movement
    # ============================================================
    def _passable_step(self, board: Board, unit: Unit) -> Callable[[Coord], bool]:
        def fn(c: Coord) -> bool:
            if not hexgrid.in_diamond(c, board.width, board.height):
                return False
            if not stats.can_enter_terrain(unit, board, c):
                return False
            occ = board.occupant(c)
            if occ is not None:
                if stats.is_flying(unit):
                    return True  # flying passes through anyone
                return occ.owner == unit.owner  # pass through friendly only
            return True
        return fn

    def _can_stop(self, board: Board, unit: Unit) -> Callable[[Coord], bool]:
        def fn(c: Coord) -> bool:
            if not hexgrid.in_diamond(c, board.width, board.height):
                return False
            if not stats.can_enter_terrain(unit, board, c):
                return False
            if board.occupant(c) is not None:
                return False
            if any(g.coord == c for g in board.ghosts):
                return False
            return True
        return fn

    def move_unit(self, board_idx: int, unit_id: int, dest: Coord) -> dict:
        dest = tuple(dest)
        rec = ActionRecord(seq=0, kind="move", actor=unit_id, board=board_idx,
                           params={"dest": list(dest)}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True}

    def _do_move(self, rec: ActionRecord, replay: bool):
        g = self.g
        board = g.boards[rec.board]
        unit = board.units.get(rec.actor)
        dest = tuple(rec.params["dest"])
        if unit is None or unit.coord is None:
            raise RuleError("no such unit on board")
        self._check_can_act(unit)
        if unit.has_attacked:
            raise RuleError("unit already attacked; cannot move")
        if unit.spawned_off:
            raise RuleError("unit already used to spawn")
        # Sticky: cannot move while adjacent to an enemy with a Sticky effect
        for other in board.units_on_board():
            if other.owner != unit.owner and any(e.kind == "sticky" for e in other.duration_effects):
                if hexgrid.distance(unit.coord, other.coord) <= 1:
                    raise RuleError("held in place (Sticky)")
        remaining = stats.effective_movement(unit) - unit.move_used
        if remaining <= 0:
            raise RuleError("no movement left")
        path = hexgrid.find_path(
            unit.coord, dest, remaining,
            self._passable_step(board, unit), self._can_stop(board, unit),
        )
        if path is None:
            raise RuleError("no legal path")
        steps = len(path) - 1
        unit.move_used += steps
        unit.has_moved = True
        unit.coord = dest

    def _check_can_act(self, unit: Unit):
        if unit.owner != self.g.current_side:
            raise RuleError("not your unit")
        if unit.fresh:
            raise RuleError("unit was spawned this turn")
        if unit.spawned_off:
            raise RuleError("unit was used to spawn this turn")
        bi = self._board_index_of(unit)
        if bi >= 0 and self.g.boards[bi].ended_reason is not None:
            raise RuleError("board has ended this turn")
        if self._board_locked_for_current(unit):
            raise RuleError("cannot act on this board this turn")

    def _board_locked_for_current(self, unit: Unit) -> bool:
        b = self.g.boards[self._board_index_of(unit)]
        if b.first_mover_after_reset is not None and b.first_mover_after_reset != self.g.current_side:
            return True
        return False

    def _board_index_of(self, unit: Unit) -> int:
        for b in self.g.boards:
            if unit.id in b.units:
                return b.index
        return -1

    # ============================================================
    # Attack
    # ============================================================
    def attack(self, board_idx: int, unit_id: int, target_id: int,
               amount: Optional[int] = None) -> dict:
        rec = ActionRecord(seq=0, kind="attack", actor=unit_id, board=board_idx,
                           params={"target": target_id, "amount": amount}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True, "result": rec.result}

    def _do_attack(self, rec: ActionRecord, replay: bool):
        g = self.g
        board = g.boards[rec.board]
        unit = board.units.get(rec.actor)
        target = board.units.get(rec.params["target"])
        if unit is None or unit.coord is None:
            raise RuleError("no attacker")
        if target is None or target.coord is None:
            raise RuleError("no target")
        self._check_can_act(unit)
        if not stats.can_attack(unit):
            raise RuleError("unit cannot attack (frozen)")
        if target.owner == unit.owner:
            raise RuleError("cannot attack friendly")
        rng = stats.effective_range(unit)
        if hexgrid.distance(unit.coord, target.coord) > rng:
            raise RuleError("target out of range")
        # Force Back: caster's side cannot attack this unit for the rest of the turn
        for e in target.duration_effects:
            if e.kind == "cannot_be_attacked_by" and e.data.get("side") == unit.owner:
                raise RuleError("cannot attack this unit (Force Back)")
        # Taunt: if an enemy taunting unit is adjacent to the attacker, it must be the target
        for other in board.units_on_board():
            if other.owner != unit.owner and other.id != target.id:
                if any(e.kind == "taunt" for e in other.duration_effects):
                    if hexgrid.distance(unit.coord, other.coord) <= 1 and not any(
                        e.kind == "taunt" for e in target.duration_effects):
                        raise RuleError("must attack the taunting unit")
        # Absorb: first attack against the target is nullified
        absorb = next((e for e in target.duration_effects if e.kind == "absorb"), None)
        if absorb is not None:
            target.duration_effects.remove(absorb)
            unit.has_attacked = True
            unit.attack_used += 1
            rec.result.setdefault("absorbed", []).append(target.id)
            return
        lumbering = stats.is_lumbering(unit)
        flurry = stats.has_flurry(unit)
        if lumbering and unit.has_moved:
            raise RuleError("lumbering unit moved; cannot attack")
        atype, aval = stats.attack_value(unit)

        if atype == "skull":
            if unit.has_attacked:
                raise RuleError("already attacked")
            self._apply_skull(board, unit, target, rec)
            unit.has_attacked = True
            unit.attack_used += 1
            return
        if atype == "unsummon":
            # may unsummon up to aval times (e.g. *** = 3). Each call = 1 use.
            if unit.attack_used >= aval:
                raise RuleError("no unsummon attacks left")
            self._apply_unsummon(board, unit, target, rec)
            unit.attack_used += 1
            if unit.attack_used >= aval:
                unit.has_attacked = True
            else:
                unit.has_attacked = True  # still flags as attacked (can't move)
            return
        # numeric
        total = aval
        if not flurry:
            if unit.has_attacked:
                raise RuleError("already attacked")
            dmg = total
            self._deal_damage(board, unit, target, dmg, rec)
            unit.has_attacked = True
            unit.attack_used = total
        else:
            remaining = total - unit.attack_used
            if remaining <= 0:
                raise RuleError("no attack points left")
            spend = rec.params.get("amount")
            if spend is None:
                # default: spend as many as needed to kill, capped by remaining
                need = max(1, stats.effective_defense(target) - target.damage)
                spend = min(remaining, need)
            spend = max(1, min(spend, remaining))
            self._deal_damage(board, unit, target, spend, rec)
            unit.attack_used += spend
            unit.has_attacked = True

    def _deal_damage(self, board, attacker, target, dmg, rec, is_retaliation=False):
        target.damage += dmg
        rec.result.setdefault("damaged", []).append({"unit": target.id, "amount": dmg})
        retaliate = [e for e in target.duration_effects if e.kind in ("thorns", "counterattack")]
        target_coord = target.coord
        if target.damage >= stats.effective_defense(target):
            self._unit_dies(board, attacker.owner, target, rec)
        # retaliation: only on a direct attack, only if the attacker is alive and in range
        if not is_retaliation and retaliate and attacker.id in board.units and attacker.coord is not None:
            if target_coord is not None and hexgrid.distance(target_coord, attacker.coord) <= stats.effective_range(target):
                e = retaliate[0]
                if e.kind == "thorns":
                    back = e.data.get("amount", 1)
                else:  # counterattack: deal the target's own attack damage back
                    at, av = stats.attack_value(target)
                    back = av if at == "num" else 1
                self._deal_damage(board, target, attacker, back, rec, is_retaliation=True)

    def _apply_skull(self, board, attacker, target, rec):
        if stats.is_necromancer(target):
            return  # necromancers immune to skull
        self._unit_dies(board, attacker.owner, target, rec, lethal=True)

    def _apply_unsummon(self, board, attacker, target, rec):
        # ward: spell-like? unsummon is an attack, not a spell; ignore ward here.
        if stats.is_persistent(target):
            # persistent: takes 1 damage instead of being returned
            self._deal_damage(board, attacker, target, 1, rec)
            return
        self._return_to_reinforcements(board, target, rec)

    def _unit_dies(self, board, killer_side, target, rec, lethal=False):
        # Undying: the first time it would die, resummon at full health and clear
        # its duration spells (so it only triggers once).
        if any(e.kind == "undying" for e in target.duration_effects):
            target.damage = 0
            target.duration_effects = []
            rec.result.setdefault("undying", []).append(target.id)
            return
        # soul_catcher duration effect: unsummon instead of die
        if any(e.kind == "soul_catcher" for e in target.duration_effects):
            self._return_to_reinforcements(board, target, rec)
            return
        if stats.is_necromancer(target):
            # necromancer death -> board lost by target.owner
            self._mark_board_end(board, reason="necromancer_killed", by=killer_side)
            return
        # rebate to owner of dead unit
        rebate = stats.udef(target).get("rebate", 0)
        self.g.sides[target.owner].souls += rebate
        rec.result.setdefault("died", []).append({"unit": target.id, "type": target.type,
                                                   "owner": target.owner, "coord": list(target.coord)})
        del board.units[target.id]

    # ---- spell-facing damage/effect helpers (by_side attribution) ----
    def damage_unit(self, board, target, dmg, by_side, rec):
        target.damage += dmg
        rec.result.setdefault("damaged", []).append({"unit": target.id, "amount": dmg})
        if target.damage >= stats.effective_defense(target):
            self._unit_dies(board, by_side, target, rec)

    def kill_unit(self, board, target, by_side, rec):
        if stats.is_necromancer(target):
            return False
        self._unit_dies(board, by_side, target, rec, lethal=True)
        return True

    def unsummon_unit(self, board, target, rec, by_side=None):
        if stats.is_persistent(target):
            self.damage_unit(board, target, 1, by_side or self.g.current_side, rec)
            return
        self._return_to_reinforcements(board, target, rec)

    def add_duration(self, unit, spell, kind, data=None):
        unit.duration_effects.append(DurationEffect(spell=spell, caster=self.g.current_side,
                                                    kind=kind, data=data or {}))

    def spell_move(self, board, unit, dest, max_hexes, leave_ghost=False, ignore_block=False):
        dest = tuple(dest)
        if not hexgrid.in_diamond(dest, board.width, board.height):
            raise RuleError("off board")
        if board.occupant(dest) is not None:
            raise RuleError("destination occupied")
        if any(gm.coord == dest for gm in board.ghosts):
            raise RuleError("destination blocked")
        if not stats.can_enter_terrain(unit, board, dest):
            raise RuleError("terrain forbids unit")
        if hexgrid.distance(unit.coord, dest) > max_hexes:
            raise RuleError("too far")
        origin = unit.coord
        unit.coord = dest
        if leave_ghost and origin is not None:
            board.ghosts.append(GhostMarker(coord=origin, unit_type=unit.type, owner=unit.owner))

    def _return_to_reinforcements(self, board, unit, rec):
        # Persistent units can never be sent to reinforcements; per spec they
        # take 1 damage instead. (Most callers pre-check, but guard centrally.)
        if stats.is_persistent(unit):
            self.damage_unit(board, unit, 1, self.g.current_side, rec)
            return
        rec.result.setdefault("unsummoned", []).append({"unit": unit.id, "coord": list(unit.coord)})
        unit.coord = None
        unit.damage = 0
        unit.duration_effects = []

    def _mark_board_end(self, board: Board, reason: str, by: int):
        if board.ended_reason is None:
            board.ended_reason = reason
            board.ended_by = by
            self.g.log.append(f"Board '{board.name}' ended: {reason} by side {by}.")

    # ============================================================
    # Buying units
    # ============================================================
    def buy_unit(self, board_idx: int, utype: str) -> dict:
        rec = ActionRecord(seq=0, kind="buy", actor=None, board=board_idx,
                           params={"utype": utype}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True, "result": rec.result}

    def _do_buy(self, rec: ActionRecord, replay: bool):
        g = self.g
        side_no = g.current_side
        side = g.sides[side_no]
        board = g.boards[rec.board]
        utype = rec.params["utype"]
        udef = gamedata.unit_defs().get(utype)
        if udef is None or udef.get("is_necromancer"):
            raise RuleError("cannot buy that unit")
        if utype != "Zombie" and utype not in side.teched:
            raise RuleError("unit not teched")
        if side.banned_unit == utype:
            raise RuleError("unit banned this turn (Treason)")
        cost = udef["cost"]
        free = side.free_unit_pending
        pay = 0 if free else cost
        if side.souls < pay:
            raise RuleError("not enough souls")
        side.souls -= pay
        if free:
            side.free_unit_pending = False
            rec.result["was_free"] = True
        u = self._make_unit(board, side_no, utype, coord=None)
        rec.result["unit_id"] = u.id
        rec.actor = u.id

    # ============================================================
    # Spawning
    # ============================================================
    def spawn_unit(self, board_idx: int, unit_id: int, dest: Coord) -> dict:
        dest = tuple(dest)
        rec = ActionRecord(seq=0, kind="spawn", actor=unit_id, board=board_idx,
                           params={"dest": list(dest)}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True}

    def _do_spawn(self, rec: ActionRecord, replay: bool):
        g = self.g
        side_no = g.current_side
        board = g.boards[rec.board]
        dest = tuple(rec.params["dest"])
        if g.first_turn and g.current_side == self._first_player():
            raise RuleError("cannot spawn on the first turn")
        if board.ended_reason is not None:
            raise RuleError("board has ended this turn")
        if board.first_mover_after_reset is not None and board.first_mover_after_reset != side_no:
            raise RuleError("cannot act on this board this turn")
        # find the reinforcement unit
        unit = board.units.get(rec.actor)
        if unit is None or unit.coord is not None:
            raise RuleError("unit not in reinforcements")
        if unit.owner != side_no:
            raise RuleError("not your unit")
        # validate placement: empty, in-diamond, terrain-legal, adjacent to a spawn source
        if not hexgrid.in_diamond(dest, board.width, board.height):
            raise RuleError("off board")
        if board.occupant(dest) is not None:
            raise RuleError("hex occupied")
        if any(gm.coord == dest for gm in board.ghosts):
            raise RuleError("hex blocked by ghost")
        if not stats.can_enter_terrain(unit, board, dest):
            raise RuleError("terrain forbids unit")
        if not self._adjacent_to_spawn_source(board, side_no, dest):
            raise RuleError("not adjacent to a spawn source")
        unit.coord = dest
        unit.fresh = True
        # mark the spawn source(s) as having been spawned off
        for nb in hexgrid.neighbors(dest):
            occ = board.occupant(nb)
            if occ and occ.owner == side_no and stats.has_spawn(occ) and not occ.fresh:
                occ.spawned_off = True
                break

    def _adjacent_to_spawn_source(self, board: Board, side_no: int, dest: Coord) -> bool:
        for nb in hexgrid.neighbors(dest):
            occ = board.occupant(nb)
            if occ and occ.owner == side_no and stats.has_spawn(occ) and not occ.fresh:
                return True
        # Farspawn: a unit with the farspawn effect can spawn up to 2 hexes away
        for u in board.units_on_board(side_no):
            if not u.fresh and stats.has_spawn(u) and any(
                e.kind == "farspawn" for e in u.duration_effects):
                if hexgrid.distance(u.coord, dest) <= 2:
                    return True
        return False

    def _first_player(self) -> int:
        return 1

    # ============================================================
    # End of turn
    # ============================================================
    def end_board_turn(self, board_idx: int) -> dict:
        self.g.ended_turn[board_idx] = True
        if all(self.g.ended_turn.get(b.index, False) for b in self.g.boards
               if b.ended_reason is None):
            return self.end_turn()
        return {"ok": True, "ended_all": False}

    def end_turn(self) -> dict:
        g = self.g
        actor_side = g.current_side
        # Impending Doom: destroy marked units owned by the side whose turn is ending
        for b in g.boards:
            for u in list(b.units_on_board(actor_side)):
                dm = next((e for e in u.duration_effects if e.kind == "impending_doom"), None)
                if dm is not None:
                    rec = ActionRecord(seq=-1, kind="_doom", result={})
                    self.kill_unit(b, u, dm.data.get("by", OPP[actor_side]), rec)
        # 1. clear damage handled at begin_turn; here remove unspent mana
        g.sides[actor_side].mana = 0
        # 2. distribute undrawn spells: each board with no spell gets a random one
        self._distribute_end_of_turn_spells(actor_side)
        # 3. income for the side that just moved
        self._collect_income(actor_side)
        # 4. resolve token relinquishes
        self._resolve_tokens(actor_side)
        # 5. resolve ended boards (necromancer kills / resignation / graveyard)
        self._resolve_ended_boards()
        # 6. check win
        self._check_win()
        if g.phase == "gameover":
            return {"ok": True, "winner": g.winner}
        # 7. clear ghosts, advance side; reset this side's transient debuffs/buffs
        for b in g.boards:
            b.ghosts = []
        s = g.sides[actor_side]
        s.spell_cost_multiplier = 1.0
        s.extra_sorcery_cost = 0
        s.banned_unit = None
        s.spells_only_research = False
        s.free_unit_pending = False
        g.first_turn = False
        g.current_side = OPP[actor_side]
        g.turn_number += 1
        g.ended_turn = {}
        # check start-of-turn graveyard auto-win for new side
        self._check_graveyard_wins()
        self._check_win()
        if g.phase == "gameover":
            return {"ok": True, "winner": g.winner}
        self.begin_turn()
        return {"ok": True, "next_side": g.current_side}

    def _distribute_end_of_turn_spells(self, side_no: int):
        g = self.g
        side = g.sides[side_no]
        pool = list(side.drawn_pool)
        rng = random.Random(g.seed * 31 + g.turn_number)
        rng.shuffle(pool)
        # Boards that did NOT receive one of this turn's spells get a random one.
        for b in g.boards:
            if b.ended_reason is not None:
                continue
            if side.claimed_this_turn.get(b.index, 0) == 0 and pool:
                b.spell_hand[side_no].append(pool.pop())
        # any remaining unassigned spells advance under the tech line
        for sp in pool:
            self._place_spell_under_tech(side_no, sp)
        side.drawn_pool = []

    def _place_spell_under_tech(self, side_no: int, spell: Spell):
        """Place a spell under the earliest tech card lacking one from this side."""
        for tc in self.g.tech_line:
            if tc.teched_by == OPP[side_no]:
                continue
            if tc.spells_under[side_no] == 0 and tc.teched_by is None:
                tc.spells_under[side_no] = 1
                self.g.sides[side_no].discard.append(spell.name)
                return
        # all slots filled; just discard
        self.g.sides[side_no].discard.append(spell.name)

    def _collect_income(self, side_no: int):
        g = self.g
        total = 0
        for b in g.boards:
            if b.ended_reason is not None:
                continue
            total += 2
            for u in b.units_on_board(side_no):
                if b.terrain_at(u.coord) == GRAVEYARD:
                    total += 1
            nec = b.necromancer(side_no)
            if nec and stats.udef(nec).get("soul_bonus", 0):
                total += stats.udef(nec)["soul_bonus"]
        g.sides[side_no].souls += total
        g.log.append(f"Side {side_no} collected {total} souls.")

    def _resolve_tokens(self, side_no: int):
        g = self.g
        opp = OPP[side_no]
        for tok in g.tokens:
            if not tok.on_board:
                continue
            facing = tok.facing
            need = tok.pennies[opp] + (1 if facing == side_no else 0)
            if tok.pennies[side_no] < need:
                # relinquish: side_no takes all pennies, opp gets the token
                tok.owner = opp
                pot = tok.pennies[1] + tok.pennies[2]
                g.sides[side_no].souls += pot
                tok.on_board = False
                tok.pennies = {1: 0, 2: 0}
                tok.facing = None
                g.log.append(f"Side {side_no} relinquished {tok.name}; side {opp} gains it.")
            else:
                if facing != side_no and tok.pennies[side_no] > tok.pennies[opp]:
                    tok.facing = side_no  # turn toward us

    def _resolve_ended_boards(self):
        g = self.g
        for b in g.boards:
            if b.ended_reason is None:
                continue
            reason = b.ended_reason
            by = b.ended_by
            if reason in ("necromancer_killed", "graveyard"):
                g.vp[by] = g.vp.get(by, 0) + 1
            elif reason == "resign":
                # opponent of resigner gets the VP
                g.vp[OPP[by]] = g.vp.get(OPP[by], 0) + 1
            self._reset_board(b, reason, by)

    def _reset_board(self, board: Board, reason: str, by: int):
        # remove all units (no rebate)
        board.units = {}
        board.ghosts = []
        board.modifiers = dict(getattr(board, "base_modifiers", {}))
        board.ended_reason = None
        board.ended_by = None
        # On resignation the resigning side takes the first move; the opponent may
        # not move units on this board until then (only buy/spell). Necromancer
        # kills and graveyard wins use normal turn alternation.
        board.first_mover_after_reset = by if reason == "resign" else None
        # place placeholder basic necromancers; each side picks on its own turn
        for s in (1, 2):
            self._place_starting_force(board, s, necro_type="Necromancer")
        self._offer_necro_choices(board)

    def _offer_necro_choices(self, board: Board):
        rng = random.Random(self.g.seed * 101 + board.index * 7 + self.g.turn_number)
        names = gamedata.nonbasic_necromancer_names()
        for s in (1, 2):
            board.necro_choices[s] = rng.sample(names, 3)

    def _check_graveyard_wins(self):
        g = self.g
        side_no = g.current_side
        for b in g.boards:
            if b.ended_reason is not None:
                continue
            gy = sum(1 for u in b.units_on_board(side_no)
                     if b.terrain_at(u.coord) == GRAVEYARD)
            if gy >= 8:
                self._mark_board_end(b, reason="graveyard", by=side_no)
        # immediately resolve these board ends
        if any(b.ended_reason for b in g.boards):
            self._resolve_ended_boards()

    def _check_win(self):
        g = self.g
        for s in (1, 2):
            if g.vp.get(s, 0) >= g.vp_to_win:
                g.phase = "gameover"
                g.winner = s
                g.log.append(f"Side {s} wins the game!")
                return

    def resign_board(self, board_idx: int) -> dict:
        b = self.g.boards[board_idx]
        self._mark_board_end(b, reason="resign", by=self.g.current_side)
        return {"ok": True}

    # ============================================================
    # Netherworld token pennying (not undoable: baked into snapshot)
    # ============================================================
    def set_penny(self, token_index: int, value: int) -> dict:
        """Pennying is not undoable: it is applied identically to the live state
        and to the turn-start snapshot so it survives re-simulation."""
        side_no = self.g.current_side
        value = max(0, int(value))
        # clamp by what the live bank can afford for an increase
        live_tok = self.g.tokens[token_index]
        live_side = self.g.sides[side_no]
        cur = live_tok.pennies[side_no]
        if value > cur:
            value = min(value, cur + live_side.souls)
        # apply the same absolute value to both live state and snapshot
        for state_obj in (self.g, self._snapshot):
            if state_obj is None:
                continue
            tok = state_obj.tokens[token_index]
            side = state_obj.sides[side_no]
            side.souls -= (value - tok.pennies[side_no])
            tok.pennies[side_no] = value
        return {"ok": True}

    def relinquish_token(self, token_index: int) -> dict:
        """Proactively relinquish a token: take the pot, give token to opponent.
        Logged so it is undoable."""
        rec = ActionRecord(seq=0, kind="relinquish", actor=None, board=None,
                           params={"token": token_index}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True}

    def _do_relinquish(self, rec: ActionRecord, replay: bool):
        g = self.g
        side_no = g.current_side
        opp = OPP[side_no]
        tok = g.tokens[rec.params["token"]]
        if not tok.on_board:
            raise RuleError("token not on board")
        pot = tok.pennies[1] + tok.pennies[2]
        g.sides[side_no].souls += pot
        tok.owner = opp
        tok.on_board = False
        tok.pennies = {1: 0, 2: 0}
        tok.facing = None
        rec.result["pot"] = pot

    # ============================================================
    # Central action dispatch (from the web API)
    # ============================================================
    def perform(self, team: int, action: dict) -> dict:
        self.check_timer()
        if self.g.phase == "gameover":
            raise RuleError("game over")
        t = action.get("type")
        if team != self.g.current_side:
            raise RuleError("not your turn")
        if t == "move":
            return self.move_unit(action["board"], action["unit"], action["dest"])
        if t == "attack":
            return self.attack(action["board"], action["unit"], action["target"],
                               action.get("amount"))
        if t == "spawn":
            return self.spawn_unit(action["board"], action["unit"], action["dest"])
        if t == "spawn_terrain":
            return self.spawn_terrain(action["board"], action["unit"],
                                      action["terrain"], action["dest"])
        if t == "buy":
            return self.buy_unit(action["board"], action["utype"])
        if t == "buy_spell":
            return self.buy_spell()
        if t == "claim_spell":
            return self.claim_spell(action["board"], action["spell_id"])
        if t == "place_spell_under_tech":
            return self.place_spell_under_tech(action["spell_id"])
        if t == "tech_to":
            return self.tech_to(action["tech_index"], action["spell_id"])
        if t == "discard_for_mana":
            return self.discard_for_mana(action["board"], action["spell_id"])
        if t == "discard_for_souls":
            return self.discard_for_souls(action["board"], action["spell_id"])
        if t == "cast_spell":
            params = {k: v for k, v in action.items() if k not in ("type", "board")}
            return self._logged("cast_spell", params, board=action["board"],
                                 actor=action.get("target"))
        if t == "use_token":
            params = {k: v for k, v in action.items() if k != "type"}
            return self._logged("use_token", params, board=action.get("board"))
        if t == "blink_ability":
            return self.blink_ability(action["board"], action["unit"])
        if t == "choose_necromancer":
            return self.choose_necromancer(action["board"], action["name"])
        if t == "set_penny":
            return self.set_penny(action["token"], action["value"])
        if t == "relinquish_token":
            return self.relinquish_token(action["token"])
        if t == "resign":
            return self.resign_board(action["board"])
        if t == "end_board_turn":
            return self.end_board_turn(action["board"])
        if t == "end_turn":
            return self.end_turn()
        if t == "undo_unit":
            return self.undo_unit(action["board"], action["unit"], action.get("confirm", False))
        if t == "undo_last":
            return self.undo_last(action.get("confirm", False))
        if t == "undo_token":
            return self.undo_actions(
                lambda r: r.kind == "relinquish" and r.params.get("token") == action["token"],
                action.get("confirm", False))
        raise RuleError(f"unknown action {t}")

    def _do_cast_spell(self, rec: ActionRecord, replay: bool):
        from . import spells
        spells.apply(self, rec, replay)

    def _do_use_token(self, rec: ActionRecord, replay: bool):
        from . import tokens
        tokens.apply(self, rec, replay)

    def blink_ability(self, board_idx: int, unit_id: int) -> dict:
        """The Blink keyword: return the unit to reinforcements at any time."""
        rec = ActionRecord(seq=0, kind="blink_ability", actor=unit_id, board=board_idx,
                           params={}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True}

    def _do_blink_ability(self, rec: ActionRecord, replay: bool):
        board = self.g.boards[rec.board]
        unit = board.units.get(rec.actor)
        if unit is None or unit.coord is None:
            raise RuleError("no such unit")
        if unit.owner != self.g.current_side:
            raise RuleError("not your unit")
        if not stats.has_blink(unit):
            raise RuleError("unit has no Blink")
        if stats.is_persistent(unit):
            # Persistent units can never be returned to reinforcements (spec).
            raise RuleError("Persistent units cannot Blink to reinforcements")
        unit.coord = None
        unit.damage = 0
        unit.move_used = 0
        unit.attack_used = 0
        unit.has_attacked = False
        unit.has_moved = False

    def spawn_terrain(self, board_idx: int, unit_id: int, terrain: str, dest: Coord) -> dict:
        dest = tuple(dest)
        rec = ActionRecord(seq=0, kind="spawn_terrain", actor=unit_id, board=board_idx,
                           params={"terrain": terrain, "dest": list(dest)}, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True}

    def _do_spawn_terrain(self, rec: ActionRecord, replay: bool):
        g = self.g
        board = g.boards[rec.board]
        side_no = g.current_side
        terrain = rec.params["terrain"]
        dest = tuple(rec.params["dest"])
        if terrain not in NONBASIC_TERRAINS:
            raise RuleError("invalid terrain")
        # must be an adjacent unit able to spawn this terrain
        srcs = []
        for nb in hexgrid.neighbors(dest):
            occ = board.occupant(nb)
            if occ and occ.owner == side_no and not occ.fresh:
                terr_list = stats.udef(occ).get("spawns_terrain", [])
                if "any" in terr_list or terrain.capitalize() in terr_list or terrain in terr_list:
                    srcs.append(occ)
        if not srcs:
            raise RuleError("no adjacent unit can spawn this terrain")
        if not hexgrid.in_diamond(dest, board.width, board.height):
            raise RuleError("off board")
        if board.terrain_at(dest) != NORMAL:
            raise RuleError("terrain can only be placed on empty normal hexes")
        if board.occupant(dest) is not None:
            raise RuleError("hex occupied")
        # each nonbasic terrain appears once; placing again moves it
        board.modifiers[terrain] = dest

    # ============================================================
    # Necromancer selection after reset
    # ============================================================
    def _logged(self, kind: str, params: dict, actor=None, board=None) -> dict:
        rec = ActionRecord(seq=0, kind=kind, actor=actor, board=board,
                           params=params, result={})
        self._dispatch(rec, replay=False)
        self.g.action_log.append(rec)
        rec.seq = len(self.g.action_log) - 1
        return {"ok": True, "result": rec.result}

    def choose_necromancer(self, board_idx: int, name: str) -> dict:
        return self._logged("choose_necromancer", {"name": name}, board=board_idx)

    def _do_choose_necromancer(self, rec: ActionRecord, replay: bool):
        g = self.g
        board = g.boards[rec.board]
        side_no = g.current_side
        name = rec.params["name"]
        choices = board.necro_choices.get(side_no)
        if not choices:
            raise RuleError("no necromancer choice available")
        if name not in choices and name not in gamedata.nonbasic_necromancer_names():
            raise RuleError("invalid necromancer choice")
        nec = board.necromancer(side_no)
        if nec is None:
            raise RuleError("no necromancer to replace")
        nec.type = name
        board.necro_choices[side_no] = None
        if not replay:
            g.log.append(f"Side {side_no} chose {name} on '{board.name}'.")

    # ============================================================
    # Spell hand / tech-line / mana actions
    # ============================================================
    def _find_spell_in(self, lst, spell_id: int) -> Optional[Spell]:
        for sp in lst:
            if sp.id == spell_id:
                return sp
        return None

    def _reserved_for_boards(self, side_no: int) -> int:
        """How many drawn spells must be reserved so each active board that has
        not yet received one this turn can still get one."""
        claimed = self.g.sides[side_no].claimed_this_turn
        return sum(1 for b in self.g.boards
                   if b.ended_reason is None and claimed.get(b.index, 0) == 0)

    def claim_spell(self, board_idx: int, spell_id: int) -> dict:
        return self._logged("claim_spell", {"spell_id": spell_id}, board=board_idx)

    def _do_claim_spell(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        if side.spells_only_research:
            raise RuleError("Nothing New: spells can only be placed under the tech line this turn")
        sp = self._find_spell_in(side.drawn_pool, rec.params["spell_id"])
        if sp is None:
            raise RuleError("spell not in drawn pool")
        board = self.g.boards[rec.board]
        side.drawn_pool.remove(sp)
        board.spell_hand[side_no].append(sp)
        side.claimed_this_turn[rec.board] = side.claimed_this_turn.get(rec.board, 0) + 1

    def place_spell_under_tech(self, spell_id: int) -> dict:
        return self._logged("place_spell_under_tech", {"spell_id": spell_id})

    def _do_place_spell_under_tech(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        if not side.metamagic:
            if len(side.drawn_pool) <= self._reserved_for_boards(side_no):
                raise RuleError("must reserve a spell for each board")
        sp = self._find_spell_in(side.drawn_pool, rec.params["spell_id"])
        if sp is None:
            raise RuleError("spell not in drawn pool")
        for tc in self.g.tech_line:
            if tc.teched_by == OPP[side_no]:
                continue
            if tc.teched_by is None and tc.spells_under[side_no] == 0:
                tc.spells_under[side_no] = 1
                side.drawn_pool.remove(sp)
                side.discard.append(sp.name)
                return
        raise RuleError("no empty tech slot")

    def tech_to(self, tech_index: int, spell_id: int) -> dict:
        return self._logged("tech_to", {"tech_index": tech_index, "spell_id": spell_id})

    def _do_tech_to(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        if not side.metamagic:
            if len(side.drawn_pool) <= self._reserved_for_boards(side_no):
                raise RuleError("must reserve a spell for each board")
        tc = next((t for t in self.g.tech_line if t.index == rec.params["tech_index"]), None)
        if tc is None:
            raise RuleError("no such tech card")
        if tc.teched_by is not None:
            if tc.teched_by == side_no:
                raise RuleError("already teched")
            if not side.copycat:
                raise RuleError("opponent already teched this; need Copycat")
        if tc.spells_under[side_no] < 1:
            raise RuleError("must first place a spell under this card")
        extra = tc.tech_locked_by.count(OPP[side_no])
        sp = self._find_spell_in(side.drawn_pool, rec.params["spell_id"])
        if sp is None:
            raise RuleError("spell not in drawn pool")
        others = [s for s in side.drawn_pool if s.id != sp.id]
        if len(others) < extra:
            raise RuleError("not enough spells to pay Tech Lock cost")
        side.drawn_pool.remove(sp)
        side.discard.append(sp.name)
        for _ in range(extra):
            ex = side.drawn_pool.pop()
            side.discard.append(ex.name)
        tc.teched_by = side_no
        self._grant_tech(side_no, tc, replay)

    def _grant_tech(self, side_no: int, tc: TechCard, replay: bool = False):
        side = self.g.sides[side_no]
        if tc.is_unit:
            side.pending_tech.append(tc.name)
        else:
            if tc.name == "Copycat":
                side.copycat = True
            elif tc.name == "Thaumaturgy":
                side.thaumaturgy = True
            elif tc.name == "Metamagic":
                side.metamagic = True
        if not replay:
            self.g.log.append(f"Side {side_no} teched to {tc.name}.")

    def buy_spell(self) -> dict:
        return self._logged("buy_spell", {})

    def _do_buy_spell(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        cost = round(4 * self.g.num_boards * side.spell_cost_multiplier)
        if side.souls < cost:
            raise RuleError("not enough souls to buy a spell")
        side.souls -= cost
        sp = self._draw_one(side_no, to_pool=True)
        rec.result["spell_id"] = sp.id if sp else None

    def discard_for_mana(self, board_idx: int, spell_id: int) -> dict:
        return self._logged("discard_for_mana", {"spell_id": spell_id}, board=board_idx)

    def _do_discard_for_mana(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        board = self.g.boards[rec.board]
        hand = board.spell_hand[side_no]
        sp = self._find_spell_in(hand, rec.params["spell_id"])
        if sp is None:
            raise RuleError("spell not in hand")
        hand.remove(sp)
        side.discard.append(sp.name)
        if not side.unlimited_mana:
            side.mana += 1

    def discard_for_souls(self, board_idx: int, spell_id: int) -> dict:
        return self._logged("discard_for_souls", {"spell_id": spell_id}, board=board_idx)

    def _do_discard_for_souls(self, rec: ActionRecord, replay: bool):
        side_no = self.g.current_side
        side = self.g.sides[side_no]
        if not side.thaumaturgy:
            raise RuleError("requires Thaumaturgy")
        board = self.g.boards[rec.board]
        hand = board.spell_hand[side_no]
        sp = self._find_spell_in(hand, rec.params["spell_id"])
        if sp is None:
            raise RuleError("spell not in hand")
        hand.remove(sp)
        side.discard.append(sp.name)
        side.souls += 2 * self.g.num_boards
