export type Coord = [number, number]

export interface UnitState {
  id: number
  type: string
  owner: number
  coord: Coord | null
  damage: number
  move_used: number
  attack_used: number
  has_attacked: boolean
  has_moved: boolean
  spawned_off: boolean
  fresh: boolean
  duration_effects: { spell: string; caster: number; kind: string; data: any }[]
}

export interface SpellInstance { id: number; name: string }

export interface BoardState {
  index: number
  name: string
  width: number
  height: number
  terrain: Record<string, string>
  modifiers: Record<string, Coord>
  units: UnitState[]
  start_hex: Record<string, Coord>
  spell_hand: Record<string, SpellInstance[]>
  ghosts: { coord: Coord; unit_type: string; owner: number }[]
  ended_reason: string | null
  ended_by: number | null
  first_mover_after_reset: number | null
  necro_choices: Record<string, string[] | null>
}

export interface TechCardState {
  index: number
  name: string
  is_unit: boolean
  spells_under: Record<string, number>
  teched_by: number | null
  tech_locked_by: number[]
}

export interface TokenState {
  name: string
  owner: number | null
  on_board: boolean
  facing: number | null
  pennies: Record<string, number>
  used: boolean
  locked: boolean
}

export interface SideState {
  team: number
  souls: number
  mana: number
  teched: string[]
  pending_tech: string[]
  copycat: boolean
  thaumaturgy: boolean
  metamagic: boolean
  drawn_pool: SpellInstance[]
  deck_count: number
  discard_count: number
  unlimited_mana: boolean
  free_unit_pending: boolean
  banned_unit: string | null
  spell_cost_multiplier?: number
  extra_sorcery_cost?: number
  spells_only_research?: boolean
}

export interface GameState {
  id: string
  num_boards: number
  boards: BoardState[]
  sides: Record<string, SideState>
  tech_line: TechCardState[]
  tokens: TokenState[]
  current_side: number
  turn_number: number
  vp: Record<string, number>
  vp_to_win: number
  phase: string
  winner: number | null
  timer_seconds: number
  turn_deadline: number | null
  ended_turn: Record<string, boolean>
  first_turn: boolean
  log: string[]
  action_count: number
}

export interface UnitDef {
  name: string
  index: number
  cost: number
  rebate: number
  movement: number
  flying: boolean
  lumbering: boolean
  attack: number | string
  range: number
  flurry: boolean
  defense: number
  persistent: boolean
  ward: boolean
  blink: boolean
  spawn: boolean
  spawns_terrain: string[]
  text: string
  abilities: string[]
  is_necromancer?: boolean
  soul_bonus?: number
}

export interface Defs {
  units: Record<string, UnitDef>
  spells: Record<string, any>
  tokens: Record<string, any>
  tech_units: string[]
  specials: string[]
  necromancers: string[]
}
