import type { Defs, GameState } from '../types'

interface Props {
  game: GameState
  defs: Defs
  myTeam: number
  isMyTurn: boolean
  drawnSel: number | null
  setDrawnSel: (n: number | null) => void
  doAction: (a: Record<string, any>) => void
  onHoverCard: (c: any) => void
}

export default function TechLine({ game, defs, myTeam, isMyTurn, drawnSel, doAction, onHoverCard, setDrawnSel }: Props) {
  function clickCard(tcIndex: number) {
    if (drawnSel == null || !isMyTurn) return
    const tc = game.tech_line.find((t) => t.index === tcIndex)!
    if (tc.teched_by === myTeam) return
    if ((tc.spells_under[String(myTeam)] || 0) >= 1) {
      doAction({ type: 'tech_to', tech_index: tcIndex, spell_id: drawnSel })
    } else {
      doAction({ type: 'place_spell_under_tech', spell_id: drawnSel })
    }
    setDrawnSel(null)
  }
  return (
    <div className="techline">
      <div className="techline-label">TECH LINE</div>
      <div className="tech-cards">
        {game.tech_line.map((tc) => {
          const mineSpells = tc.spells_under[String(myTeam)] || 0
          const def = tc.is_unit ? defs.units[tc.name] : null
          const teched = tc.teched_by
          const locked = tc.tech_locked_by.length > 0
          return (
            <div
              key={tc.index}
              className={`tech-card ${teched ? 'teched side' + teched : ''} ${drawnSel != null && isMyTurn ? 'targetable' : ''}`}
              onClick={() => clickCard(tc.index)}
              onMouseEnter={(e) => {
                const lockNote = locked ? `\n\n🔒 Tech Lock: researching this costs ${tc.tech_locked_by.length} extra spell card(s).` : ''
                const techNote = teched ? `\n\nResearched by Side ${teched}.` : ''
                onHoverCard(tc.is_unit
                  ? { name: tc.name, def: { text: `Unit #${def?.index} — cost $${def?.cost}/${def?.rebate}. ${def?.text || ''}${lockNote}${techNote}` }, kind: 'spell', x: e.clientX, y: e.clientY }
                  : { name: tc.name, def: { text: specialText(tc.name) + lockNote + techNote }, kind: 'spell', x: e.clientX, y: e.clientY })
              }}
              onMouseLeave={() => onHoverCard(null)}
            >
              <div className="tech-idx">{tc.index}</div>
              <div className="tech-name">{tc.name}</div>
              {locked && <div className="tech-lock" title="Tech Lock: costs extra">🔒</div>}
              <div className="tech-slots">
                <span className="slot s1">{'●'.repeat(mineSpells === 0 ? 0 : mineSpells)}{mineSpells === 0 ? '○' : ''}</span>
              </div>
              <div className="tech-progress">
                <span className="dot-row side1">{game.tech_line && '▴'.repeat(tc.spells_under['1'] || 0)}</span>
                <span className="dot-row side2">{'▾'.repeat(tc.spells_under['2'] || 0)}</span>
              </div>
              {teched && <div className="tech-owned">★ S{teched}</div>}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function specialText(name: string): string {
  if (name === 'Copycat') return 'You can now tech to things your opponents have teched to. Both sides can tech to this ability.'
  if (name === 'Thaumaturgy') return 'You can now discard spell cards for $2×N each (N = number of boards).'
  if (name === 'Metamagic') return 'You can now freely assign any number of spell cards to the board or to the tech line.'
  return ''
}
