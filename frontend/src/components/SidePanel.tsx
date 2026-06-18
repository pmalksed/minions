import type { BoardState, Defs, GameState } from '../types'
import type { Selection } from './BoardView'

interface Props {
  board: BoardState
  game: GameState
  defs: Defs
  myTeam: number
  isMyTurn: boolean
  selection: Selection | null
  setSelection: (s: Selection | null) => void
  doAction: (a: Record<string, any>) => void
  onCast: (board: number, spellId: number, name: string) => void
  onHoverUnit: (u: any, def: any, x: number, y: number) => void
  onHoverCard: (c: any) => void
}

export default function SidePanel(p: Props) {
  const { board, game, defs, myTeam, isMyTurn } = p
  const mySide = game.sides[String(myTeam)]
  const opp = myTeam === 1 ? 2 : 1
  const reinforcements = board.units.filter((u) => u.coord === null && u.owner === myTeam)
  const myHand = board.spell_hand[String(myTeam)] || []
  const oppHandCount = (board.spell_hand[String(opp)] || []).length
  const buildable = ['Zombie', ...mySide.teched.filter((n) => defs.units[n] && !defs.units[n].is_necromancer)]
  const necroChoices = board.necro_choices[String(myTeam)]

  return (
    <div className="sidepanel">
      {necroChoices && isMyTurn && (
        <div className="necro-choice">
          <div className="panel-h">Choose your Necromancer:</div>
          {necroChoices.map((n) => (
            <button key={n} className="necro-btn"
              onMouseEnter={(e) => p.onHoverUnit({ id: -1, type: n, owner: myTeam, coord: null, damage: 0, move_used: 0, attack_used: 0, has_attacked: false, has_moved: false, spawned_off: false, fresh: false, duration_effects: [] }, defs.units[n], e.clientX, e.clientY)}
              onMouseLeave={() => p.onHoverUnit(null, null, 0, 0)}
              onClick={() => p.doAction({ type: 'choose_necromancer', board: board.index, name: n })}>{n}</button>
          ))}
        </div>
      )}

      <div className="panel-section">
        <div className="panel-h">Reinforcements ({reinforcements.length})</div>
        <div className="reinf-row">
          {reinforcements.map((u) => {
            const isSel = p.selection?.kind === 'reinforcement' && p.selection.unitId === u.id && p.selection.board === board.index
            return (
              <div key={u.id}
                className={`reinf ${isSel ? 'sel' : ''} side${myTeam}`}
                onClick={() => isMyTurn && p.setSelection(isSel ? null : { board: board.index, kind: 'reinforcement', unitId: u.id })}
                onContextMenu={(e) => { e.preventDefault(); if (isMyTurn) p.doAction({ type: 'undo_unit', board: board.index, unit: u.id }) }}
                onMouseEnter={(e) => p.onHoverUnit(u, defs.units[u.type], e.clientX, e.clientY)}
                onMouseLeave={() => p.onHoverUnit(null, null, 0, 0)}
              >{u.type}</div>
            )
          })}
          {reinforcements.length === 0 && <span className="muted">none</span>}
        </div>
      </div>

      <div className="panel-section">
        <div className="panel-h">Buy units</div>
        <div className="buy-row">
          {buildable.map((n) => {
            const d = defs.units[n]
            const free = mySide.free_unit_pending
            const afford = mySide.souls >= (free ? 0 : d.cost)
            return (
              <button key={n} className="buy-btn" disabled={!isMyTurn || !afford || mySide.banned_unit === n}
                onClick={() => p.doAction({ type: 'buy', board: board.index, utype: n })}
                onMouseEnter={(e) => p.onHoverUnit({ id: -1, type: n, owner: myTeam, coord: null, damage: 0, move_used: 0, attack_used: 0, has_attacked: false, has_moved: false, spawned_off: false, fresh: false, duration_effects: [] }, d, e.clientX, e.clientY)}
                onMouseLeave={() => p.onHoverUnit(null, null, 0, 0)}
              >{n} <span className="cost">${free ? 0 : d.cost}</span></button>
            )
          })}
        </div>
      </div>

      <div className="panel-section">
        <div className="panel-h">Spell hand ({myHand.length}) · opp: {oppHandCount}</div>
        <div className="hand-row">
          {myHand.map((s) => (
            <div key={s.id} className="hand-card"
              onMouseEnter={(e) => p.onHoverCard({ name: s.name, def: defs.spells[s.name], kind: 'spell', x: e.clientX, y: e.clientY })}
              onMouseLeave={() => p.onHoverCard(null)}
            >
              <span className="hand-name">{s.name}</span>
              <div className="hand-actions">
                <button disabled={!isMyTurn} title="Cast" onClick={() => p.onCast(board.index, s.id, s.name)}>cast</button>
                <button disabled={!isMyTurn} title="Discard for 1 mana" onClick={() => p.doAction({ type: 'discard_for_mana', board: board.index, spell_id: s.id })}>↯</button>
                {mySide.thaumaturgy && <button disabled={!isMyTurn} title={`Discard for $${2 * game.num_boards}`} onClick={() => p.doAction({ type: 'discard_for_souls', board: board.index, spell_id: s.id })}>◎</button>}
              </div>
            </div>
          ))}
          {myHand.length === 0 && <span className="muted">none</span>}
        </div>
      </div>

      <div className="panel-section foot">
        <button className="endboard" disabled={!isMyTurn || game.ended_turn[String(board.index)]}
          onClick={() => p.doAction({ type: 'end_board_turn', board: board.index })}>
          {game.ended_turn[String(board.index)] ? '✓ ended' : 'End board turn'}
        </button>
        <button className="resign" disabled={!isMyTurn} onClick={() => { if (confirm('Resign this board? Opponent gains a VP.')) p.doAction({ type: 'resign', board: board.index }) }}>Resign</button>
      </div>
    </div>
  )
}
