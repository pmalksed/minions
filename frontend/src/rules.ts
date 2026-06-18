import type { BoardState, UnitState, Defs, UnitDef } from './types'
import { key } from './hex'

const DIRS: [number, number][] = [
  [1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1],
]

export function neighbors(c: [number, number]): [number, number][] {
  return DIRS.map(([dq, dr]) => [c[0] + dq, c[1] + dr] as [number, number])
}

export function inDiamond(c: [number, number], w: number, h: number): boolean {
  return c[0] >= 0 && c[0] < w && c[1] >= 0 && c[1] < h
}

function hasEffect(u: UnitState, kind: string): boolean {
  return u.duration_effects.some((e) => e.kind === kind)
}

export function isFlying(u: UnitState, def: UnitDef): boolean {
  if (hasEffect(u, 'wingclip')) return false
  return !!def.flying
}
export function isPersistent(u: UnitState, def: UnitDef): boolean {
  return !!def.persistent || hasEffect(u, 'persistent')
}
export function isLumbering(u: UnitState, def: UnitDef): boolean {
  return !!def.lumbering || hasEffect(u, 'lumbering')
}
export function effMovement(u: UnitState, def: UnitDef): number {
  if (hasEffect(u, 'shackle')) return Math.min(1, def.movement)
  if (hasEffect(u, 'sticky_held')) return 0
  return def.movement
}
export function effRange(u: UnitState, def: UnitDef): number {
  let r = def.range
  if (hasEffect(u, 'shackle')) r = Math.min(1, r)
  return r
}
export function hasSpawn(u: UnitState, def: UnitDef): boolean {
  return !!def.spawn || hasEffect(u, 'spawn')
}

export function effDefense(u: UnitState, def: UnitDef): number {
  let d = def.defense
  if (hasEffect(u, 'shield')) d *= 2
  for (const e of u.duration_effects) {
    if (e.kind === 'protection') d += e.data?.amount ?? 3
    if (e.kind === 'def_buff') d += e.data?.amount ?? 0
  }
  return d
}

// Returns the displayed attack token and whether it's numerically modified.
export function effAttack(u: UnitState, def: UnitDef): { text: string; delta: number } {
  // special attack tokens (* / ** / *** / S) are not numerically modifiable here
  const setAttack = u.duration_effects.find((e) => e.kind === 'set_attack')
  if (typeof def.attack === 'string' && !setAttack) return { text: def.attack, delta: 0 }
  let n = setAttack ? setAttack.data.value : (def.attack as number)
  for (const e of u.duration_effects) {
    if (e.kind === 'atk_delta') {
      n += e.data?.amount ?? 0
      if (e.data?.floor != null) n = Math.max(e.data.floor, n)
    }
  }
  n = Math.max(0, n)
  const baseNum = typeof def.attack === 'number' ? def.attack : n
  return { text: String(n), delta: n - baseNum }
}

export function canEnterTerrain(u: UnitState, def: UnitDef, board: BoardState, c: [number, number]): boolean {
  const terr = board.terrain[key(c)] || 'normal'
  const flying = isFlying(u, def)
  if (terr === 'water' && !flying) return false
  let mod: string | null = null
  for (const [m, coord] of Object.entries(board.modifiers)) {
    if (coord[0] === c[0] && coord[1] === c[1]) mod = m
  }
  if (mod === 'firestorm' && def.defense < 4) return false
  if (mod === 'whirlwind' && !isPersistent(u, def)) return false
  if (mod === 'earthquake' && def.movement < 2) return false
  if (mod === 'flood' && !flying) return false
  return true
}

function occupant(board: BoardState, c: [number, number]): UnitState | null {
  return board.units.find((u) => u.coord && u.coord[0] === c[0] && u.coord[1] === c[1]) || null
}

export function reachableHexes(board: BoardState, unit: UnitState, defs: Defs): Set<string> {
  const def = defs.units[unit.type]
  if (!def) return new Set()
  const maxSteps = effMovement(unit, def) - unit.move_used
  const result = new Set<string>()
  if (maxSteps <= 0 || unit.has_attacked || unit.spawned_off || unit.fresh) return result
  if (!unit.coord) return result
  const flying = isFlying(unit, def)
  const ghosts = new Set(board.ghosts.map((g) => key(g.coord)))
  const visited = new Set<string>([key(unit.coord)])
  let frontier: [number, number][] = [unit.coord]
  let dist = 0
  const passable = (c: [number, number]): boolean => {
    if (!inDiamond(c, board.width, board.height)) return false
    if (!canEnterTerrain(unit, def, board, c)) return false
    const occ = occupant(board, c)
    if (occ) return flying || occ.owner === unit.owner
    return true
  }
  const canStop = (c: [number, number]): boolean => {
    if (!inDiamond(c, board.width, board.height)) return false
    if (!canEnterTerrain(unit, def, board, c)) return false
    if (occupant(board, c)) return false
    if (ghosts.has(key(c))) return false
    return true
  }
  while (dist < maxSteps && frontier.length) {
    const next: [number, number][] = []
    for (const cur of frontier) {
      for (const nb of neighbors(cur)) {
        const k = key(nb)
        if (visited.has(k)) continue
        visited.add(k)
        if (canStop(nb)) result.add(k)
        if (passable(nb)) next.push(nb)
      }
    }
    frontier = next
    dist++
  }
  return result
}

export function attackableTargets(board: BoardState, unit: UnitState, defs: Defs): Set<number> {
  const def = defs.units[unit.type]
  const out = new Set<number>()
  if (!def || !unit.coord) return out
  if (unit.spawned_off || unit.fresh) return out
  if (hasEffect(unit, 'freeze')) return out
  if (isLumbering(unit, def) && unit.has_moved) return out
  // numeric non-flurry already attacked => done
  const r = effRange(unit, def)
  for (const t of board.units) {
    if (!t.coord || t.owner === unit.owner) continue
    const dist = (Math.abs(unit.coord[0] - t.coord[0]) + Math.abs(unit.coord[1] - t.coord[1]) +
      Math.abs(unit.coord[0] - t.coord[0] + unit.coord[1] - t.coord[1])) / 2
    if (dist <= r) out.add(t.id)
  }
  return out
}

export function spawnableHexes(board: BoardState, owner: number, unitDef: UnitDef, unit: UnitState, defs: Defs): Set<string> {
  // empty, terrain-legal hexes adjacent to a non-fresh friendly spawn source
  const out = new Set<string>()
  const ghosts = new Set(board.ghosts.map((g) => key(g.coord)))
  const sources = board.units.filter(
    (u) => u.coord && u.owner === owner && !u.fresh && hasSpawn(u, defs.units[u.type]),
  )
  for (const s of sources) {
    for (const nb of neighbors(s.coord!)) {
      if (!inDiamond(nb, board.width, board.height)) continue
      const k = key(nb)
      if (occupant(board, nb)) continue
      if (ghosts.has(k)) continue
      if (!canEnterTerrain(unit, unitDef, board, nb)) continue
      out.add(k)
    }
  }
  return out
}
