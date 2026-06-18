// Per-spell targeting configuration for the cast flow.
export type StepKind =
  | 'unit'            // any unit
  | 'unit_friendly'
  | 'unit_enemy'
  | 'unit_damaged'    // any damaged unit
  | 'unit_damaged_enemy'
  | 'unit2_friendly'  // second friendly unit -> target2
  | 'unit2_enemy'     // second enemy unit -> target2
  | 'dest'            // a hex -> dest
  | 'terrain'         // choose terrain type
  | 'terrain_existing'// choose an existing placed terrain (Normalize)
  | 'choice'          // Wild Card action choice

export interface Step { kind: StepKind; prompt: string }

export interface CastConfig {
  steps: Step[]
  auto?: boolean // no steps -> cast immediately
}

const U = (prompt: string, kind: StepKind = 'unit'): Step => ({ kind, prompt })

export function castConfig(name: string): CastConfig {
  switch (name) {
    case 'Fester': case 'Dismember':
      return { steps: [U('Pick a damaged enemy', 'unit_damaged_enemy')] }
    case 'Mass Fester':
      return { steps: [U('Pick damaged enemy #1', 'unit_damaged_enemy'), U('Pick #2 (or click it again to finish)', 'unit2_enemy')] }
    case 'Critical Hit':
      return { steps: [U('Pick an enemy', 'unit_enemy')] }
    case 'Wild Card':
      return { steps: [U('Pick a damaged enemy', 'unit_damaged_enemy'), { kind: 'choice', prompt: 'Choose: damage / unsummon / move' }] }
    case 'Unsummon':
      return { steps: [U('Pick a damaged minion', 'unit_damaged')] }
    case 'Stumble': case 'Double Stumble':
      return { steps: [U('Pick a damaged minion', 'unit_damaged'), { kind: 'dest', prompt: 'Pick destination hex' }] }
    case 'Trap': case 'Force Back':
      return { steps: [U('Pick a damaged enemy', 'unit_damaged_enemy'), { kind: 'dest', prompt: 'Pick destination hex' }] }
    case 'Reposition': case 'Retreat': case 'Teleport':
      return { steps: [U('Pick a friendly minion', 'unit_friendly'), { kind: 'dest', prompt: 'Pick destination hex' }] }
    case 'Portal':
      return { steps: [U('Pick first friendly', 'unit_friendly'), U('Pick second friendly', 'unit2_friendly')] }
    case 'Cleave': case 'Sunder': case 'Into the Void':
      return { steps: [U('Pick your attacker', 'unit_friendly'), U('Pick the enemy in its range', 'unit2_enemy')] }
    case 'Unholy Might':
      return { steps: [U('Pick enemy adjacent to your Necromancer', 'unit_enemy')] }
    case 'Shield': case 'Protection': case 'Absorb': case 'Counterattack':
    case 'Thorns': case 'Taunt': case 'Sticky': case 'Soul Catcher': case 'Undying':
    case 'Spawn': case 'Raise Zombie': case 'Lesser Spawn': case 'Farspawn': case 'Blink':
      return { steps: [U('Pick a friendly minion', 'unit_friendly')] }
    case 'Weaken': case 'Lumbering': case 'Persistent':
      return { steps: [U('Pick a minion', 'unit')] }
    case 'Nerf': case 'Ray of Enfeeblement': case 'Freeze Ray': case 'Shackle': case 'Wing Clip':
      return { steps: [U('Pick an enemy minion', 'unit_enemy')] }
    case 'Impending Doom':
      return { steps: [U('Pick a damaged enemy', 'unit_damaged_enemy')] }
    case 'Firestorm': case 'Whirlwind': case 'Earthquake': case 'Flood':
      return { steps: [U('Pick a friendly minion', 'unit_friendly'), { kind: 'dest', prompt: 'Pick adjacent empty normal hex' }] }
    case 'Terraform':
      return { steps: [U('Pick a friendly minion', 'unit_friendly'), { kind: 'terrain', prompt: 'Choose terrain' }, { kind: 'dest', prompt: 'Pick adjacent empty normal hex' }] }
    case 'Normalize':
      return { steps: [{ kind: 'terrain_existing', prompt: 'Choose terrain to remove' }] }
    case 'Blockade':
      return { steps: [{ kind: 'dest', prompt: 'Pick an empty normal hex' }] }
    case 'Mana Well': case 'Drain': case 'Steal': case 'Stored Strength': case 'Undead Fortitude':
      return { steps: [], auto: true }
    default:
      return { steps: [], auto: true }
  }
}
