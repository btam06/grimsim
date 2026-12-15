import { useEffect, useRef, useState } from 'react'
import {
  createPrimaryMission,
  createSecondaryMission,
  deletePrimaryMission,
  deleteSecondaryMission,
  listDispositions,
  listPrimaryMissions,
  listSecondaryMissions,
} from '../api'
import Field from './Field'
import { DeleteButton, RemoveButton } from './IconButtons'
import Select from './Select'

const COMPLETES_ON = [
  { id: 'your_turn', name: 'Your turn' },
  { id: 'opponent_turn', name: "Opponent's turn" },
  { id: 'either', name: 'Either turn' },
]
const completesOnLabel = (value) => COMPLETES_ON.find((o) => o.id === value)?.name ?? value

const pointsLabel = (points) => (points === null ? 'not available' : `${points} VP`)

// A secondary mission's card in a modal: Escape, the close button or a click
// on the backdrop calls onClose.
function MissionDialog({ mission, onClose }) {
  const dialogRef = useRef(null)
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (mission && !dialog.open) dialog.showModal()
    if (!mission && dialog.open) dialog.close()
  }, [mission])

  return (
    <dialog
      ref={dialogRef}
      className="app-dialog mission-dialog"
      onClose={onClose}
      // (A click on the backdrop lands on the dialog itself.)
      onClick={(e) => e.target === dialogRef.current && onClose()}
    >
      {mission && (
        <>
          <div className="dialog-header">
            <h3>{mission.name}</h3>
            <RemoveButton label="Close" onClick={onClose} />
          </div>
          <div className="mission-box__meta">
            Completes on {completesOnLabel(mission.completes_on).toLowerCase()}
          </div>
          <div className="mission-box__points">
            <span>Tactical: {pointsLabel(mission.tactical_points)}</span>
            <span>Fixed: {pointsLabel(mission.fixed_points)}</span>
          </div>
          {mission.description ? (
            <p className="card-text">{mission.description}</p>
          ) : (
            <p className="hint">No card text.</p>
          )}
        </>
      )}
    </dialog>
  )
}

// editable: show the add form and delete buttons (Debug); without it the
// missions are read-only reference (Data).
function SecondaryMissions({ editable = false }) {
  const [missions, setMissions] = useState([])
  const [form, setForm] = useState({
    name: '',
    description: '',
    completes_on: 'your_turn',
    fixed_points: '',
    tactical_points: '',
  })
  const [error, setError] = useState(null)
  const [shown, setShown] = useState(null)

  const refresh = () =>
    listSecondaryMissions()
      .then(setMissions)
      .catch((err) => setError(err.message))

  useEffect(() => {
    refresh()
  }, [])

  const handleChange = (field) => (e) => setForm({ ...form, [field]: e.target.value })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await createSecondaryMission({
        name: form.name,
        description: form.description || null,
        completes_on: form.completes_on,
        fixed_points: form.fixed_points === '' ? null : Number(form.fixed_points),
        tactical_points: form.tactical_points === '' ? null : Number(form.tactical_points),
      })
      setForm({ ...form, name: '', description: '', fixed_points: '', tactical_points: '' })
      refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDelete = async (id) => {
    setError(null)
    try {
      await deleteSecondaryMission(id)
      refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>Secondary Missions</h2>
      {error && <p className="error">{error}</p>}
      {editable && (
        <form onSubmit={handleSubmit}>
          <Field label="Name">
            <input value={form.name} onChange={handleChange('name')} required />
          </Field>
          <Field label="Completes on">
            <Select
              options={COMPLETES_ON}
              value={form.completes_on}
              onChange={(completes_on) => setForm({ ...form, completes_on })}
            />
          </Field>
          <Field label="Fixed VP (blank if not usable as fixed)">
            <input
              type="number"
              min="0"
              value={form.fixed_points}
              onChange={handleChange('fixed_points')}
            />
          </Field>
          <Field label="Tactical VP (blank if not usable as tactical)">
            <input
              type="number"
              min="0"
              value={form.tactical_points}
              onChange={handleChange('tactical_points')}
            />
          </Field>
          <label className="field">
            Description (optional)
            <textarea value={form.description} onChange={handleChange('description')} rows={3} />
          </label>
          <button type="submit">Add Secondary Mission</button>
        </form>
      )}
      <div className="mission-boxes">
        {missions.map((m) => (
          <article key={m.id} className="mission-box">
            <button type="button" className="mission-box__open" onClick={() => setShown(m)}>
              <h3>{m.name}</h3>
              <span className="mission-box__meta">
                Completes on {completesOnLabel(m.completes_on).toLowerCase()}
              </span>
              <span className="mission-box__points">
                <span>Tactical: {pointsLabel(m.tactical_points)}</span>
                <span>Fixed: {pointsLabel(m.fixed_points)}</span>
              </span>
            </button>
            {editable && (
              <span className="mission-box__delete">
                <DeleteButton onClick={() => handleDelete(m.id)} />
              </span>
            )}
          </article>
        ))}
      </div>
      <MissionDialog mission={shown} onClose={() => setShown(null)} />
    </section>
  )
}

function PrimaryMissions({ editable = false }) {
  const [missions, setMissions] = useState([])
  const [dispositions, setDispositions] = useState([])
  const [form, setForm] = useState({
    name: '',
    description: '',
    player_disposition_id: '',
    opponent_disposition_id: '',
  })
  const [error, setError] = useState(null)
  // Shown missions: those for your disposition (if picked), and then your
  // opponent's (if picked too).
  const [filter, setFilter] = useState({ player: '', opponent: '' })

  const refresh = () =>
    listPrimaryMissions()
      .then(setMissions)
      .catch((err) => setError(err.message))

  useEffect(() => {
    refresh()
    listDispositions()
      .then(setDispositions)
      .catch((err) => setError(err.message))
  }, [])

  const dispositionName = (id) => dispositions.find((d) => d.id === id)?.name ?? `#${id}`

  const shown = missions
    .filter((m) => !filter.player || m.player_disposition_id === Number(filter.player))
    .filter((m) => !filter.opponent || m.opponent_disposition_id === Number(filter.opponent))
    .sort(
      (a, b) =>
        dispositionName(a.player_disposition_id).localeCompare(
          dispositionName(b.player_disposition_id)
        ) ||
        dispositionName(a.opponent_disposition_id).localeCompare(
          dispositionName(b.opponent_disposition_id)
        )
    )

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(null)
    if (!form.player_disposition_id || !form.opponent_disposition_id) {
      setError('Both dispositions are required')
      return
    }
    try {
      await createPrimaryMission({
        name: form.name,
        description: form.description || null,
        player_disposition_id: Number(form.player_disposition_id),
        opponent_disposition_id: Number(form.opponent_disposition_id),
      })
      setForm({ ...form, name: '', description: '' })
      refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDelete = async (id) => {
    setError(null)
    try {
      await deletePrimaryMission(id)
      refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>Primary Missions</h2>
      <p className="hint">
        A player's primary mission is the one for their disposition against their opponent's.
      </p>
      {error && <p className="error">{error}</p>}
      {editable && (
        <form onSubmit={handleSubmit}>
          <Field label="Name">
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
          </Field>
          <Field label="Your disposition">
            <Select
              options={dispositions}
              value={form.player_disposition_id}
              onChange={(player_disposition_id) => setForm({ ...form, player_disposition_id })}
              placeholder="Select disposition"
            />
          </Field>
          <Field label="Opponent's disposition">
            <Select
              options={dispositions}
              value={form.opponent_disposition_id}
              onChange={(opponent_disposition_id) => setForm({ ...form, opponent_disposition_id })}
              placeholder="Select disposition"
            />
          </Field>
          <label className="field">
            Description (optional)
            <textarea
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              rows={3}
            />
          </label>
          <button type="submit">Add Primary Mission</button>
        </form>
      )}
      <div className="mission-filters">
        <Field label="Your disposition">
          <Select
            options={dispositions}
            value={filter.player}
            // (Changing yours clears the opponent's pick.)
            onChange={(player) => setFilter({ player, opponent: '' })}
            placeholder="Any"
            isClearable
          />
        </Field>
        {filter.player && (
          <Field label="Opponent's disposition (optional)">
            <Select
              options={dispositions}
              value={filter.opponent}
              onChange={(opponent) => setFilter({ ...filter, opponent })}
              placeholder="Any"
              isClearable
            />
          </Field>
        )}
      </div>
      {shown.length === 0 && <p className="hint">No primary mission for those dispositions.</p>}
      <ul>
        {shown.map((m) => (
          <li key={m.id}>
            {m.name} — {dispositionName(m.player_disposition_id)} vs{' '}
            {dispositionName(m.opponent_disposition_id)}
            {editable && <DeleteButton onClick={() => handleDelete(m.id)} />}
            {m.description && <p className="hint card-text">{m.description}</p>}
          </li>
        ))}
      </ul>
    </section>
  )
}

export { PrimaryMissions, SecondaryMissions }
