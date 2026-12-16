// A list as text, laid out like the official app's export so it can be
// shared, and read back in by the list import ("Transcribe"):
//
//   Warcrimes wcw
//
//   Space Marines
//   Ultramarines
//   Gladius Task Force (1 Detachment Points)
//   Strike Force (2,000 Points)
//
//   CHARACTERS
//
//   Captain (95 Points)
//     • Warlord
//     • Enhancements: Artificer Armour
//     • 1x Master-crafted power weapon
//     • Leading: Intercessor Squad
//
//   Intercessor Squad (80 Points)
//     • 1x Intercessor Sergeant
//       ◦ 1x Bolt rifle
//     • 4x Intercessor
//       ◦ 4x Bolt rifle
//
// (The list's own points aren't on its name's line: the import would take
// them for its battle size.)

import { profileGroup } from './weaponProfiles'

const BATTLE_SIZES = { 1000: 'Incursion', 2000: 'Strike Force', 3000: 'Onslaught' }

// Sections, in order: a unit goes under the first it's in.
export const EXPORT_SECTIONS = ['CHARACTERS', 'BATTLELINE', 'DEDICATED TRANSPORTS', 'OTHER DATASHEETS']

const points = (n) => `${n.toLocaleString('en-US')} Points`

// How many of each name, in the order first seen: "2x Bolt rifle".
function counted(names) {
  const counts = new Map()
  for (const name of names) counts.set(name, (counts.get(name) ?? 0) + 1)
  return [...counts].map(([name, n]) => `${n}x ${name}`)
}

// A model's weapons (by name and type), each once whatever its profiles
// ("Plasma cannon - standard" and "- supercharge" are a plasma cannon, a
// staff of light's ranged and melee profiles one staff) - but twice if it
// has two (two heavy stubbers).
function weaponsOf(weapons) {
  const groups = new Map()
  for (const weapon of weapons) {
    const group = profileGroup(weapon.name) ?? weapon.name
    const profile = `${weapon.name}\u0000${weapon.weapon_type}`
    const counts = groups.get(group) ?? new Map()
    counts.set(profile, (counts.get(profile) ?? 0) + 1)
    groups.set(group, counts)
  }
  return [...groups].flatMap(([group, counts]) => {
    // (A weapon with one profile keeps its own name.)
    const names = new Set([...counts.keys()].map((p) => p.split('\u0000')[0]))
    const shown = names.size === 1 ? [...names][0] : group
    return Array(Math.max(...counts.values())).fill(shown)
  })
}

// `list`: the list; `units`: its units; `name`: id -> name lookups for
// models, wargear, enhancements, detachment rules and faction units; `weapon`: id -> weapon; `sectionOf(unit)`:
// one of EXPORT_SECTIONS; `warlordId`, `factionName`, `detachments` (the
// list's), `dispositionName`.
export function listAsText({
  list,
  units,
  factionName,
  detachments,
  dispositionName,
  warlordId,
  sectionOf,
  name,
  weapon,
  enhancementPoints,
}) {
  const lines = [list.name, '', factionName]
  if (list.subfaction) lines.push(list.subfaction)
  if (detachments.length > 0) {
    const dp = detachments.reduce((sum, d) => sum + (d.dp ?? 0), 0)
    lines.push(`${detachments.map((d) => d.name).join(' and ')} (${dp} Detachment Points)`)
  }
  if (dispositionName) lines.push(dispositionName)
  const size = BATTLE_SIZES[list.points_limit]
  lines.push(size ? `${size} (${points(list.points_limit)})` : `${points(list.points_limit)}`)

  const unitName = (u) => name.factionUnit(u.faction_unit_id)
  const byName = (a, b) => unitName(a).localeCompare(unitName(b)) || a.id - b.id
  const leading = (u) => units.find((t) => t.id === u.attached_to_id)

  const unitLines = (u) => {
    const enhancementIds = [
      ...(u.upgrade_id !== null ? [u.upgrade_id] : []),
      ...u.unit_models.map((m) => m.enhancement_id).filter((id) => id !== null),
    ]
    const total = u.points + enhancementIds.reduce((sum, id) => sum + enhancementPoints(id), 0)
    const out = [`${unitName(u)} (${points(total)})`]
    if (u.id === warlordId) out.push('  • Warlord')
    for (const id of enhancementIds) out.push(`  • Enhancements: ${name.enhancement(id)}`)
    // (Detachment rules it's selected for, e.g. Houndpack Alphas.)
    for (const id of u.selected_rule_ids ?? []) out.push(`  • Selected: ${name.rule(id)}`)
    const itemsOf = (models) =>
      models.flatMap((m) => [
        ...weaponsOf(m.weapon_ids.map(weapon)),
        ...m.wargear_ids.map(name.wargear),
      ])
    if (u.unit_models.length === 1) {
      // (A one-model unit: just its items.)
      for (const item of counted(itemsOf(u.unit_models))) out.push(`  • ${item}`)
    } else {
      // Models alike - the same model, the same wargear: how many, then
      // what they have between them. (So it reads back as built: a model
      // listed once with everything its kind has would have it shared out
      // however the import likes.)
      const groups = new Map()
      for (const m of u.unit_models) {
        const key = [m.model_id, [...m.weapon_ids].sort(), [...m.wargear_ids].sort()].join('|')
        groups.set(key, [...(groups.get(key) ?? []), m])
      }
      for (const models of groups.values()) {
        out.push(`  • ${models.length}x ${name.model(models[0].model_id)}`)
        for (const item of counted(itemsOf(models))) out.push(`    ◦ ${item}`)
      }
    }
    const target = leading(u)
    if (target) out.push(`  • Leading: ${unitName(target)}`)
    return out
  }

  for (const section of EXPORT_SECTIONS) {
    const inSection = units.filter((u) => sectionOf(u) === section).sort(byName)
    if (inSection.length === 0) continue
    lines.push('', section)
    for (const u of inSection) lines.push('', ...unitLines(u))
  }
  return lines.join('\n') + '\n'
}
