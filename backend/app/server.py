"""FastAPI server for Minions of Darkness."""
import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import store
from .engine.game import RuleError
from .engine import data as gamedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UNITS_DIR = os.path.join(ROOT, "units")
SPELLS_DIR = os.path.join(ROOT, "spells")
TOKENS_DIR = os.path.join(ROOT, "netherworld_tokens")
FRONTEND_DIST = os.path.join(ROOT, "frontend", "dist")

app = FastAPI(title="Minions of Darkness")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


class CreateReq(BaseModel):
    game_id: str
    num_boards: int = 2
    seed: Optional[int] = None
    scenario: Optional[str] = None


class ActionReq(BaseModel):
    team: int
    action: dict


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/defs")
def defs():
    return {
        "units": gamedata.unit_defs(),
        "spells": gamedata.spell_defs(),
        "tokens": gamedata.token_defs(),
        "tech_units": gamedata.tech_unit_names(),
        "specials": gamedata.SPECIAL_TECHS,
        "necromancers": gamedata.nonbasic_necromancer_names(),
    }


@app.post("/api/games")
def create_game(req: CreateReq):
    eng = store.create(req.game_id, num_boards=req.num_boards, seed=req.seed,
                       scenario=req.scenario)
    return {"id": eng.g.id}


@app.get("/api/games/{game_id}")
def get_game(game_id: str, team: int = Query(1), num_boards: int = Query(2),
             timer: Optional[int] = Query(None), scenario: Optional[str] = Query(None)):
    eng = store.get_or_create(game_id, num_boards=num_boards, scenario=scenario)
    if timer is not None and timer != eng.g.timer_seconds:
        # dev/QA control: set per-turn timer length (0 disables auto-end)
        eng.g.timer_seconds = timer
        if eng.g.phase != "gameover":
            import time as _t
            eng.g.turn_deadline = None if timer <= 0 else _t.time() + timer
    eng.check_timer()
    store.save(eng)
    return eng.g.to_dict(include_hidden_for=team)


@app.post("/api/games/{game_id}/action")
def action(game_id: str, req: ActionReq):
    eng = store.get(game_id)
    if eng is None:
        raise HTTPException(404, "no such game")
    try:
        result = eng.perform(req.team, req.action)
    except RuleError as e:
        # Expected game-rule rejection (e.g. illegal move). Return 200 with an
        # error payload so a normal misclick doesn't show up as a console error.
        return {"ok": False, "error": str(e),
                "state": eng.g.to_dict(include_hidden_for=req.team)}
    except KeyError as e:
        # Genuinely malformed request -> 400.
        return JSONResponse(status_code=400, content={"ok": False, "error": f"bad params: {e}"})
    store.save(eng)
    out = {"result": result, "state": eng.g.to_dict(include_hidden_for=req.team)}
    return out


def _serve_asset(directory: str, name: str):
    safe = os.path.basename(name)
    path = os.path.join(directory, safe)
    if not os.path.exists(path):
        raise HTTPException(404, "not found")
    return FileResponse(path)


@app.get("/api/asset/unit/{name}")
def unit_asset(name: str):
    return _serve_asset(UNITS_DIR, name)


@app.get("/api/asset/spell/{name}")
def spell_asset(name: str):
    return _serve_asset(SPELLS_DIR, name)


@app.get("/api/asset/token/{name}")
def token_asset(name: str):
    return _serve_asset(TOKENS_DIR, name)


# Serve the built frontend if present (production). In dev, Vite serves it.
if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
