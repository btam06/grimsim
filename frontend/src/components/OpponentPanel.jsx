import { useEffect, useRef, useState } from 'react'
import { listOpponents, playAi, setGameAi } from '../api'
import Select from './Select'

// Playing against the app (see app/engine/opponents.py): which seat it plays
// and with what - a trained model, the scripted player or random play. While
// the game's waiting on that seat, its moves are made a few at a time (and
// the board updates between them), until it's the other seat's decision.
// The game's also checked every few seconds, for decisions that come up
// without the page reloading the game (e.g. an attack waiting on it).

const POLL_MS = 2500
const RECENT = 40

function OpponentPanel({ game, onGame, onError }) {
  const [options, setOptions] = useState([])
  const [paused, setPaused] = useState(false)
  const [thinking, setThinking] = useState(false)
  const [stuck, setStuck] = useState(null)
  const [recent, setRecent] = useState([])
  const busy = useRef(false)
  // (The latest, for the poll's timer.)
  const latest = useRef({ game, paused })
  latest.current = { game, paused }

  useEffect(() => {
    listOpponents()
      .then(setOptions)
      .catch((err) => onError(err.message))
  }, [])

  const step = async () => {
    const { game: g, paused: p } = latest.current
    if (busy.current || p || !g.ai_seat || g.status === 'finished') return
    busy.current = true
    try {
      const result = await playAi(g.id)
      setStuck(result.stuck)
      setThinking(result.waiting && !result.stuck)
      if (result.played.length) {
        setRecent((r) => [...result.played.reverse(), ...r].slice(0, RECENT))
        // (A new game: this runs again, for its next moves.)
        onGame(result.game)
      }
    } catch (err) {
      setThinking(false)
      onError(err.message)
    } finally {
      busy.current = false
    }
  }

  useEffect(() => {
    step()
  }, [game, paused])

  useEffect(() => {
    const timer = setInterval(step, POLL_MS)
    return () => clearInterval(timer)
  }, [])

  const choose = async (seat, policy) => {
    try {
      onGame(await setGameAi(game.id, seat, policy))
      setStuck(null)
    } catch (err) {
      onError(err.message)
    }
  }

  const name = (seat) => game.players.find((p) => p.seat === seat)?.user_name ?? `Seat ${seat}`
  const seatOptions = [
    { id: 'none', name: 'No one (people play both seats)' },
    ...game.players.map((p) => ({ id: p.seat, name: `${name(p.seat)} (seat ${p.seat})` })),
  ]
  const policy = game.ai_policy ?? options[0]?.id ?? 'scripted'
  const policyOptions = options.some((o) => o.id === policy)
    ? options
    : [...options, { id: policy, name: `${policy} (not found)`, disabled: true }]

  return (
    <fieldset className="form-section opponent-panel">
      <legend>Opponent</legend>
      <div className="inline-controls">
        <span>The app plays</span>
        <Select
          options={seatOptions}
          value={String(game.ai_seat ?? 'none')}
          onChange={(value) => choose(value === 'none' ? null : Number(value), policy)}
        />
        {game.ai_seat && (
          <>
            <span>with</span>
            <Select
              options={policyOptions}
              value={policy}
              onChange={(value) => choose(game.ai_seat, value)}
            />
            <label>
              <input type="checkbox" checked={paused} onChange={(e) => setPaused(e.target.checked)} />{' '}
              Pause
            </label>
          </>
        )}
      </div>
      {game.ai_seat && (
        <p className="hint">
          {paused
            ? `Paused: ${name(game.ai_seat)}'s decisions are left to you.`
            : stuck
              ? `${name(game.ai_seat)} is stuck: ${stuck}. Take the decision by hand, or pause.`
              : thinking
                ? `${name(game.ai_seat)} is playing…`
                : `${name(game.ai_seat)} plays whenever the game is waiting on them.`}
        </p>
      )}
      {recent.length > 0 && (
        <details>
          <summary>Opponent's recent moves</summary>
          <ol className="opponent-moves">
            {recent.map((move, i) => (
              <li key={i} className={move.ok ? '' : 'hint'}>
                <span className="hint">{move.state}:</span> {move.label}
                {move.result && <span className="hint"> → {move.result}</span>}
                {!move.ok && <span className="error"> (refused: {move.error})</span>}
              </li>
            ))}
          </ol>
        </details>
      )}
    </fieldset>
  )
}

export default OpponentPanel
