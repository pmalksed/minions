import type { Defs, GameState } from './types'

const API = '/api'

export async function fetchDefs(): Promise<Defs> {
  const r = await fetch(`${API}/defs`)
  return r.json()
}

export async function fetchGame(id: string, team: number, numBoards: number, timer?: number | null, scenario?: string | null): Promise<GameState> {
  let url = `${API}/games/${id}?team=${team}&num_boards=${numBoards}`
  if (timer != null) url += `&timer=${timer}`
  if (scenario) url += `&scenario=${encodeURIComponent(scenario)}`
  const r = await fetch(url)
  if (!r.ok) throw new Error('fetch failed')
  return r.json()
}

export interface ActionResult {
  ok?: boolean
  error?: string
  needs_confirm?: boolean
  cascade?: number
  state?: GameState
  result?: any
}

export async function sendAction(
  id: string,
  team: number,
  action: Record<string, any>,
): Promise<ActionResult> {
  const r = await fetch(`${API}/games/${id}/action`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ team, action }),
  })
  const data = await r.json()
  if (!r.ok) {
    return { ok: false, error: data.error || 'error', state: data.state, result: data.result }
  }
  // Expected rule rejections come back as HTTP 200 with ok:false + error.
  if (data.ok === false) {
    return { ok: false, error: data.error, state: data.state, result: data.result }
  }
  // result may itself signal needs_confirm (undo)
  return { ok: true, state: data.state, result: data.result }
}

export function assetUrl(kind: 'unit' | 'spell' | 'token', filename: string): string {
  return `${API}/asset/${kind}/${encodeURIComponent(filename)}`
}
