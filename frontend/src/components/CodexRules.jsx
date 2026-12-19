import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useEffect, useState } from 'react'
import { listStratagems } from '../api'
import { PHASES, STRATAGEM_PHASES, STRATAGEM_TURNS } from '../phases'
import CardTextAccordion from './CardTextAccordion'

const ANY_PHASE = PHASES.find((p) => p.phase === 'any')
const byName = (a, b) => a.name.localeCompare(b.name)

// Every stratagem (fetched once, shared by every codex).
let stratagemsLoad = null
function loadStratagems() {
  stratagemsLoad ??= listStratagems().catch((err) => {
    stratagemsLoad = null
    throw err
  })
  return stratagemsLoad
}

// The phases a stratagem can be used in, with whose turn - its icons. One with
// no timings can be used in any phase, in either turn.
function stratagemPhases(stratagem) {
  if (stratagem.timings.length === 0) return [{ ...ANY_PHASE, turns: [], whose: 'either' }]
  return STRATAGEM_PHASES.map((p) => {
    const timings = stratagem.timings.filter((t) => t.phase === p.phase)
    return {
      ...p,
      turns: timings.map((t) => STRATAGEM_TURNS[t.turn]).filter(Boolean),
      used: timings.length > 0,
      whose: whoseTurn(timings),
    }
  }).filter((p) => p.used)
}

// A stratagem's whose-turn class in `phase` (red for the opponent's turn,
// half red for either), from its timings there; one with no timings is
// either.
function turnClass(stratagem, phase) {
  const timings = stratagem.timings.filter((t) => t.phase === phase)
  return `turn-${timings.length ? whoseTurn(timings) : 'either'}`
}

// Whether a stratagem can be used in `phase` (one with no timings can be used
// in any).
function usableIn(stratagem, phase) {
  return stratagem.timings.length === 0 || stratagem.timings.some((t) => t.phase === phase)
}

// Whose turn `timings` (a stratagem's, in one phase) are in: 'either' when
// any is either turn or they cover both, 'opponent' when they're all the
// opponent's, else 'own'.
function whoseTurn(timings) {
  const turns = new Set(timings.map((t) => t.turn))
  if (turns.has('either') || (turns.has('opponent_turn') && turns.has('your_turn'))) return 'either'
  return turns.has('opponent_turn') ? 'opponent' : 'own'
}

function PhaseIcons({ phases }) {
  return (
    <span className="codex-box__phases">
      {phases.map((p) => {
        const label = p.turns.length ? `${p.label} (${p.turns.join(', ')})` : p.label
        return (
          <span
            key={p.phase}
            className={`codex-box__phase turn-${p.whose}`}
            title={label}
            aria-label={label}
          >
            <FontAwesomeIcon icon={p.icon} />
            {p.whose === 'either' && (
              <span className="turn-either__lower" aria-hidden="true">
                <FontAwesomeIcon icon={p.icon} />
              </span>
            )}
          </span>
        )
      })}
    </span>
  )
}

// A list's codex, after its units: its detachments' rules in one accordion,
// then the stratagems it can use - the core ones and its detachments' - in
// another, shown one phase at a time (its tabs, the Command phase first).
function CodexRules({ detachmentRules, detachments }) {
  const [error, setError] = useState(null)
  const [phase, setPhase] = useState('command')
  const [stratagems, setStratagems] = useState([])
  useEffect(() => {
    loadStratagems()
      .then(setStratagems)
      .catch((err) => setError(err.message))
  }, [])

  const sorted = [...detachments].sort(byName)
  const groups = [
    { name: 'Core', stratagems: stratagems.filter((s) => s.is_core) },
    ...sorted.map((d) => ({
      name: d.name,
      stratagems: stratagems.filter((s) => s.detachment_ids.includes(d.id)),
    })),
  ].map((g) => ({ ...g, stratagems: g.stratagems.filter((s) => usableIn(s, phase)).sort(byName) }))
  const shown = STRATAGEM_PHASES.find((p) => p.phase === phase)

  return (
    <div className="codex-rules">
      {sorted.length > 0 && (
        <>
        <h4 className="codex-rules__header">Detachment rules</h4>
        <CardTextAccordion label="Show detachment rules">
          {sorted.map((d) => {
            const rules = detachmentRules.filter((r) => r.detachment_id === d.id).sort(byName)
            return (
              <div key={d.id} className="codex-rules__group">
                <h5>{d.name}</h5>
                {rules.length === 0 && <p className="hint">No rules</p>}
                {rules.map((r) => (
                  <div key={r.id} className="codex-rules__entry">
                    <strong>{r.name}</strong>
                    <span>{r.description || 'No text'}</span>
                  </div>
                ))}
              </div>
            )
          })}
        </CardTextAccordion>
        </>
      )}

      <h4 className="codex-rules__header">Stratagems</h4>
      <CardTextAccordion label="Show stratagems">
        {error && <p className="error">{error}</p>}
        <div className="codex-rules__filters" role="radiogroup" aria-label="Phase">
          {STRATAGEM_PHASES.map((p) => (
            <button
              key={p.phase}
              type="button"
              role="radio"
              aria-checked={phase === p.phase}
              className={`icon-button codex-rules__filter${phase === p.phase ? ' active' : ''}`}
              title={p.label}
              aria-label={p.label}
              onClick={() => setPhase(p.phase)}
            >
              <FontAwesomeIcon icon={p.icon} />
            </button>
          ))}
          <span className="hint">{shown.label}</span>
        </div>
        {groups.map((g) => (
          <div key={g.name} className="codex-rules__group">
            <h5>{g.name}</h5>
            {g.stratagems.length === 0 && <p className="hint">None in this phase</p>}
            {g.stratagems.map((s) => (
              <div key={s.id} className="codex-rules__entry">
                <span className="codex-rules__label">
                  <strong>
                    <span className={turnClass(s, phase)}>{s.name}</span>{' '}
                    <span className="hint">{s.cp}CP</span>
                  </strong>
                  <PhaseIcons phases={stratagemPhases(s)} />
                </span>
                <span>{s.description || 'No text'}</span>
              </div>
            ))}
          </div>
        ))}
      </CardTextAccordion>
    </div>
  )
}

export default CodexRules
