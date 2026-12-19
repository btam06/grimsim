import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useEffect, useState } from 'react'
import { PHASES, TURNS } from '../phases'
import CodexRules from './CodexRules'
import { loadLookups } from './DatasheetDialog'

// A list's codex: each datasheet in it once - a unit with the leader and
// support units attached to it as one (Core Rules 19.04), its datasheets
// together ("Lychguard + Overlord") - as a box summarising it: how many
// units of it there are, an icon for each phase one of its abilities
// happens in, then each kind of model with its profile and the
// weapons and wargear those models carry across all of them. Clicking a box
// opens its datasheet (`onOpen` with the first unit - the bodyguard's). `units` are in the
// order to show them. After them, the list's detachments' rules and its
// stratagems (CodexRules).
function CodexView({
  detachmentRules = [],
  detachments = [],
  factionUnits,
  models,
  onOpen,
  units,
  wargear,
  weapons,
}) {
  const nameOf = (list, id) => list.find((x) => x.id === id)?.name ?? `#${id}`
  // The datasheet abilities (fetched once, shared with the datasheets).
  const [abilities, setAbilities] = useState([])
  useEffect(() => {
    loadLookups()
      .then((lookups) => setAbilities(lookups.datasheetAbilities))
      .catch(() => setAbilities([]))
  }, [])

  // The phases the units' abilities happen in - each with an icon and those
  // abilities' names (and whose turn, if it's one player's).
  const phasesOf = (unitModels) => {
    const ids = new Set()
    unitModels.forEach((um) => {
      models.find((m) => m.id === um.model_id)?.ability_ids.forEach((id) => ids.add(id))
      um.wargear_ids.forEach((gid) =>
        wargear.find((g) => g.id === gid)?.ability_ids.forEach((id) => ids.add(id))
      )
    })
    const timed = abilities.filter((a) => ids.has(a.id) && a.timings?.length)
    return PHASES.map((p) => ({
      ...p,
      uses: timed.flatMap((a) =>
        a.timings
          .filter((t) => t.phase === p.phase)
          .map((t) => (TURNS[t.turn] ? `${a.name} (${TURNS[t.turn]})` : a.name))
      ),
    })).filter((p) => p.uses.length > 0)
  }

  // The list's units by datasheet(s), in the order each first appears: an
  // attached unit with the unit it's attached to.
  const inList = new Set(units.map((u) => u.id))
  const attachedTo = (u) => units.filter((a) => a.attached_to_id === u.id)
  const byDatasheet = new Map()
  units
    .filter((u) => u.attached_to_id == null || !inList.has(u.attached_to_id))
    .forEach((u) => {
      const sheets = [u, ...attachedTo(u)].map((x) => x.faction_unit_id)
      const key = sheets.join('+')
      const entry = byDatasheet.get(key) ?? { sheets, copies: [] }
      entry.copies.push(u)
      byDatasheet.set(key, entry)
    })

  const rules = <CodexRules detachmentRules={detachmentRules} detachments={detachments} />
  if (byDatasheet.size === 0)
    return (
      <>
        <p className="hint">No units yet</p>
        {rules}
      </>
    )

  return (
    <>
    <div className="codex">
      {[...byDatasheet.entries()].map(([key, { sheets, copies }]) => {
        const unitModels = copies.flatMap((u) => [u, ...attachedTo(u)].flatMap((x) => x.unit_models))
        // Each kind of model once, with the weapons and wargear any of them
        // carry.
        const kinds = new Map()
        unitModels.forEach((um) => {
          const kind = kinds.get(um.model_id) ?? { weapons: new Set(), wargear: new Set() }
          um.weapon_ids.forEach((id) => kind.weapons.add(id))
          um.wargear_ids.forEach((id) => kind.wargear.add(id))
          kinds.set(um.model_id, kind)
        })
        const phases = phasesOf(unitModels)
        const sizes = [
          ...new Set(
            copies.map((u) => [u, ...attachedTo(u)].reduce((n, x) => n + x.unit_models.length, 0))
          ),
        ].sort((a, b) => a - b)
        return (
          <button
            key={key}
            type="button"
            className="codex-box"
            onClick={() => onOpen(copies[0])}
          >
            <span className="codex-box__header">
              <strong>
                {sheets.map((id) => nameOf(factionUnits, id)).join(' + ')}
                {copies.length > 1 && ` ×${copies.length}`}
              </strong>
              {phases.length > 0 && (
                <span className="codex-box__phases">
                  {phases.map((p) => (
                    <span
                      key={p.phase}
                      className="codex-box__phase"
                      title={`${p.label}: ${p.uses.join(', ')}`}
                      aria-label={`${p.label}: ${p.uses.join(', ')}`}
                    >
                      <FontAwesomeIcon icon={p.icon} />
                    </span>
                  ))}
                </span>
              )}
            </span>
            {sizes.length > 0 && sizes[sizes.length - 1] > 1 && (
              <span className="hint">
                {sizes.join(' / ')} model{sizes[sizes.length - 1] > 1 ? 's' : ''}
              </span>
            )}
            {[...kinds.entries()].map(([modelId, kind]) => {
              const model = models.find((m) => m.id === modelId)
              if (!model) return null
              return (
                <span key={modelId} className="codex-box__model">
                  {kinds.size > 1 && <span className="codex-box__model-name">{model.name}</span>}
                  <span className="codex-box__stats">
                    M {model.movement}" · T {model.toughness} · Sv {model.save}+
                    {model.invulnerable && ` (${model.invulnerable}++)`} · W {model.wounds} · Ld{' '}
                    {model.leadership}+ · OC {model.oc}
                  </span>
                  {kind.weapons.size > 0 && (
                    <span className="codex-box__gear">
                      {[...kind.weapons].map((id) => nameOf(weapons, id)).join(', ')}
                    </span>
                  )}
                  {kind.wargear.size > 0 && (
                    <span className="codex-box__gear hint">
                      {[...kind.wargear].map((id) => nameOf(wargear, id)).join(', ')}
                    </span>
                  )}
                </span>
              )
            })}
          </button>
        )
      })}
    </div>
    {rules}
    </>
  )
}

export default CodexView
