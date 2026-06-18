import type { Defs, GameState } from '../types'

interface Props {
  game: GameState
  defs: Defs
  myTeam: number
  isMyTurn: boolean
  doAction: (a: Record<string, any>) => void
  onHoverCard: (c: any) => void
}

export default function TokenBar({ game, defs, myTeam, isMyTurn, doAction, onHoverCard }: Props) {
  const opp = myTeam === 1 ? 2 : 1

  function useToken(idx: number, name: string) {
    const a: Record<string, any> = { type: 'use_token', token: idx }
    if (name === 'Shadowlord') {
      const bd = game.num_boards === 1 ? '0' : window.prompt(`Which board for the Shadowlord? (0-${game.num_boards - 1})`, '0')
      if (bd == null) return
      a.board = Number(bd)
    } else if (name === 'Treason') {
      const u = window.prompt('Unit type the opponent cannot build next turn:', 'Zombie')
      if (!u) return
      a.unit = u
    } else if (name === 'Tech Lock') {
      const t = window.prompt('Tech card index to lock (1-26):', '1')
      if (t == null) return
      a.tech_index = Number(t)
    } else if (name === 'Lock') {
      const t = window.prompt('Index of the Netherworld token to lock:', '0')
      if (t == null) return
      a.target_token = Number(t)
    } else if (name === 'Manipulate') {
      const t = window.prompt('Swap tech cards at position i and i+1. Enter i (0-based):', '0')
      if (t == null) return
      a.pos = Number(t)
    }
    doAction(a)
  }

  const onBoard = game.tokens.map((t, i) => ({ t, i })).filter((x) => x.t.on_board)
  const owned = game.tokens.map((t, i) => ({ t, i })).filter((x) => x.t.owner === myTeam && !x.t.used)
  if (onBoard.length === 0 && owned.length === 0) return null

  return (
    <div className="tokenbar">
      <div className="token-label">NETHERWORLD</div>
      {onBoard.map(({ t, i }) => {
        const mine = t.pennies[String(myTeam)] || 0
        const their = t.pennies[String(opp)] || 0
        const need = their + (t.facing === myTeam ? 1 : 0)
        const under = mine < need
        return (
          <div key={i} className={`token tri ${under ? 'underpenny' : ''} ${t.facing === myTeam ? 'facing-me' : ''}`}
            onDoubleClick={() => isMyTurn && doAction({ type: 'relinquish_token', token: i })}
            onMouseEnter={(e) => onHoverCard({ name: t.name, def: defs.tokens[t.name], kind: 'token', x: e.clientX, y: e.clientY })}
            onMouseLeave={() => onHoverCard(null)}
          >
            <div className="token-name">{t.name}</div>
            <div className="token-facing">{t.facing === myTeam ? '▲ yours to keep' : '▽ reactive'}</div>
            <div className="penny-ctrl">
              <button disabled={!isMyTurn} onClick={(e) => { e.stopPropagation(); doAction({ type: 'set_penny', token: i, value: Math.max(0, mine - 1) }) }}>−</button>
              <span className="penny-val">{mine}</span>
              <button disabled={!isMyTurn} onClick={(e) => { e.stopPropagation(); doAction({ type: 'set_penny', token: i, value: mine + 1 }) }}>+</button>
              <span className="penny-opp">vs {their}</span>
            </div>
            <div className="token-hint">dbl-click = relinquish</div>
          </div>
        )
      })}
      {owned.map(({ t, i }) => (
        <div key={'o' + i} className="token owned"
          onMouseEnter={(e) => onHoverCard({ name: t.name, def: defs.tokens[t.name], kind: 'token', x: e.clientX, y: e.clientY })}
          onMouseLeave={() => onHoverCard(null)}
        >
          <div className="token-name">{t.name}</div>
          <div className="token-facing owned-tag">★ owned</div>
          <button disabled={!isMyTurn} onClick={() => useToken(i, t.name)}>Use</button>
        </div>
      ))}
    </div>
  )
}
