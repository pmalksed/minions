import { useCallback, useEffect, useState } from 'react'
import './App.css'
import { fetchDefs, fetchGame, sendAction } from './api'
import type { Defs, GameState, UnitState } from './types'
import BoardView, { type Selection } from './components/BoardView'
import { UnitTooltip, CardTooltip } from './components/Tooltip'
import TechLine from './components/TechLine'
import SidePanel from './components/SidePanel'
import TokenBar from './components/TokenBar'
import { castConfig, type StepKind } from './targeting'

interface CastingState {
  board: number
  spellId: number
  name: string
  steps: { kind: StepKind; prompt: string }[]
  stepIndex: number
  picks: Record<string, any>
}

function useQuery() {
  const p = new URLSearchParams(window.location.search)
  const t = p.get('timer')
  return {
    gameId: p.get('gameId') || 'demo',
    team: Number(p.get('team') || '1'),
    numBoards: Number(p.get('boards') || p.get('num_boards') || '2'),
    timer: t == null ? null : Number(t),
    scenario: p.get('scenario'),
  }
}

export default function App() {
  const { gameId, team, numBoards, timer, scenario } = useQuery()
  const [defs, setDefs] = useState<Defs | null>(null)
  const [game, setGame] = useState<GameState | null>(null)
  const [sel, setSel] = useState<Selection | null>(null)
  const [drawnSel, setDrawnSel] = useState<number | null>(null)
  const [flurryOne, setFlurryOne] = useState(false)
  const [hoverUnit, setHoverUnit] = useState<{ u: UnitState; def: any; x: number; y: number } | null>(null)
  const [hoverCard, setHoverCard] = useState<{ name: string; def: any; kind: 'spell' | 'token'; x: number; y: number } | null>(null)
  const [hoverHex, setHoverHex] = useState<{ t: string; x: number; y: number } | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [casting, setCasting] = useState<CastingState | null>(null)
  const [terrainPlace, setTerrainPlace] = useState<{ board: number; unit: number; terrain: string } | null>(null)
  const [now, setNow] = useState(Date.now() / 1000)

  useEffect(() => { fetchDefs().then(setDefs) }, [])

  const refresh = useCallback(async () => {
    try { setGame(await fetchGame(gameId, team, numBoards, timer, scenario)) } catch { /* ignore */ }
  }, [gameId, team, numBoards, timer, scenario])

  useEffect(() => {
    refresh()
    const iv = setInterval(refresh, 1500)
    return () => clearInterval(iv)
  }, [refresh])

  useEffect(() => {
    const iv = setInterval(() => setNow(Date.now() / 1000), 250)
    return () => clearInterval(iv)
  }, [])

  useEffect(() => {
    const d = (e: KeyboardEvent) => { if (e.key === 'Shift') setFlurryOne(true) }
    const u = (e: KeyboardEvent) => { if (e.key === 'Shift') setFlurryOne(false) }
    window.addEventListener('keydown', d); window.addEventListener('keyup', u)
    return () => { window.removeEventListener('keydown', d); window.removeEventListener('keyup', u) }
  }, [])

  const doAction = useCallback(async (action: Record<string, any>) => {
    const res = await sendAction(gameId, team, action)
    if (res.result && res.result.needs_confirm) {
      if (window.confirm(`This will undo ${res.result.cascade} actions. Continue?`)) {
        const res2 = await sendAction(gameId, team, { ...action, confirm: true })
        if (res2.state) setGame(res2.state)
        if (res2.error) setToast(res2.error)
      }
      return
    }
    if (res.error) { setToast(res.error); setTimeout(() => setToast(null), 2500) }
    if (res.state) setGame(res.state)
    else refresh()
  }, [gameId, team, refresh])

  function startCast(board: number, spellId: number, name: string) {
    const cfg = castConfig(name)
    if (cfg.auto || cfg.steps.length === 0) {
      doAction({ type: 'cast_spell', board, spell_id: spellId })
      return
    }
    setDrawnSel(null)
    setSel(null)
    setCasting({ board, spellId, name, steps: cfg.steps, stepIndex: 0, picks: {} })
  }

  function sendCast(c: CastingState, picks: Record<string, any>) {
    doAction({ type: 'cast_spell', board: c.board, spell_id: c.spellId, ...picks })
    setCasting(null)
  }

  function castPick(pick: { kind: 'unit' | 'hex' | 'choice' | 'terrain'; value: any }) {
    if (!casting) return
    const picks = { ...casting.picks }
    let steps = casting.steps
    const step = steps[casting.stepIndex]
    if (step.kind === 'dest') picks.dest = pick.value
    else if (step.kind === 'terrain' || step.kind === 'terrain_existing') picks.terrain = pick.value
    else if (step.kind === 'choice') {
      picks.choice = pick.value
      if (pick.value === 'move') {
        steps = [...steps]
        steps.splice(casting.stepIndex + 1, 0, { kind: 'dest', prompt: 'Pick destination hex' })
      }
    } else if (step.kind === 'unit2_friendly' || step.kind === 'unit2_enemy') {
      picks.target2 = pick.value
      if (casting.name === 'Mass Fester') picks.targets = [...(picks.targets || []), pick.value]
    } else {
      picks.target = pick.value
      if (casting.name === 'Mass Fester') picks.targets = [pick.value]
    }
    const next = casting.stepIndex + 1
    if (next >= steps.length) sendCast(casting, picks)
    else setCasting({ ...casting, picks, stepIndex: next, steps })
  }

  if (!defs || !game) return <div className="loading">Loading Minions of Darkness…</div>

  const isMyTurn = game.current_side === team && game.phase !== 'gameover'
  const mySide = game.sides[String(team)]
  const timeLeft = game.turn_deadline ? Math.max(0, Math.round(game.turn_deadline - now)) : null

  // selected board unit that can spawn terrain
  const selUnitForTerrain = (() => {
    if (!sel || sel.kind !== 'unit') return null
    const b = game.boards.find((x) => x.index === sel.board)
    const u = b?.units.find((x) => x.id === sel.unitId)
    if (!u || u.owner !== team) return null
    const d = defs.units[u.type]
    if (!d || !d.spawns_terrain || d.spawns_terrain.length === 0) return null
    return { board: sel.board, unit: u.id, def: d }
  })()
  const terrainOptions = (st: string[]) =>
    st.includes('any') ? ['firestorm', 'whirlwind', 'earthquake', 'flood'] : st.map((s) => s.toLowerCase())

  const onBoardClickSpellTarget = (boardIdx: number) => {
    if (drawnSel != null) {
      doAction({ type: 'claim_spell', board: boardIdx, spell_id: drawnSel })
      setDrawnSel(null)
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="title">Minions of Darkness</div>
        <div className={`turn-indic side${game.current_side}`}>
          {game.phase === 'gameover'
            ? `Game Over — Side ${game.winner} wins!`
            : (isMyTurn ? 'YOUR TURN' : `Side ${game.current_side}'s turn`)}
        </div>
        <div className="stat-chip">Turn {game.turn_number}</div>
        {timeLeft != null
          ? <div className={`stat-chip timer ${timeLeft < 20 ? 'low' : ''}`}>⏱ {Math.floor(timeLeft / 60)}:{String(timeLeft % 60).padStart(2, '0')}</div>
          : <div className="stat-chip timer">⏱ off</div>}
        <div className={`stat-chip you side${team}`}>You: Side {team} ({team === 1 ? 'Yellow' : 'Blue'})</div>
        <div className="stat-chip souls">◎ {mySide.souls} souls</div>
        <div className="stat-chip mana">✦ {mySide.unlimited_mana ? '∞' : mySide.mana} mana</div>
        <div className="stat-chip vp">VP {game.vp['1']}–{game.vp['2']} / {game.vp_to_win}</div>
        {mySide.free_unit_pending && <div className="stat-chip buff">🎁 next unit free</div>}
        {mySide.banned_unit && <div className="stat-chip debuff">🚫 {mySide.banned_unit} banned</div>}
        {mySide.spell_cost_multiplier != null && mySide.spell_cost_multiplier !== 1 &&
          <div className="stat-chip debuff">spell cost ×{mySide.spell_cost_multiplier}</div>}
        {mySide.spells_only_research && <div className="stat-chip debuff">🔒 research only</div>}
        {!!mySide.extra_sorcery_cost && <div className="stat-chip debuff">+{mySide.extra_sorcery_cost} sorcery mana</div>}
        <div className="spacer" />
        <button disabled={!isMyTurn} onClick={() => doAction({ type: 'buy_spell' })}>Buy spell (${4 * game.num_boards})</button>
        <button className="end-turn" disabled={!isMyTurn} onClick={() => doAction({ type: 'end_turn' })}>End Turn</button>
      </header>

      <TechLine
        game={game} defs={defs} myTeam={team} isMyTurn={isMyTurn}
        drawnSel={drawnSel} setDrawnSel={setDrawnSel} doAction={doAction}
        onHoverCard={setHoverCard}
      />

      {isMyTurn && mySide.drawn_pool.length > 0 && (
        <div className="drawn-pool">
          <span className="pool-label">Drawn spells — click one, then click a board to assign (or use button):</span>
          {mySide.drawn_pool.map((s) => (
            <div
              key={s.id}
              className={`mini-card ${drawnSel === s.id ? 'sel' : ''}`}
              onClick={() => setDrawnSel(drawnSel === s.id ? null : s.id)}
              onMouseEnter={(e) => setHoverCard({ name: s.name, def: defs.spells[s.name], kind: 'spell', x: e.clientX, y: e.clientY })}
              onMouseLeave={() => setHoverCard(null)}
            >{s.name}</div>
          ))}
          <button className="link" onClick={() => { if (drawnSel != null) { doAction({ type: 'place_spell_under_tech', spell_id: drawnSel }); setDrawnSel(null) } }} disabled={drawnSel == null}>
            ▸ place selected under tech line
          </button>
        </div>
      )}

      <TokenBar game={game} defs={defs} myTeam={team} isMyTurn={isMyTurn} doAction={doAction} onHoverCard={setHoverCard} />

      <main className="boards">
        {game.boards.map((b) => (
          <div className="board-cell" key={b.index} onClickCapture={() => { if (drawnSel != null) onBoardClickSpellTarget(b.index) }}>
            <BoardView
              board={b} game={game} defs={defs} myTeam={team} isMyTurn={isMyTurn}
              selection={sel} flurryOne={flurryOne}
              size={game.num_boards <= 2 ? 30 : game.num_boards <= 4 ? 26 : 22}
              castStepKind={casting && casting.board === b.index ? casting.steps[casting.stepIndex].kind
                : (terrainPlace && terrainPlace.board === b.index ? 'dest' : null)}
              onCastPick={(pick) => {
                if (terrainPlace && pick.kind === 'hex') {
                  doAction({ type: 'spawn_terrain', board: terrainPlace.board, unit: terrainPlace.unit, terrain: terrainPlace.terrain, dest: pick.value })
                  setTerrainPlace(null)
                } else {
                  castPick(pick)
                }
              }}
              onSelect={setSel} onAction={doAction}
              onHoverUnit={(u, def, x, y) => setHoverUnit(u ? { u, def, x, y } : null)}
              onHoverHex={(t, x, y) => setHoverHex(t ? { t, x, y } : null)}
            />
            <SidePanel
              board={b} game={game} defs={defs} myTeam={team} isMyTurn={isMyTurn}
              selection={sel} setSelection={setSel} doAction={doAction} onCast={startCast}
              onHoverUnit={(u: any, def: any, x: number, y: number) => setHoverUnit(u ? { u, def, x, y } : null)}
              onHoverCard={setHoverCard}
            />
          </div>
        ))}
      </main>

      <footer className="logbar">
        {game.log.slice(-6).map((l, i) => <div key={i} className="log-line">{l}</div>)}
      </footer>

      {hoverUnit && <UnitTooltip {...hoverUnit} />}
      {hoverCard && <CardTooltip {...hoverCard} />}
      {hoverHex && (
        <div className="tooltip small" style={{ left: hoverHex.x + 14, top: hoverHex.y + 14 }}>
          <div className="tt-text">{hoverHex.t}</div>
        </div>
      )}
      {casting && (
        <div className="cast-banner">
          <span className="cast-name">Casting {casting.name}:</span>
          <span className="cast-prompt">{casting.steps[casting.stepIndex].prompt}</span>
          {casting.steps[casting.stepIndex].kind === 'choice' && (
            <span className="cast-choices">
              {['damage', 'unsummon', 'move'].map((c) => (
                <button key={c} onClick={() => castPick({ kind: 'choice', value: c })}>{c}</button>
              ))}
            </span>
          )}
          {casting.steps[casting.stepIndex].kind === 'terrain' && (
            <span className="cast-choices">
              {['firestorm', 'whirlwind', 'earthquake', 'flood'].map((c) => (
                <button key={c} onClick={() => castPick({ kind: 'terrain', value: c })}>{c}</button>
              ))}
            </span>
          )}
          {casting.steps[casting.stepIndex].kind === 'terrain_existing' && (
            <span className="cast-choices">
              {Object.keys(game.boards[casting.board].modifiers).map((c) => (
                <button key={c} onClick={() => castPick({ kind: 'terrain', value: c })}>{c}</button>
              ))}
            </span>
          )}
          <button className="cast-cancel" onClick={() => setCasting(null)}>cancel</button>
        </div>
      )}
      {selUnitForTerrain && !terrainPlace && !casting && (
        <div className="cast-banner">
          <span className="cast-name">Spawn terrain (end of turn):</span>
          <span className="cast-choices">
            {terrainOptions(selUnitForTerrain.def.spawns_terrain).map((t) => (
              <button key={t} onClick={() => setTerrainPlace({ board: selUnitForTerrain.board, unit: selUnitForTerrain.unit, terrain: t })}>{t}</button>
            ))}
          </span>
        </div>
      )}
      {terrainPlace && (
        <div className="cast-banner">
          <span className="cast-name">Placing {terrainPlace.terrain}:</span>
          <span className="cast-prompt">click an empty normal hex adjacent to the unit</span>
          <button className="cast-cancel" onClick={() => setTerrainPlace(null)}>cancel</button>
        </div>
      )}
      {toast && <div className="toast">{toast}</div>}
      {flurryOne && <div className="flurry-hint">Flurry: 1 point per click</div>}
    </div>
  )
}
