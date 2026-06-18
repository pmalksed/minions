import { useMemo, useRef, useState } from 'react'
import type { BoardState, Defs, GameState, UnitState } from '../types'
import { axialToPixel, boardOrigin, boardPixelSize, hexPolygon, key } from '../hex'
import { reachableHexes, attackableTargets, spawnableHexes, effMovement, effDefense, effAttack } from '../rules'

const TERRAIN_COLORS: Record<string, string> = {
  normal: '#5a7d4a',
  water: '#2f6fb0',
  graveyard: '#4a4a52',
  mana: '#6b4a8a',
}
const MOD_COLORS: Record<string, string> = {
  firestorm: '#c0392b',
  whirlwind: '#7d6fb0',
  earthquake: '#8a6d3b',
  flood: '#1f4f80',
}

export interface Selection {
  board: number
  kind: 'unit' | 'reinforcement'
  unitId: number
}

interface Props {
  board: BoardState
  game: GameState
  defs: Defs
  myTeam: number
  isMyTurn: boolean
  selection: Selection | null
  flurryOne: boolean
  size?: number
  castStepKind: string | null
  onCastPick: (pick: { kind: 'unit' | 'hex'; value: any }) => void
  onSelect: (sel: Selection | null) => void
  onAction: (a: Record<string, any>) => void
  onHoverUnit: (u: UnitState | null, def: any, x: number, y: number) => void
  onHoverHex: (terrain: string | null, x: number, y: number) => void
}

export default function BoardView(props: Props) {
  const { board, defs, myTeam, isMyTurn, selection, flurryOne } = props
  const SIZE = props.size ?? 30
  const svgRef = useRef<SVGSVGElement>(null)
  const [drag, setDrag] = useState<{ unitId: number; x: number; y: number } | null>(null)

  const [w, h] = useMemo(() => boardPixelSize(board.width, board.height, SIZE), [board.width, board.height, SIZE])
  const [ox, oy] = useMemo(() => boardOrigin(board.width, board.height, SIZE), [board.width, board.height, SIZE])
  const pad = 6

  const selUnit: UnitState | null = selection && selection.board === board.index
    ? board.units.find((u) => u.id === selection.unitId) || null
    : null

  const moveHexes = useMemo(() => {
    if (selUnit && selection?.kind === 'unit') return reachableHexes(board, selUnit, defs)
    return new Set<string>()
  }, [selUnit, board, defs, selection])

  const atkTargets = useMemo(() => {
    if (selUnit && selection?.kind === 'unit') return attackableTargets(board, selUnit, defs)
    return new Set<number>()
  }, [selUnit, board, defs, selection])

  const spawnHexes = useMemo(() => {
    if (selUnit && selection?.kind === 'reinforcement') {
      return spawnableHexes(board, myTeam, defs.units[selUnit.type], selUnit, defs)
    }
    return new Set<string>()
  }, [selUnit, board, defs, selection, myTeam])

  const center = (q: number, r: number): [number, number] => {
    const [x, y] = axialToPixel(q, r, SIZE)
    return [x - ox + pad, y - oy + pad]
  }

  function unitAt(c: [number, number]): UnitState | null {
    return board.units.find((u) => u.coord && u.coord[0] === c[0] && u.coord[1] === c[1]) || null
  }

  function clickHex(q: number, r: number) {
    if (!isMyTurn) return
    const c: [number, number] = [q, r]
    const here = unitAt(c)
    // cast-targeting mode intercepts all clicks
    if (props.castStepKind) {
      if (props.castStepKind === 'dest') { props.onCastPick({ kind: 'hex', value: [q, r] }); return }
      if (here) props.onCastPick({ kind: 'unit', value: here.id })
      return
    }
    // spawn mode
    if (selUnit && selection?.kind === 'reinforcement') {
      if (spawnHexes.has(key(c))) {
        props.onAction({ type: 'spawn', board: board.index, unit: selUnit.id, dest: [q, r] })
        props.onSelect(null)
        return
      }
    }
    if (selUnit && selection?.kind === 'unit') {
      if (here && here.owner !== myTeam && atkTargets.has(here.id)) {
        const def = defs.units[selUnit.type]
        const amount = def.flurry && flurryOne ? 1 : undefined
        props.onAction({ type: 'attack', board: board.index, unit: selUnit.id, target: here.id, amount })
        return
      }
      if (!here && moveHexes.has(key(c))) {
        props.onAction({ type: 'move', board: board.index, unit: selUnit.id, dest: [q, r] })
        return
      }
    }
    // select a friendly unit
    if (here && here.owner === myTeam) {
      props.onSelect({ board: board.index, kind: 'unit', unitId: here.id })
      return
    }
    props.onSelect(null)
  }

  function rightClickUnit(e: React.MouseEvent, u: UnitState) {
    e.preventDefault()
    if (!isMyTurn || u.owner !== myTeam) return
    props.onAction({ type: 'undo_unit', board: board.index, unit: u.id })
  }

  function doubleClickUnit(u: UnitState) {
    // Blink keyword: return the unit to reinforcements at any time.
    if (!isMyTurn || u.owner !== myTeam) return
    const d = defs.units[u.type]
    // Persistent units can never return to reinforcements, so Blink is inert for them.
    if (d?.blink && !d?.persistent) {
      props.onAction({ type: 'blink_ability', board: board.index, unit: u.id })
    }
  }

  // drag handlers
  function onMouseDownUnit(e: React.MouseEvent, u: UnitState) {
    if (e.button !== 0) return
    if (!isMyTurn || u.owner !== myTeam) return
    props.onSelect({ board: board.index, kind: 'unit', unitId: u.id })
    setDrag({ unitId: u.id, x: e.clientX, y: e.clientY })
  }
  function onMouseMove(e: React.MouseEvent) {
    if (drag) setDrag({ ...drag, x: e.clientX, y: e.clientY })
  }
  function onMouseUp(e: React.MouseEvent) {
    if (!drag) return
    const rect = svgRef.current!.getBoundingClientRect()
    const px = e.clientX - rect.left
    const py = e.clientY - rect.top
    // find nearest hex center
    let best: [number, number] | null = null
    let bestD = Infinity
    for (let r = 0; r < board.height; r++) {
      for (let q = 0; q < board.width; q++) {
        const [cx, cy] = center(q, r)
        const d = (cx - px) ** 2 + (cy - py) ** 2
        if (d < bestD) { bestD = d; best = [q, r] }
      }
    }
    if (best && bestD < (SIZE * SIZE)) {
      clickHex(best[0], best[1])
    }
    setDrag(null)
  }

  const ended = board.ended_reason !== null
  const lockedNotMine = board.first_mover_after_reset !== null && board.first_mover_after_reset !== myTeam

  return (
    <div className="board-wrap">
      <div className="board-title">
        <span>{board.name}</span>
        {ended && <span className="badge">ending: {board.ended_reason}</span>}
        {board.necro_choices[String(myTeam)] && isMyTurn && (
          <span className="badge warn">choose necromancer ↓</span>
        )}
      </div>
      <svg
        ref={svgRef}
        width={w + pad * 2}
        height={h + pad * 2}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={() => setDrag(null)}
        className="board-svg"
      >
        {/* terrain */}
        {Object.entries(board.terrain).map(([k, terr]) => {
          const [q, r] = k.split(',').map(Number)
          const [cx, cy] = center(q, r)
          let mod: string | null = null
          for (const [m, coord] of Object.entries(board.modifiers)) {
            if (coord[0] === q && coord[1] === r) mod = m
          }
          const isStart = (board.start_hex['1'] && board.start_hex['1'][0] === q && board.start_hex['1'][1] === r) ||
            (board.start_hex['2'] && board.start_hex['2'][0] === q && board.start_hex['2'][1] === r)
          const startSide = board.start_hex['1'] && board.start_hex['1'][0] === q && board.start_hex['1'][1] === r ? 1 : 2
          return (
            <g key={k}>
              <polygon
                points={hexPolygon(cx, cy, SIZE)}
                fill={mod ? MOD_COLORS[mod] : TERRAIN_COLORS[terr] || '#444'}
                stroke={isStart ? (startSide === 1 ? '#e0c040' : '#4090e0') : '#0003'}
                strokeWidth={isStart ? 3 : 1}
                onMouseEnter={(e) => props.onHoverHex(mod ? `${terr} (${mod})` : terr, e.clientX, e.clientY)}
                onMouseLeave={() => props.onHoverHex(null, 0, 0)}
                onClick={() => clickHex(q, r)}
                style={{ cursor: isMyTurn ? 'pointer' : 'default' }}
              />
              {board.terrain[k] === 'graveyard' && (
                <text x={cx} y={cy + 4} className="terr-icon" textAnchor="middle">✝</text>
              )}
              {board.terrain[k] === 'mana' && (
                <text x={cx} y={cy + 5} className="terr-icon" textAnchor="middle">✦</text>
              )}
              {mod && <text x={cx} y={cy - 8} className="terr-mod" textAnchor="middle">{mod[0].toUpperCase()}</text>}
            </g>
          )
        })}

        {/* move/attack/spawn highlights */}
        {[...moveHexes].map((k) => {
          const [q, r] = k.split(',').map(Number)
          const [cx, cy] = center(q, r)
          return <polygon key={'m' + k} points={hexPolygon(cx, cy, SIZE)} className="hl-move" onClick={() => clickHex(q, r)} />
        })}
        {[...spawnHexes].map((k) => {
          const [q, r] = k.split(',').map(Number)
          const [cx, cy] = center(q, r)
          return <polygon key={'s' + k} points={hexPolygon(cx, cy, SIZE)} className="hl-spawn" onClick={() => clickHex(q, r)} />
        })}

        {/* ghosts */}
        {board.ghosts.map((g, i) => {
          const [cx, cy] = center(g.coord[0], g.coord[1])
          return <polygon key={'g' + i} points={hexPolygon(cx, cy, SIZE * 0.8)} className="ghost" />
        })}

        {/* units */}
        {board.units.filter((u) => u.coord).map((u) => {
          const [cx, cy] = center(u.coord![0], u.coord![1])
          const def = defs.units[u.type]
          const isAtkTarget = atkTargets.has(u.id) && u.owner !== myTeam
          const selected = selUnit?.id === u.id
          return (
            <UnitGlyph
              key={u.id} u={u} def={def} cx={cx} cy={cy} size={SIZE}
              selected={selected} atkTarget={isAtkTarget}
              onClick={() => clickHex(u.coord![0], u.coord![1])}
              onDoubleClick={() => doubleClickUnit(u)}
              onContextMenu={(e: React.MouseEvent) => rightClickUnit(e, u)}
              onMouseDown={(e: React.MouseEvent) => onMouseDownUnit(e, u)}
              onMouseEnter={(e: React.MouseEvent) => props.onHoverUnit(u, def, e.clientX, e.clientY)}
              onMouseLeave={() => props.onHoverUnit(null, null, 0, 0)}
            />
          )
        })}
      </svg>
      {lockedNotMine && <div className="board-locked">opponent resigned — you cannot move here this turn</div>}
      {drag && (() => {
        const du = board.units.find((u) => u.id === drag.unitId)
        if (!du) return null
        return (
          <div className="drag-ghost" style={{ left: drag.x + 8, top: drag.y + 8,
            background: du.owner === 1 ? '#d9b43a' : '#3a78d9' }}>{du.type}</div>
        )
      })()}
    </div>
  )
}

function UnitGlyph({ u, def, cx, cy, size, selected, atkTarget, onClick, onDoubleClick, onContextMenu, onMouseDown, onMouseEnter, onMouseLeave }: any) {
  if (!def) return null
  const color = u.owner === 1 ? '#d9b43a' : '#3a78d9'
  const dark = u.owner === 1 ? '#7a6010' : '#103a7a'
  const moveLeft = effMovement(u, def) - u.move_used
  const baseMove = def.movement
  const effDef = effDefense(u, def)
  const defRemain = effDef - u.damage
  // attack display (effective, accounting for buffs/debuffs)
  const eff = effAttack(u, def)
  let atkText = eff.text
  if (def.flurry && /^\d+$/.test(eff.text)) atkText = String(Number(eff.text) - u.attack_used)
  const atkUsed = !def.flurry && u.has_attacked
  const fresh = u.fresh
  const exhausted = u.has_attacked || u.spawned_off
  const r = (size ?? 30) * 0.82
  const short = u.type.length > 8 ? u.type.slice(0, 7) + '…' : u.type
  const moveColor = moveLeft < baseMove ? '#ff7b7b' : (moveLeft > baseMove ? '#8cff8c' : '#fff')
  const defColor = u.damage > 0 ? '#ff7b7b' : (effDef > def.defense ? '#8cff8c' : '#fff')
  const atkColor = atkUsed ? '#888' : (eff.delta < 0 ? '#ff7b7b' : (eff.delta > 0 ? '#8cff8c' : '#fff'))
  return (
    <g
      onClick={onClick} onDoubleClick={onDoubleClick} onContextMenu={onContextMenu} onMouseDown={onMouseDown}
      onMouseEnter={onMouseEnter} onMouseLeave={onMouseLeave}
      style={{ cursor: 'pointer', opacity: fresh ? 0.55 : 1 }}
    >
      <polygon
        points={hexPolygon(cx, cy, r)}
        fill={color} stroke={selected ? '#fff' : (atkTarget ? '#ff3b3b' : dark)}
        strokeWidth={selected ? 4 : (atkTarget ? 3 : 2)}
      />
      {exhausted && <polygon points={hexPolygon(cx, cy, r)} fill="#0004" />}
      <text x={cx} y={cy + 3} textAnchor="middle" className="unit-name">{short}</text>
      <text x={cx - r * 0.62} y={cy - r * 0.42} textAnchor="middle" className="unit-stat" fill={moveColor}>{moveLeft}</text>
      <text x={cx - r * 0.62} y={cy + r * 0.7} textAnchor="middle" className="unit-stat" fill={atkColor}>{atkText}</text>
      <text x={cx + r * 0.6} y={cy + r * 0.7} textAnchor="middle" className="unit-stat" fill={defColor}>{defRemain}</text>
      {u.duration_effects.length > 0 && (
        <text x={cx + r * 0.58} y={cy - r * 0.42} textAnchor="middle" className="unit-stat">⏳</text>
      )}
    </g>
  )
}
