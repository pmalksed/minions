# Minions of Darkness — online implementation

A full browser implementation of the board game *Minions of Darkness*: a Python
(FastAPI) rules engine + a React/TypeScript frontend, served as a single process.

## Running locally

```bash
# 1. Backend deps (one time)
cd backend
python3 -m venv .venv
.venv/bin/pip install fastapi "uvicorn[standard]" pytest pillow

# 2. Build the frontend (re-run after any frontend change)
cd ../frontend
npm install
npm run build            # outputs to frontend/dist, which the backend serves

# 3. Run the server (serves API + the built frontend)
cd ../backend
.venv/bin/python -m uvicorn app.server:app --host 0.0.0.0 --port 5173 --reload --reload-dir app
```

Then open: `http://localhost:5173/?gameId=demo&team=1`

### URL parameters
- `gameId` — any string; games are created on first access and persisted to `backend/games/<id>.json`.
- `team` — `1` (yellow) or `2` (blue). No auth: open the same `gameId` with `team=2` in another tab/browser to play the other side.
- `boards` — number of boards, 1–10 (default 2).
- `timer` — turn length in seconds; `0` disables the auto-end timer (handy for testing).
- `scenario=skirmish` — a QA setup where side 1 can immediately kill side 2's
  Necromancer on every board (to demo board-win → VP → reset → game over) plus a
  Flurry-split demo.

## Controls
- **Select / move / attack**: click a friendly unit (legal moves highlight white,
  attackable enemies outline red), then click a destination hex or enemy. Drag also works.
- **Flurry**: hold **Shift** to spend one attack point per click instead of auto-lethal.
- **Spawn**: click a unit in the Reinforcements panel, then a green-highlighted hex
  adjacent to a friendly Spawn unit.
- **Undo**: right-click a unit to undo its move/attack (minimal cascade; a
  confirmation appears if more than 2 actions would be undone). Right-click a
  reinforcement bought this turn to refund it.
- **Blink** (keyword units): double-click to return the unit to reserves.
- **Spells**: drawn spells appear in a bar — click one then a board to assign it,
  or "place under tech line". In hand, click **cast** and follow the targeting banner.
- **Tech**: with a drawn spell selected, click a tech card to place under it / research it.
- **Tokens**: penny with −/+, double-click to relinquish, **Use** to activate an owned token.

## Architecture
- `backend/app/engine/` — pure-Python rules engine (no web deps), fully unit-tested.
  - `game.py` — actions, turn lifecycle, win conditions, the re-simulation undo system.
  - `spells.py` / `tokens.py` — per-spell / per-token effects.
  - `boardgen.py` — themed 10×10 board layouts.
  - `serialize.py` — lossless JSON persistence (tolerant of schema changes).
- `backend/app/server.py` — FastAPI: `/api/...` endpoints + serves `frontend/dist`.
- `frontend/src/` — React UI (`BoardView`, `TechLine`, `SidePanel`, `TokenBar`, tooltips).

### Undo
The engine snapshots state at the start of each turn and records every action.
Undo restores the snapshot and replays the remaining actions, dropping any that
became illegal — yielding a minimal cascade automatically. Created unit/spell IDs
are recorded and reused on replay so undoing an early action never breaks later ones.

## Tests
```bash
cd backend && .venv/bin/python -m pytest -q     # 248 tests
```
Every unit, spell, and Netherworld token has a dedicated behavioral test, plus
movement/terrain/combat/undo/lifecycle integration tests on tiny boards.

## Notes / scope decisions
- Boards are hand-authored themed layouts inspired by the real boards (the photos
  have units occluding terrain + perspective distortion, and the spec only needs
  uniform per-hex terrain types).
- The spell *Transfer* (cross-player hand passing) is intentionally omitted.
