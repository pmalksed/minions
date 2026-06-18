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
          <button disabled={!isMyTurn} onClick={() => doAction({ type: 'use_token', token: i })}>Use</button>
        </div>
      ))}
    </div>
  )
}
