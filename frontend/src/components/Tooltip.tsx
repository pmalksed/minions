import type { UnitState, UnitDef } from '../types'
import { assetUrl } from '../api'

export function UnitTooltip({ u, def, x, y }: { u: UnitState; def: UnitDef; x: number; y: number }) {
  if (!def) return null
  const hasPng = def.index >= 1 && def.index <= 23
  const png = `${def.name}2.png`
  const stat = (label: string, cur: number | string, base: number | string) => (
    <div className="tt-stat">
      <span className="tt-label">{label}</span>
      <span>{cur === base ? cur : `${cur}/${base}`}</span>
    </div>
  )
  const moveLeft = def.movement - u.move_used
  const atkStr = typeof def.attack === 'number' ? String(def.attack) : def.attack
  const keywords: string[] = []
  if (def.flying) keywords.push('Flying')
  if (def.lumbering) keywords.push('Lumbering')
  if (def.flurry) keywords.push('Flurry')
  if (def.persistent) keywords.push('Persistent')
  if (def.ward) keywords.push('Ward')
  if (def.blink) keywords.push('Blink')
  if (def.spawn) keywords.push('Spawn')
  for (const e of u.duration_effects) keywords.push(`⏳${e.spell}`)
  const style = ttPos(x, y, 320)
  return (
    <div className="tooltip" style={style}>
      <div className="tt-head">{def.name}{def.is_necromancer ? ' (Necromancer)' : ''}</div>
      <div className="tt-body">
        {hasPng
          ? <img className="tt-img" src={assetUrl('unit', png)} onError={(e) => ((e.target as HTMLImageElement).style.display = 'none')} />
          : <UnitSvg name={def.name} necro={!!def.is_necromancer} />}
        <div className="tt-stats">
          {stat('Move', moveLeft, def.movement)}
          {stat('Atk', def.flurry ? `${Number(def.attack) - u.attack_used}` : atkStr, atkStr)}
          {stat('Range', def.range, def.range)}
          {stat('Def', def.defense - u.damage, def.defense)}
          {(def.cost > 0) && <div className="tt-stat"><span className="tt-label">Cost</span><span>${def.cost}/{def.rebate}</span></div>}
        </div>
      </div>
      {keywords.length > 0 && <div className="tt-keywords">{keywords.join(' · ')}</div>}
      {def.text && <div className="tt-text">{def.text}</div>}
    </div>
  )
}

function UnitSvg({ name, necro }: { name: string; necro: boolean }) {
  // Simple generated art for units without a PNG (Zombies, Necromancers).
  return (
    <svg className="tt-img" viewBox="0 0 110 150" width={110} height={150}>
      <rect x="0" y="0" width="110" height="150" rx="8" fill="#1a1d24" stroke="#353a45" />
      <polygon points="55,18 92,40 92,82 55,104 18,82 18,40" fill={necro ? '#3a2a52' : '#3a4a2a'} stroke="#6a6f7a" strokeWidth="2" />
      <text x="55" y="64" textAnchor="middle" fontSize="34" fill="#cfd2da">{necro ? '☠' : '🧟'}</text>
      <text x="55" y="128" textAnchor="middle" fontSize="13" fill="#e7e9ee" fontWeight="700">{name}</text>
    </svg>
  )
}

export function CardTooltip({ name, def, x, y }: { name: string; def: any; kind: 'spell' | 'token'; x: number; y: number }) {
  const style = ttPos(x, y, 280)
  const tags: string[] = []
  if (def?.sorcery) tags.push('Sorcery (1 mana)')
  if (def?.cantrip) tags.push('Cantrip (+1 mana)')
  if (def?.duration) tags.push('Duration')
  if (def?.spawn_phase_only) tags.push('Spawn Phase Only')
  return (
    <div className="tooltip" style={style}>
      <div className="tt-head">{name}</div>
      {tags.length > 0 && <div className="tt-keywords">{tags.join(' · ')}</div>}
      <div className="tt-text">{def?.text || def?.summary || ''}</div>
    </div>
  )
}

function ttPos(x: number, y: number, wEst: number): React.CSSProperties {
  const left = Math.min(x + 16, window.innerWidth - wEst - 10)
  const top = Math.min(y + 16, window.innerHeight - 260)
  return { left, top }
}
