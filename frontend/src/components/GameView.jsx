import { useCallback, useEffect, useRef, useState } from 'react'
import {
  achieveSecondary,
  advanceGame,
  bringIn,
  checkArrival,
  checkDisembark,
  disembark,
  embark,
  checkEmergency,
  emergencyDisembark,
  getEmergency,
  getTeleportHomers,
  getPhaseStart,
  applyPhaseStart,
  finishPhaseStart,
  getPhaseEnd,
  finishPhaseEnd,
  activateAbility,
  getPsychic,
  castPsychic,
  placeTeleportHomer,
  finishTeleportHomers,
  getDisembarkFormation,
  getEmbarked,
  checkCharge,
  checkConsolidation,
  checkDeployment,
  checkMove,
  checkScoutMove,
  checkShootScoot,
  checkReactiveMove,
  listReactiveMoves,
  makeReactiveMove,
  rollReactiveMove,
  shootScoot,
  finishScouts,
  getScouts,
  rollFirstTurn,
  scoutMove,
  checkPileIn,
  checkSurgeMove,
  listSurgeMoves,
  makeSurgeMove,
  startSurgeMove,
  consolidate,
  rollAdvance,
  rerollAdvance,
  declareFormations,
  deployUnit,
  discardSecondary,
  finishPilingIn,
  getDeployment,
  getDeploymentFormation,
  getGame,
  getCharge,
  getFight,
  getMovement,
  getPileIn,
  getBattleShock,
  getMissionState,
  getOverwatch,
  getReanimation,
  getResurrection,
  getTurnEndReserves,
  declareTurnEndReserves,
  declareResurrection,
  checkReanimation,
  placeReanimated,
  getReserves,
  getReservesFormation,
  getScoutFormation,
  getReach,
  getShooting,
  getShootingBubble,
  makeCharge,
  moveUnit,
  resetMove as resetMoveApi,
  pileIn as pileInUnit,
  rerollCharge,
  rollCharge,
  skipConsolidation,
  getGameTerrainLayout,
  listStratagemTargets,
  listUsableStratagems,
  scorePrimary,
  startGame,
  playGameStratagem,
} from '../api'
import { basesOverlap, freeSpot, slide } from '../collision'
import CardTextAccordion from './CardTextAccordion'
import ChargePanel from './ChargePanel'
import DeploymentPanel from './DeploymentPanel'
import AbilityActionsPanel from './AbilityActionsPanel'
import AgentDebugPanel from './AgentDebugPanel'
import OpponentPanel from './OpponentPanel'
import PreBattlePanel from './PreBattlePanel'
import ReactiveMovePanel from './ReactiveMovePanel'
import SurgePanel from './SurgePanel'
import ShootScootPanel from './ShootScootPanel'
import ShootingStartPanel from './ShootingStartPanel'
import FightPanel from './FightPanel'
import FormationsPanel from './FormationsPanel'
import Gameboard from './Gameboard'
import MovementPanel from './MovementPanel'
import PileInPanel from './PileInPanel'
import { BoardOverlayContext, useBoardOverlay } from '../boardOverlay'
import BattleShockPanel from './BattleShockPanel'
import CommandPanel from './CommandPanel'
import MissionPanel from './MissionPanel'
import ReanimationPanel from './ReanimationPanel'
import ResurrectionPanel from './ResurrectionPanel'
import ReservesPanel from './ReservesPanel'
import EmbarkedPanel from './EmbarkedPanel'
import EmergencyPanel from './EmergencyPanel'
import TeleportHomerPanel from './TeleportHomerPanel'
import PhaseStepPanel from './PhaseStepPanel'
import PsychicPanel from './PsychicPanel'
import RoundStartPanel from './RoundStartPanel'
import ScoringPanel from './ScoringPanel'
import ShootingPanel from './ShootingPanel'
import TurnRecord from './TurnRecord'
import ScoreHistory from './ScoreHistory'
import Select from './Select'
import { MiracleDicePool } from './MiracleDice'
import MiracleDicePanel from './MiracleDicePanel'
import HagiomnifexPanel from './HagiomnifexPanel'
import JudgedPanel from './JudgedPanel'
import QuarryPanel from './QuarryPanel'
import AbilitiesPanel from './AbilitiesPanel'
import RelicsPanel from './RelicsPanel'
import AttackDecisionPanel from './AttackDecisionPanel'
import { PHASES } from './StratagemsPanel'

const BATTLE_ROUNDS = 5
const phaseName = (id) => PHASES.find((p) => p.id === id)?.name ?? id
const completesOnLabel = (value) =>
  ({ your_turn: 'your turn', opponent_turn: "opponent's turn", either: 'either turn' })[value] ??
  value

// Picks the target Secondary Mission for a stratagem like New Orders (discard
// it and draw a new one), in a native <dialog> modal.
function ReplaceSecondaryDialog({ dialogRef, stratagem, cards, onConfirm }) {
  const [cardId, setCardId] = useState(null)

  const close = () => {
    setCardId(null)
    dialogRef.current?.close()
  }

  return (
    <dialog ref={dialogRef} className="app-dialog" onClose={() => setCardId(null)}>
      <form
        method="dialog"
        onSubmit={(e) => {
          e.preventDefault()
          if (cardId === null) return
          onConfirm(cardId)
          close()
        }}
      >
        <h3>{stratagem?.name}</h3>
        <p>Choose a Secondary Mission to discard. You'll draw one new card in its place.</p>
        <div className="radio-group">
          {cards.map((card) => (
            <label key={card.id} className="radio-option">
              <input
                type="radio"
                name="replace-secondary"
                checked={cardId === card.id}
                onChange={() => setCardId(card.id)}
              />
              {card.name} ({card.points} VP)
            </label>
          ))}
        </div>
        <div className="inline-controls">
          <button type="submit" disabled={cardId === null}>
            Discard and draw
          </button>
          <button type="button" onClick={close}>
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  )
}

// Stratagem game actions used on one of the player's units (see
// app/models/stratagem.py UNIT_TARGET_ACTIONS) - some also on an objective or
// a transport, picked from the unit's choices (CHOICE_TARGET_ACTIONS).
const UNIT_TARGET_ACTIONS = [
  'strategic_reserves',
  'duty_in_death',
  // (e.g. Repolarised Augurs: -3" detection range this turn.)
  'detection_change',
  'secure_on_destruction',
  'longer_consolidation',
  'extra_selected_objective',
  'reactive_embark',
  // The core stratagems' (see app/services/in_game/core_stratagems.py).
  'explosives',
  'crushing_impact',
  'smokescreen',
  'epic_challenge',
  'counteroffensive',
  'heroic_intervention',
  'command_reroll',
  // Adepta Sororitas (see app/seeds/factions/adepta_sororitas/miracle_rules.py).
  'divine_intervention',
]
const CHOICE_LABELS = {
  secure_on_destruction: 'objective',
  extra_selected_objective: 'objective',
  reactive_embark: 'transport',
  explosives: 'enemy unit',
  crushing_impact: 'enemy unit',
  epic_challenge: 'CHARACTER model',
  heroic_intervention: 'mode',
  command_reroll: 'roll',
  divine_intervention: 'Miracle dice to discard',
}

function PlayerCard({ game, player, onAction }) {
  const [usable, setUsable] = useState([])
  const [stratagemId, setStratagemId] = useState('')
  // For a stratagem used on one of the player's units: the units it can
  // target now, and the one picked.
  const [targets, setTargets] = useState([])
  const [targetUnitId, setTargetUnitId] = useState('')
  // And for one that also targets an objective or a transport, which.
  const [targetChoiceId, setTargetChoiceId] = useState('')
  const replaceDialog = useRef(null)
  const [primaryPoints, setPrimaryPoints] = useState('')
  // VP to score per secondary card; starts at the card's base VP.
  const [achievePoints, setAchievePoints] = useState({})
  const inProgress = game.status === 'in_progress'
  const isTurn = game.turn_seat === player.seat

  useEffect(() => {
    setStratagemId('')
    if (!inProgress) {
      setUsable([])
      return
    }
    listUsableStratagems(game.id, player.seat)
      .then(setUsable)
      .catch(() => setUsable([]))
    // Re-check whenever the game state changes (phase, turn, CP...).
  }, [game, player.seat, inProgress])

  const active = player.secondaries.filter((c) => c.status === 'active')
  const done = player.secondaries.filter((c) => c.status !== 'active')
  const selectedStratagem = usable.find((s) => String(s.id) === String(stratagemId))
  const targetsUnit = UNIT_TARGET_ACTIONS.includes(selectedStratagem?.game_action)
  // Any other stratagem (bar replacing a secondary) can be given the unit it
  // targets: then it's one stratagem per unit per phase, and it costs what it
  // does on that unit (e.g. Shock Charge: Crushing Impact for 0CP).
  const canTargetUnit =
    Boolean(selectedStratagem) && selectedStratagem.game_action !== 'replace_secondary'
  const choiceLabel = CHOICE_LABELS[selectedStratagem?.game_action]
  const choices = targets.find((t) => String(t.unit_id) === String(targetUnitId))?.choices ?? []
  useBoardOverlay(`stratagem-${player.seat}`, {
    unitIds: [
      ...(canTargetUnit && targetUnitId ? [Number(targetUnitId)] : []),
      ...(choiceLabel === 'transport' && targetChoiceId ? [Number(targetChoiceId)] : []),
    ],
  })

  useEffect(() => {
    setTargetUnitId('')
    if (!canTargetUnit) {
      setTargets([])
      return
    }
    listStratagemTargets(game.id, stratagemId, player.seat)
      .then(setTargets)
      .catch(() => setTargets([]))
  }, [game, player.seat, stratagemId, canTargetUnit])

  const spendStratagem = (targetSecondaryId = null) =>
    onAction(() =>
      playGameStratagem(game.id, {
        seat: player.seat,
        stratagem_id: Number(stratagemId),
        target_secondary_id: targetSecondaryId,
        target_unit_id: canTargetUnit && targetUnitId ? Number(targetUnitId) : null,
        target_choice_id: choiceLabel && targetChoiceId ? Number(targetChoiceId) : null,
      })
    )

  return (
    <div className={`player-card${isTurn ? ' player-card--turn' : ''}`}>
      <h3>
        {player.user_name}
        {isTurn && <span className="hint"> — their turn</span>}
      </h3>
      <p className="hint">
        {player.list_name} · {game.attacker_seat === player.seat ? 'Attacker' : 'Defender'}
        {game.first_seat === player.seat ? ' · goes first' : ''} ·{' '}
        {player.secondary_mode === 'fixed' ? 'Fixed' : 'Tactical'} secondaries
      </p>
      <p className="game-totals">
        <strong>{player.cp}</strong> CP
        {game.status === 'in_progress' && player.cp_room === 0 && (
          <span className="hint" title="Besides the 1CP each Command phase, a player can gain at most 1CP a battle round">
            {' '}(no more CP this round)
          </span>
        )}{' '}
        · <strong>{player.vp}</strong> VP
        {player.acts_of_faith && (
          <>
            {' · '}
            <MiracleDicePool player={player} />
          </>
        )}
      </p>

      <h4>Primary</h4>
      <p>
        {player.primary_mission_name ?? 'No primary mission for these dispositions'}
        {player.disposition_name && <span className="hint"> ({player.disposition_name})</span>}
      </p>
      {player.primary_mission_description && (
        <p className="hint card-text">{player.primary_mission_description}</p>
      )}
      {player.primary_automatic && (
        <p className="hint">
          Scored automatically.
          {player.primary_manual && ` By hand: ${player.primary_manual}.`}
        </p>
      )}
      {inProgress && (!player.primary_automatic || player.primary_manual) && (
        <div className="inline-controls">
          <input
            type="number"
            min="0"
            value={primaryPoints}
            onChange={(e) => setPrimaryPoints(e.target.value)}
            placeholder="VP"
            aria-label="Primary VP"
          />
          <button
            type="button"
            disabled={primaryPoints === ''}
            onClick={async () => {
              await onAction(() =>
                scorePrimary(game.id, { seat: player.seat, points: Number(primaryPoints) })
              )
              setPrimaryPoints('')
            }}
          >
            Add primary VP
          </button>
        </div>
      )}

      <h4>Secondaries</h4>
      {active.length === 0 && <p className="hint">None active.</p>}
      <ul>
        {active.map((card) => (
          <li key={card.id}>
            <strong>{card.name}</strong> — {card.points} VP, completes on{' '}
            {completesOnLabel(card.completes_on)}
            {card.fixed && ' (fixed)'}
            <CardTextAccordion text={card.description} />
            {card.automatic && (
              <p className="hint">
                {card.fixed
                  ? 'Scored automatically.'
                  : "Offered to claim (or hold) whenever it's completed."}
              </p>
            )}
            {card.manual && <p className="hint">Scored by hand: {card.manual}.</p>}
            {inProgress && !card.automatic && (
              <div className="inline-controls">
                <input
                  type="number"
                  min="0"
                  value={achievePoints[card.id] ?? card.points}
                  onChange={(e) => setAchievePoints({ ...achievePoints, [card.id]: e.target.value })}
                  aria-label={`VP for ${card.name}`}
                />
                <button
                  type="button"
                  onClick={() =>
                    onAction(() =>
                      achieveSecondary(game.id, card.id, Number(achievePoints[card.id] ?? card.points))
                    )
                  }
                >
                  Achieved
                </button>
                {!card.fixed && (
                  <button
                    type="button"
                    title="At the end of your turn: +1 CP"
                    onClick={() => onAction(() => discardSecondary(game.id, card.id))}
                  >
                    Discard (+1 CP)
                  </button>
                )}
              </div>
            )}
            {inProgress && card.automatic && !card.fixed && (
              <div className="inline-controls">
                <button
                  type="button"
                  title="At the end of your turn: +1 CP"
                  onClick={() => onAction(() => discardSecondary(game.id, card.id))}
                >
                  Discard (+1 CP)
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {done.length > 0 && (
        <p className="hint">
          Done: {done.map((c) => `${c.name} (${c.status})`).join(', ')}
        </p>
      )}

      <h4>Stratagems</h4>
      {inProgress ? (
        <div className="inline-controls">
          <Select
            options={usable.map((s) => ({ id: s.id, name: `${s.name} (${s.cp} CP)` }))}
            value={stratagemId}
            onChange={setStratagemId}
            placeholder={usable.length ? 'Select stratagem' : 'None usable now'}
          />
          {canTargetUnit && (
            <Select
              options={targets.map((t) => ({
                id: t.unit_id,
                name: t.cp !== selectedStratagem.cp ? `${t.name} (${t.cp} CP)` : t.name,
              }))}
              value={targetUnitId}
              onChange={(value) => {
                setTargetUnitId(value)
                setTargetChoiceId('')
              }}
              placeholder={
                targetsUnit
                  ? targets.length
                    ? 'Select unit'
                    : 'No unit it can target'
                  : 'Target unit (optional)'
              }
            />
          )}
          {choiceLabel && targetUnitId && (
            <Select
              options={choices}
              value={targetChoiceId}
              onChange={setTargetChoiceId}
              placeholder={`Select ${choiceLabel}`}
            />
          )}
          <button
            type="button"
            disabled={
              !stratagemId ||
              (targetsUnit && !targetUnitId) ||
              (choiceLabel && choices.length > 1 && !targetChoiceId)
            }
            onClick={() => {
              // Stratagems that replace a secondary need their target picked first.
              if (selectedStratagem?.game_action === 'replace_secondary') {
                replaceDialog.current.showModal()
              } else {
                spendStratagem()
              }
            }}
          >
            Use
          </button>
          <ReplaceSecondaryDialog
            dialogRef={replaceDialog}
            stratagem={selectedStratagem}
            cards={active.filter((c) => !c.fixed)}
            onConfirm={spendStratagem}
          />
        </div>
      ) : (
        <p className="hint">Available once the game starts.</p>
      )}
      {player.stratagem_uses.length > 0 && (
        <ul>
          {player.stratagem_uses.map((u) => (
            <li key={u.id} className="hint">
              {u.name} — round {u.battle_round}, {phaseName(u.phase).toLowerCase()} phase, {u.cp}{' '}
              CP{u.outcome ? ` · ${u.outcome}` : ''}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// The unit being placed (set up, moved or charging): its models' positions
// (by unit model id), the backend's check of them, and - when moving - the
// kind of move ('charge' for a charge, with how far each model can go, its
// `allowance`, and the target; 'pile_in' likewise, with the models that
// can't move, `locked`).
const NO_DRAFT = { unitId: null, positions: null, check: null, kind: null }
// The kinds of move made in the movement phase.
const MOVE_KINDS = ['normal', 'advance', 'fall_back']

// The models on the board: every deployed one, and the unit being placed
// (draft - draggable, marked where the backend's check found a problem). A
// moving unit's models also leave a ghost where they started. `focus` marks
// a shooting unit and its target.
function boardPieces(game, deployment, draft, focus = {}, highlighted = new Set()) {
  if (!deployment) return []
  const problems = new Set((draft.check?.models ?? []).map((m) => m.unit_model_id))
  const pieces = []
  for (const unit of deployment.units) {
    const side = unit.seat === game.attacker_seat ? 'attacker' : 'defender'
    const isDraft = unit.unit_id === draft.unitId && draft.positions !== null
    const locked = new Set(draft.locked ?? [])
    for (const model of unit.models) {
      // A draft can be just some of the unit's models (e.g. reanimated ones):
      // the rest stay where they are.
      const draftPosition = isDraft ? draft.positions[model.unit_model_id] : undefined
      const position = draftPosition ?? model.position
      if (!position) continue
      // Where it started: the start of the phase, when moving (`starts`).
      const start = (isDraft && draft.starts?.[model.unit_model_id]) || model.position
      if (isDraft && draft.kind && start && (start.x !== position.x || start.y !== position.y)) {
        pieces.push({
          id: `ghost-${model.unit_model_id}`,
          x: start.x,
          y: start.y,
          rotation: start.rotation,
          rx: model.width / 2,
          ry: model.height / 2,
          box: model.box,
          side,
          ghost: true,
          title: `${model.name} started here`,
        })
      }
      pieces.push({
        id: model.unit_model_id,
        unitId: unit.unit_id,
        x: position.x,
        y: position.y,
        rotation: position.rotation,
        rx: model.width / 2,
        ry: model.height / 2,
        box: model.box,
        side,
        draft: draftPosition !== undefined && !locked.has(model.unit_model_id),
        invalid: isDraft && problems.has(model.unit_model_id),
        shooter: unit.unit_id === focus.unitId,
        highlight: highlighted.has(unit.unit_id),
        shocked: unit.battle_shocked,
        target: unit.unit_id === focus.targetId || Boolean(focus.targetIds?.includes(unit.unit_id)),
        title:
          `${unit.name}: ${model.name} (${model.base_size ?? 'no base size'})` +
          (model.wounds_remaining < model.wounds
            ? ` - ${model.wounds_remaining} of ${model.wounds} wounds left`
            : '') +
          (unit.battle_shocked ? ' - Battle-shocked' : ''),
      })
    }
  }
  return pieces
}

// Who controls each objective (see the deployment's `objectives`), by the
// terrain areas it is: the controller's side (none in a tie) and each
// player's OC there, for the board to shade and show.
// Who controls each objective - as determined at the end of the last phase
// or turn (14.02) - and, if it differs, who would if it were determined now
// (`live`: drawn as a dashed outline).
function objectiveControl(game, deployment) {
  const found = {}
  const sideOf = (seat) =>
    seat == null ? null : seat === game.attacker_seat ? 'attacker' : 'defender'
  for (const objective of deployment?.objectives ?? []) {
    const side = sideOf(objective.controller)
    const liveSeat = objective.live_controller ?? null
    const oc = game.players
      .map((p) => `${p.user_name} OC ${objective.oc[p.seat] ?? 0}`)
      .join(' · ')
    const holder = game.players.find((p) => p.seat === objective.controller)
    // Secured (e.g. Raise the Banner): theirs until outscored at a phase's end.
    const secured = objective.secured_by != null ? ', secured' : ''
    const changing = liveSeat !== (objective.controller ?? null)
    const liveHolder = game.players.find((p) => p.seat === liveSeat)
    const preview = changing
      ? ` - at the end of the phase: ${liveHolder ? liveHolder.user_name : 'no one'}`
      : ''
    const title = `${holder ? `Controlled by ${holder.user_name}${secured}` : 'Not controlled'} (${oc})${preview}`
    const live = changing ? (sideOf(liveSeat) ?? 'none') : null
    for (const id of objective.area_ids) found[id] = { side, title, live }
  }
  return found
}

// Where destroyed transports with units still to emergency disembark were:
// each model's base, and 3" round it.
function wreckRings(emergency) {
  const seen = new Set()
  return (emergency?.units ?? []).flatMap((unit) =>
    unit.wreck
      .map((w, i) => ({
        id: `wreck-${unit.transport_unit_id}-${i}`,
        x: w.x,
        y: w.y,
        rotation: w.rotation,
        rx: w.rx,
        ry: w.ry,
        range: 3,
        name: `${unit.transport_name} (destroyed)`,
        colour: 2,
      }))
      .filter((ring) => !seen.has(ring.id) && seen.add(ring.id))
  )
}

// How far the auras of the unit being moved (or placed) reach from its
// models where they are now (see the deployment's `auras`): one colour per
// aura name.
function auraCircles(deployment, draft) {
  if (!deployment || draft.positions === null || draft.unitId === null) return []
  const unit = deployment.units.find((u) => u.unit_id === draft.unitId)
  if (!unit?.auras?.length) return []
  const names = [...new Set(unit.auras.map((a) => a.name))]
  return unit.auras.flatMap((aura) => {
    const model = unit.models.find((m) => m.unit_model_id === aura.unit_model_id)
    const position = draft.positions[aura.unit_model_id] ?? model?.position
    if (!model || !position) return []
    return [
      {
        id: `${aura.unit_model_id}-${aura.name}`,
        x: position.x,
        y: position.y,
        rotation: position.rotation,
        rx: model.width / 2,
        ry: model.height / 2,
        range: aura.range,
        name: aura.name,
        colour: names.indexOf(aura.name) % 3,
      },
    ]
  })
}

// Ranges panels want drawn round models (see boardOverlay.js - e.g. Rod of
// the War Forge's 6" while it's being selected), drawn like auras.
function overlayRanges(deployment, overlays) {
  if (!deployment) return []
  const models = new Map(
    deployment.units.flatMap((u) => u.models.map((m) => [m.unit_model_id, m]))
  )
  return Object.values(overlays).flatMap((o) =>
    (o?.ranges ?? []).flatMap((r) => {
      const model = models.get(r.unitModelId)
      if (!model?.position) return []
      return [
        {
          id: `range-${r.unitModelId}-${r.name}`,
          x: model.position.x,
          y: model.position.y,
          rotation: model.position.rotation,
          rx: model.width / 2,
          ry: model.height / 2,
          range: r.range,
          name: r.name,
          colour: 1,
        },
      ]
    })
  )
}

// How far each model of the moving unit can go: a ring around where it
// started, as far as its centre can move (M, plus its Advance roll if it's
// Advancing) - and where it is now, tethered to its start.
function moveRings(deployment, movement, draft) {
  if (!deployment || !draft.kind || draft.positions === null) return []
  const unit = deployment.units.find((u) => u.unit_id === draft.unitId)
  if (!unit) return []
  // A charge or pile-in: every model the same (none for one that can't
  // move). A move: its M, plus its Advance roll if it's Advancing.
  const locked = new Set(draft.locked ?? [])
  let allowance = (id) => (locked.has(id) ? 0 : draft.allowance)
  const fixedReach = ['charge', 'pile_in', 'consolidate', 'scout', 'scoot', 'react', 'surge']
  // (A unit set up from Strategic Reserves for a Scouts move: no ring.)
  if (fixedReach.includes(draft.kind) && draft.allowance == null) return []
  if (!fixedReach.includes(draft.kind)) {
    const moving = movement?.units.find((u) => u.unit_id === draft.unitId)
    if (!moving) return []
    const extra = draft.kind === 'advance' ? (moving.advance_roll ?? 0) : 0
    const characteristic = Object.fromEntries(
      moving.models.map((m) => [m.unit_model_id, m.movement])
    )
    allowance = (id) => (characteristic[id] ?? 0) + extra
  }
  return unit.models
    .filter((m) => m.position)
    .map((m) => ({
      id: m.unit_model_id,
      x: (draft.starts?.[m.unit_model_id] ?? m.position).x,
      y: (draft.starts?.[m.unit_model_id] ?? m.position).y,
      r: allowance(m.unit_model_id),
      to: draft.positions[m.unit_model_id] ?? m.position,
      path: wayRound(draft, m.unit_model_id),
    }))
    .filter((ring) => ring.r > 0)
}

// The way a model went round walls, per the latest check - if it ends where
// the model is now (not mid-drag since).
function wayRound(draft, id) {
  const path = draft.check?.paths?.find((p) => p.unit_model_id === id)?.points
  const at = draft.positions?.[id]
  if (!path || !at) return null
  const last = path[path.length - 1]
  return Math.abs(last.x - at.x) < 1e-3 && Math.abs(last.y - at.y) < 1e-3 ? path : null
}

// Where the moving unit's bases can reach: round each model's start, its
// ring plus its base - drawn together as one bubble.
// `reach` is the backend's areas each model can get to round walls (see POST
// /games/{id}/reach), for these rings - until it comes, plain circles.
function moveBubble(deployment, movement, draft, reach = null) {
  const rings = moveRings(deployment, movement, draft)
  if (rings.length === 0) return null
  if (reach && reach.key === reachKey(draft.unitId, rings)) {
    return {
      kind: 'move',
      regions: reach.models.flatMap((m) =>
        m.regions.map((points) => ({ points, inflate: m.clearance }))
      ),
    }
  }
  const unit = deployment.units.find((u) => u.unit_id === draft.unitId)
  const size = Object.fromEntries(
    unit.models.map((m) => [m.unit_model_id, Math.max(m.width, m.height) / 2])
  )
  return {
    kind: 'move',
    circles: rings.map((r) => ({ id: r.id, x: r.x, y: r.y, r: r.r + (size[r.id] ?? 0) })),
  }
}

// What a reach is for: the unit, and each model's start and distance.
function reachKey(unitId, rings) {
  return JSON.stringify([unitId, rings.map((r) => [r.id, r.x, r.y, r.r])])
}

// A point pulled back onto a ring if it's outside it.
function tethered(ring, x, y) {
  const dx = x - ring.x
  const dy = y - ring.y
  const distance = Math.hypot(dx, dy)
  if (distance <= ring.r) return { x, y }
  return { x: ring.x + (dx * ring.r) / distance, y: ring.y + (dy * ring.r) / distance }
}

function GameView({ gameId, onBack }) {
  const [game, setGame] = useState(null)
  // What panels want shown on the board: units being selected for something,
  // and ranges round models (see boardOverlay.js).
  const [overlays, setOverlays] = useState({})
  const setOverlay = useCallback((key, value) => {
    setOverlays((current) => {
      if (value === null) {
        if (!(key in current)) return current
        const rest = { ...current }
        delete rest[key]
        return rest
      }
      return { ...current, [key]: value }
    })
  }, [])
  const highlighted = new Set(Object.values(overlays).flatMap((o) => o?.unitIds ?? []))
  const [layout, setLayout] = useState(null)
  const [error, setError] = useState(null)
  // Both armies' units and where they're deployed; and the unit being set up:
  // its models' positions (by unit model id, once set down) and the
  // backend's check of them.
  const [deployment, setDeployment] = useState(null)
  const [draft, setDraft] = useState(NO_DRAFT)
  const [checking, setChecking] = useState(false)
  const draftRef = useRef(draft)
  draftRef.current = draft
  const checkSeq = useRef(0)
  // runCheck, for effects declared before it.
  const runCheckRef = useRef(null)
  // In the movement phase, the units the player whose turn it is can move.
  const [movement, setMovement] = useState(null)
  const moving = game?.status === 'in_progress' && game?.phase === 'movement'

  useEffect(() => {
    if (!game || !moving) {
      setMovement(null)
      return
    }
    let cancelled = false
    getMovement(game.id)
      .then((m) => !cancelled && setMovement(m))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, moving])

  // Missions' operation markers, marked units, and the choices they're
  // waiting for (see GET /games/{id}/mission).
  const [mission, setMission] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setMission(null)
      return
    }
    let cancelled = false
    getMissionState(game.id)
      .then((m) => !cancelled && setMission(m))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, deployment])

  // Battle-shock: tests to take, and Battle-shocked units (see GET
  // /games/{id}/battle-shock).
  const [battleShock, setBattleShock] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setBattleShock(null)
      return
    }
    let cancelled = false
    getBattleShock(game.id)
      .then((b) => !cancelled && setBattleShock(b))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])

  // In the command phase: Reanimation Protocols at its end, and any returned
  // models to set up (see GET /games/{id}/reanimation).
  const commandPhase = game?.status === 'in_progress' && game?.phase === 'command'
  const [reanimation, setReanimation] = useState(null)
  useEffect(() => {
    // (Returned models can also be set up at the end of any phase - a
    // Resurrection Orb's.)
    if (!game || game.status !== 'in_progress') {
      setReanimation(null)
      return
    }
    let cancelled = false
    getReanimation(game.id)
      .then((r) => !cancelled && setReanimation(r))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  // Resurrection Orbs, declared for the end of the phase (see GET /games/{id}/resurrection).
  const [resurrection, setResurrection] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setResurrection(null)
      return
    }
    let cancelled = false
    getResurrection(game.id)
      .then((r) => !cancelled && setResurrection(r))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])

  // Units going into Strategic Reserves at the end of the turn (e.g.
  // Tunnelling Horrors - see GET /games/{id}/turn-end-reserves).
  const [turnEndReserves, setTurnEndReserves] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setTurnEndReserves(null)
      return
    }
    let cancelled = false
    getTurnEndReserves(game.id)
      .then((r) => !cancelled && setTurnEndReserves(r))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])

  // Teleport Homer tokens: set up at the start of the battle, and those on
  // the battlefield (see GET /games/{id}/teleport-homers). `homerPlacing` is
  // the unit whose token the next board click sets up.
  // At the start of the first battle round: whose turn it is to make Scouts
  // moves, and their units that can.
  const [scouts, setScouts] = useState(null)
  // Pre-battle (24.31): once the first turn's decided, before the first
  // battle round.
  const scouting = game?.status === 'deployment' && game?.deployment_step === 'pre_battle'
  useEffect(() => {
    if (!game || !scouting) {
      setScouts(null)
      return
    }
    let cancelled = false
    getScouts(game.id)
      .then((s) => !cancelled && setScouts(s))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, scouting])

  // In the movement phase: the reactive moves the other player can make (e.g.
  // Tactica Obliqua).
  // Surge moves waiting to be made this phase (see SurgePanel).
  const [surges, setSurges] = useState([])
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setSurges([])
      return
    }
    let cancelled = false
    listSurgeMoves(game.id)
      .then((m) => !cancelled && setSurges(m))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  const [reactiveMoves, setReactiveMoves] = useState([])
  const inMovement = game?.status === 'in_progress' && game?.phase === 'movement'
  useEffect(() => {
    if (!game || !inMovement) {
      setReactiveMoves([])
      return
    }
    let cancelled = false
    listReactiveMoves(game.id)
      .then((m) => !cancelled && setReactiveMoves(m))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, inMovement])

  // Abilities for the start of an opponent's phase (see GET /games/{id}/phase-start).
  const [phaseStart, setPhaseStart] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setPhaseStart(null)
      return
    }
    let cancelled = false
    getPhaseStart(game.id)
      .then((p) => !cancelled && setPhaseStart(p))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  // ... and the end step of the phase (see GET /games/{id}/phase-end).
  const [phaseEnd, setPhaseEnd] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setPhaseEnd(null)
      return
    }
    let cancelled = false
    getPhaseEnd(game.id)
      .then((p) => !cancelled && setPhaseEnd(p))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  const activateInStep = (a, payload) =>
    act(async () => {
      await activateAbility(game.id, { unit_id: a.unit_id, ability: a.ability, ...payload })
      return getGame(game.id)
    })
  const [homers, setHomers] = useState(null)
  const [homerPlacing, setHomerPlacing] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setHomers(null)
      return
    }
    let cancelled = false
    getTeleportHomers(game.id)
      .then((h) => !cancelled && setHomers(h))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  // PSYKER units and their psychic abilities (see GET /games/{id}/psychic).
  const [psychic, setPsychic] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setPsychic(null)
      return
    }
    let cancelled = false
    getPsychic(game.id)
      .then((p) => !cancelled && setPsychic(p))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])
  // Using a unit's Teleport Homer with Rapid Ingress (see ReservesPanel).
  const homerRef = useRef(false)

  // Units emergency disembarking from destroyed transports, and the rolls
  // after (see GET /games/{id}/emergency) - at any point in the battle.
  const [emergency, setEmergency] = useState(null)
  useEffect(() => {
    if (!game || game.status !== 'in_progress') {
      setEmergency(null)
      return
    }
    let cancelled = false
    getEmergency(game.id)
      .then((e) => !cancelled && setEmergency(e))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])

  // In the movement phase: who can bring units in from Reserves, and which
  // (see GET /games/{id}/reserves).
  const [reserves, setReserves] = useState(null)
  useEffect(() => {
    if (!game || !moving) {
      setReserves(null)
      return
    }
    let cancelled = false
    getReserves(game.id)
      .then((r) => !cancelled && setReserves(r))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, moving])
  // The end of the movement phase: only the opponent's Rapid Ingress and
  // Fire Overwatch now.
  const endOfMovement = moving && reserves?.step === 'rapid_ingress'

  // In the movement phase: units that can disembark from their transports
  // (see GET /games/{id}/embarked).
  const [embarked, setEmbarked] = useState(null)
  useEffect(() => {
    if (!game || !moving) {
      setEmbarked(null)
      return
    }
    let cancelled = false
    getEmbarked(game.id)
      .then((e) => !cancelled && setEmbarked(e))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, moving])

  // In the shooting phase, the player whose turn it is's units; and the one
  // shooting and its target, marked on the board.
  const [shooting, setShooting] = useState(null)
  const [shootingFocus, setShootingFocus] = useState({ unitId: null, targetId: null })
  const [shots, setShots] = useState(0)
  const shootingPhase = game?.status === 'in_progress' && game?.phase === 'shooting'

  // At the end of the movement phase: whether the opponent can Fire
  // Overwatch, and with what (see GET /games/{id}/overwatch).
  const [overwatch, setOverwatch] = useState(null)
  useEffect(() => {
    if (!game || !endOfMovement) {
      setOverwatch(null)
      return
    }
    let cancelled = false
    getOverwatch(game.id)
      .then((o) => !cancelled && setOverwatch(o.seat === null ? null : o))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, endOfMovement, shots])
  // Picking a unit to fire and its target, as when shooting.
  const overwatching = overwatch !== null

  useEffect(() => {
    if (!game || !shootingPhase) {
      setShooting(null)
      return
    }
    let cancelled = false
    getShooting(game.id)
      .then((s) => !cancelled && setShooting(s))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, shootingPhase, shots])

  // Where the selected shooting unit's guns reach (see GET
  // /games/{id}/shooting/bubble).
  const [sightBubble, setSightBubble] = useState(null)
  const shootingUnit = (overwatching ? overwatch : shooting)?.units.find(
    (u) => u.unit_id === shootingFocus.unitId
  )
  const bubbleUnitId =
    (shootingPhase || overwatching) && shootingUnit?.can_shoot ? shootingUnit.unit_id : null
  useEffect(() => {
    setSightBubble(null)
    if (bubbleUnitId === null) return
    let cancelled = false
    getShootingBubble(game.id, bubbleUnitId)
      .then((b) => !cancelled && setSightBubble(b))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game?.id, bubbleUnitId])

  // In the charge phase, the player whose turn it is's units and their
  // charges.
  const [charge, setCharge] = useState(null)
  const chargePhase = game?.status === 'in_progress' && game?.phase === 'charge'
  useEffect(() => {
    if (!game || !chargePhase) {
      setCharge(null)
      return
    }
    let cancelled = false
    getCharge(game.id)
      .then((c) => !cancelled && setCharge(c))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, chargePhase])

  // In the fight phase: whose turn it is to pile in, and their units; then
  // who picks the next unit to fight, and every unit's standing.
  const [pileIn, setPileIn] = useState(null)
  const [fightState, setFightState] = useState(null)
  const [fights, setFights] = useState(0)
  const fightPhase = game?.status === 'in_progress' && game?.phase === 'fight'
  useEffect(() => {
    if (!game || !fightPhase) {
      setPileIn(null)
      setFightState(null)
      return
    }
    let cancelled = false
    Promise.all([getPileIn(game.id), getFight(game.id)])
      .then(([p, f]) => {
        if (cancelled) return
        setPileIn(p)
        setFightState(f)
      })
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game, fightPhase, fights])
  const fighting = fightPhase && fightState !== null && fightState.step !== 'pile_in'

  // In the Consolidate step, the unit consolidating: the one its player
  // picked of those that can, or the first - its models draggable from where
  // they are now.
  const [consolidationPick, setConsolidationPick] = useState(null)
  const consolidations = fightState?.consolidations ?? []
  const consolidatingId =
    consolidations.find((c) => c.unit_id === consolidationPick)?.unit_id ??
    consolidations[0]?.unit_id ??
    null
  // Which consolidation that is (the unit, and how many are left to do) -
  // and the last one finished, so it isn't started again while the fight
  // state catches up.
  const consolidationKey =
    consolidatingId === null ? null : `${consolidatingId}-${consolidations.length}`
  const finishedConsolidation = useRef(null)
  useEffect(() => {
    if (consolidationKey === null || !deployment) {
      setDraft((d) => (d.kind === 'consolidate' ? NO_DRAFT : d))
      return
    }
    if (consolidationKey === finishedConsolidation.current) return
    const unit = deployment.units.find((u) => u.unit_id === consolidatingId)
    const positions = Object.fromEntries(
      (unit?.models ?? [])
        .filter((m) => m.position)
        .map((m) => [
          m.unit_model_id,
          { x: m.position.x, y: m.position.y, rotation: m.position.rotation },
        ])
    )
    checkSeq.current++
    setDraft({ unitId: consolidatingId, positions, check: null, kind: 'consolidate', allowance: 3 })
    runCheckRef.current?.(consolidatingId, positions, 'consolidate')
  }, [consolidationKey, deployment])

  // Where the drafted unit's models can reach, going round walls (for the
  // movement bubble): asked for whenever their starts or distances change.
  const [reach, setReach] = useState(null)
  const draftRings = moveRings(deployment, movement, draft)
  const currentReachKey = draftRings.length > 0 ? reachKey(draft.unitId, draftRings) : null
  useEffect(() => {
    if (currentReachKey === null || !game) return
    let cancelled = false
    getReach(game.id, {
      unit_id: draft.unitId,
      models: draftRings.map((r) => ({ unit_model_id: r.id, x: r.x, y: r.y, distance: r.r })),
    })
      .then((r) => !cancelled && setReach({ key: currentReachKey, models: r.models }))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
    // Only when what it's for changes (the key says).
  }, [currentReachKey])

  // A new phase or turn: nothing's being placed, or shooting.
  const stage = game ? `${game.status}-${game.battle_round}-${game.turn_seat}-${game.phase}` : ''
  useEffect(() => {
    checkSeq.current++
    setDraft(NO_DRAFT)
    setShootingFocus({ unitId: null, targetId: null })
  }, [stage])

  useEffect(() => {
    if (!game) return
    let cancelled = false
    getDeployment(game.id)
      .then((d) => !cancelled && setDeployment(d))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [game])

  // The game's terrain, drawn on the board.
  const layoutId = game?.terrain_layout_id ?? null
  useEffect(() => {
    if (layoutId === null) {
      setLayout(null)
      return
    }
    let cancelled = false
    getGameTerrainLayout(game.id)
      .then((l) => !cancelled && setLayout(l))
      .catch((err) => setError(err.message))
    return () => {
      cancelled = true
    }
  }, [layoutId])

  useEffect(() => {
    getGame(gameId)
      .then(setGame)
      .catch((err) => setError(err.message))
  }, [gameId])

  // Runs a game action and shows the updated game (or the error); whether
  // it worked.
  const act = async (action) => {
    setError(null)
    try {
      setGame(await action())
      return true
    } catch (err) {
      setError(err.message)
      return false
    }
  }

  // --- deployment ---

  const asPayload = (unitId, positions) => ({
    unit_id: unitId,
    positions: Object.entries(positions).map(([id, p]) => ({ unit_model_id: Number(id), ...p })),
  })

  const draftOptions = (unitId) => {
    const current = draftRef.current
    return current.unitId === unitId ? (current.options ?? {}) : {}
  }
  const moveOptions = (options) => ({
    take_to_skies: Boolean(options.take_to_skies),
    mobile: Boolean(options.mobile),
  })
  // A charge's targets: the first picked, and every one (13.04).
  const chargePayload = (unitId, positions, targetId, options) => ({
    ...asPayload(unitId, positions),
    target_unit_id: targetId,
    target_unit_ids: options.target_unit_ids ?? (targetId === null ? [] : [targetId]),
    take_to_skies: Boolean(options.take_to_skies),
  })
  // Changes the draft's options and checks it again (straight away: the
  // check reads them from the draft).
  const setDraftOptions = (changes) => {
    const current = draftRef.current
    const next = { ...current, options: { ...(current.options ?? {}), ...changes }, check: null }
    draftRef.current = next
    setDraft(next)
    if (next.positions) {
      runCheck(next.unitId, next.positions, next.kind, next.targetId ?? null, moving)
    }
  }

  // Asks the backend whether the draft can be deployed - or, with a kind of
  // move, moved, or charge `targetId` - as placed (only the latest answer
  // counts). A move that's fine is saved straight away if `save`.
  const runCheck = async (unitId, positions, kind = null, targetId = null, save = false) => {
    if (kind === 'charge' && targetId === null) return
    const seq = ++checkSeq.current
    // The draft's options (taking to the skies, a combat disembark, the
    // units a consolidation goes towards...), if they're for this unit.
    const options = draftOptions(unitId)
    setChecking(true)
    try {
      let check
      if (kind === 'reinforce') {
        check = await checkArrival(game.id, {
          ...asPayload(unitId, positions),
          teleport_homer: homerRef.current,
        })
      } else if (kind === 'disembark') {
        check = await checkDisembark(game.id, {
          ...asPayload(unitId, positions),
          combat_disembark: Boolean(options.combat_disembark),
        })
      } else if (kind === 'reanimate') {
        check = await checkReanimation(game.id, asPayload(unitId, positions))
      } else if (kind === 'emergency') {
        check = await checkEmergency(game.id, asPayload(unitId, positions))
      } else if (kind === 'consolidate') {
        check = await checkConsolidation(game.id, {
          ...asPayload(unitId, positions),
          pick_ids: options.pick_ids ?? [],
        })
      } else if (kind === 'scout') {
        check = await checkScoutMove(game.id, asPayload(unitId, positions))
      } else if (kind === 'scoot') {
        check = await checkShootScoot(game.id, asPayload(unitId, positions))
      } else if (kind === 'react') {
        check = await checkReactiveMove(game.id, asPayload(unitId, positions))
      } else if (kind === 'pile_in') {
        check = await checkPileIn(game.id, asPayload(unitId, positions))
      } else if (kind === 'charge') {
        check = await checkCharge(game.id, chargePayload(unitId, positions, targetId, options))
      } else if (kind === 'surge') {
        check = await checkSurgeMove(game.id, asPayload(unitId, positions))
      } else if (kind) {
        check = await checkMove(game.id, { ...asPayload(unitId, positions), kind, ...moveOptions(options) })
      } else {
        check = await checkDeployment(game.id, asPayload(unitId, positions))
      }
      if (seq !== checkSeq.current) return
      setDraft((d) => (d.unitId === unitId ? { ...d, check } : d))
      if (save && check.valid && MOVE_KINDS.includes(kind)) {
        await saveMove(unitId, positions, kind, options)
      }
    } catch (err) {
      if (seq === checkSeq.current) setError(err.message)
    } finally {
      if (seq === checkSeq.current) setChecking(false)
    }
  }

  const setDown = async (x, y) => {
    const { unitId, kind } = draftRef.current
    setError(null)
    try {
      // Deploying, a unit arriving from Reserves (kind 'reinforce') or one
      // disembarking (kind 'disembark').
      const getFormation =
        kind === 'reinforce'
          ? getReservesFormation
          : kind === 'disembark'
            ? getDisembarkFormation
            : kind === 'scout'
              ? getScoutFormation
              : getDeploymentFormation
      const formation = await getFormation(game.id, { unit_id: unitId, x, y })
      const positions = Object.fromEntries(
        formation.map((p) => [p.unit_model_id, { x: p.x, y: p.y, rotation: p.rotation }])
      )
      setDraft({
        unitId,
        positions,
        check: null,
        kind: kind ?? null,
        homer: homerRef.current,
        allowance: draftRef.current.allowance,
        options: draftRef.current.options,
      })
      runCheck(unitId, positions, kind ?? null)
    } catch (err) {
      setError(err.message)
    }
  }

  // A dragged model follows the pointer - while moving, only as far as its
  // ring (the backend still checks the distance).
  // A dragged model follows the pointer - only as far as its ring while
  // moving, and never onto another base: it's pushed out to just touching
  // the base under the pointer, or if there's no room there, it slides
  // towards the pointer until it touches one. The backend still checks it all.
  const movePiece = (id, x, y) => {
    const current = draftRef.current
    const ring = moveRings(deployment, movement, current).find((r) => r.id === id)
    const limit = (px, py) => {
      const to = ring ? tethered(ring, px, py) : { x: px, y: py }
      return [to.x, to.y]
    }
    const pieces = boardPieces(game, deployment, current).filter((p) => !p.ghost)
    const base = pieces.find((p) => p.id === id)
    if (!base) return
    const others = pieces.filter((p) => p.id !== id)
    const [nx, ny] =
      freeSpot(base, x, y, others, limit) ?? slide(base, base.x, base.y, x, y, others, limit)
    setDraft((d) => ({
      ...d,
      positions: { ...d.positions, [id]: { ...d.positions[id], x: nx, y: ny } },
    }))
  }

  // Turning a dragged oval base by a corner handle - unless that would put
  // it over another base. (The backend still checks it all.)
  const rotatePiece = (id, rotation) => {
    const pieces = boardPieces(game, deployment, draftRef.current).filter((p) => !p.ghost)
    const base = pieces.find((p) => p.id === id)
    if (!base) return
    const turned = { ...base, rotation }
    if (pieces.some((p) => p.id !== id && basesOverlap(turned, p))) return
    setDraft((d) => ({
      ...d,
      positions: { ...d.positions, [id]: { ...d.positions[id], rotation } },
    }))
  }

  // Clicking a model picks its unit in the phase's panel, as its radio would:
  // one of the acting player's units to act with - or, with one picked, an
  // enemy unit to shoot or fight (the panel ignores one that isn't a valid
  // target). Clicking the unit already picked does nothing (a drag ends in a
  // click).
  const pickUnit = (unitId) => {
    if (overwatching) {
      pickFocus(overwatch.units.some((u) => u.unit_id === unitId), unitId)
    } else if (moving && movement) {
      const unit = movement.units.find((u) => u.unit_id === unitId)
      if (unit && unit.unit_id !== draftRef.current.unitId) selectMoveUnit(unit)
    } else if (chargePhase && charge) {
      const unit = charge.units.find((u) => u.unit_id === unitId)
      if (unit && unit.unit_id !== draftRef.current.unitId) startCharge(unit)
    } else if (fightPhase && fightState?.step === 'pile_in' && pileIn) {
      const unit = pileIn.units.find((u) => u.unit_id === unitId)
      if (unit?.can_pile_in && unit.unit_id !== draftRef.current.unitId) startPileIn(unit)
    } else if (shootingPhase && shooting) {
      pickFocus(shooting.units.some((u) => u.unit_id === unitId), unitId)
    } else if (fighting && fightState) {
      const unit = fightState.units.find((u) => u.unit_id === unitId)
      if (!unit) return
      // One that makes an overrun fight's pile-in first (12.06).
      if (unit.overrun) {
        if (unit.unit_id !== draftRef.current.unitId) startPileIn({ ...unit, locked_unit_model_ids: [] })
        return
      }
      // The picking player's unit: only one that can fight now.
      if (unit.seat === fightState.seat && !unit.can_fight) return
      pickFocus(unit.seat === fightState.seat, unitId)
    }
  }

  // Shooting and fighting: a unit of the acting player's to act with, or -
  // once one's picked - an enemy target.
  const pickFocus = (ownUnit, unitId) => {
    if (ownUnit) {
      if (unitId !== shootingFocus.unitId) setShootingFocus({ unitId, targetId: null })
    } else if (shootingFocus.unitId !== null) {
      setShootingFocus({ ...shootingFocus, targetId: unitId })
    }
  }

  runCheckRef.current = runCheck

  const dropPiece = () => {
    const { unitId, positions, kind, targetId } = draftRef.current
    // In the movement phase, a valid move is saved as soon as it's made.
    if (positions) runCheck(unitId, positions, kind, targetId ?? null, moving)
  }

  const deployDraft = async () => {
    const { unitId, positions } = draftRef.current
    if (await act(() => deployUnit(game.id, asPayload(unitId, positions)))) setDraft(NO_DRAFT)
  }

  // --- movement ---

  // Where a unit's models are now (where a move starts).
  const startPositions = (unitId) => {
    const unit = deployment?.units.find((u) => u.unit_id === unitId)
    return Object.fromEntries(
      (unit?.models ?? [])
        .filter((m) => m.position)
        .map((m) => [
          m.unit_model_id,
          { x: m.position.x, y: m.position.y, rotation: m.position.rotation },
        ])
    )
  }

  // Where a unit's models were at the start of the movement phase.
  const phaseStarts = (unit) =>
    Object.fromEntries(
      unit.models.filter((m) => m.start).map((m) => [m.unit_model_id, m.start])
    )

  // Any unit can be picked - and moved again until the phase ends.
  const selectMoveUnit = (unit) => {
    checkSeq.current++
    // As it moved; or within Engagement Range it Falls Back; otherwise it
    // moves normally, or Advances if it's rolled to.
    let kind = unit.advance_roll ? 'advance' : 'normal'
    if (unit.allowed_kinds.includes('fall_back')) kind = 'fall_back'
    if (unit.moved) kind = unit.kind
    const positions = startPositions(unit.unit_id)
    setDraft({ unitId: unit.unit_id, positions, check: null, kind, starts: phaseStarts(unit) })
    runCheck(unit.unit_id, positions, kind)
  }

  // Saves a valid move (when a model's dropped, or a moved unit's move
  // changes kind): no Move button - it's locked when the phase ends.
  const saveMove = async (unitId, positions, kind, options = {}) => {
    try {
      await moveUnit(game.id, { ...asPayload(unitId, positions), kind, ...moveOptions(options) })
      setGame(await getGame(game.id))
    } catch (err) {
      setError(err.message)
    }
  }

  const chooseKind = (kind) => {
    const current = draftRef.current
    let { positions } = current
    // Going from an Advance to a Normal move shrinks each ring: models
    // beyond theirs are pulled back onto it.
    if (kind !== 'advance') {
      const rings = moveRings(deployment, movement, { ...current, kind })
      positions = Object.fromEntries(
        Object.entries(positions).map(([id, p]) => {
          const ring = rings.find((r) => r.id === Number(id))
          return [id, ring ? { ...p, ...tethered(ring, p.x, p.y) } : p]
        })
      )
    }
    setDraft((d) => ({ ...d, kind, positions, check: null }))
    // A unit that's already moved keeps its move, now of this kind.
    const moved = movement?.units.find((u) => u.unit_id === current.unitId)?.moved
    runCheck(current.unitId, positions, kind, null, Boolean(moved))
  }

  // Ticking Advance rolls the unit's D6 (the backend keeps it for the
  // phase), and from then on it Advances: it can't be unticked.
  // `miracleDie`: an Act of Faith - that Miracle dice instead of the D6.
  const toggleAdvance = async (unit, on, miracleDie = null) => {
    if (!on) {
      if (!unit.advance_roll) chooseKind('normal')
      return
    }
    if (!unit.advance_roll) {
      setError(null)
      try {
        setMovement(
          await rollAdvance(game.id, { unit_id: unit.unit_id, miracle_die: miracleDie })
        )
        // The game again: the Miracle dice is spent.
        if (miracleDie !== null) setGame(await getGame(game.id))
      } catch (err) {
        setError(err.message)
        return
      }
    }
    chooseKind('advance')
  }

  const resetMove = async () => {
    const { unitId, kind, starts } = draftRef.current
    checkSeq.current++
    const moved = movement?.units.find((u) => u.unit_id === unitId)?.moved
    if (moved && !(await act(() => resetMoveApi(game.id, { unit_id: unitId })))) return
    const positions = Object.fromEntries(
      Object.entries(starts ?? startPositions(unitId)).map(([id, p]) => [
        id,
        { x: p.x, y: p.y, rotation: p.rotation },
      ])
    )
    setDraft((d) => ({ ...d, positions, check: null }))
    runCheck(unitId, positions, kind)
  }

  // --- consolidating ---

  const resetConsolidation = () => {
    const { unitId } = draftRef.current
    const positions = startPositions(unitId)
    setDraft((d) => ({ ...d, positions, check: null }))
    runCheck(unitId, positions, 'consolidate')
  }

  const finishConsolidation = async (action) => {
    const key = consolidationKey
    checkSeq.current++
    if (await act(action)) {
      finishedConsolidation.current = key
      setDraft(NO_DRAFT)
    }
  }

  const consolidateDraft = () => {
    const { unitId, positions, options } = draftRef.current
    return finishConsolidation(() =>
      consolidate(game.id, { ...asPayload(unitId, positions), pick_ids: options?.pick_ids ?? [] })
    )
  }

  const skipConsolidating = () =>
    finishConsolidation(() => skipConsolidation(game.id, { unit_id: consolidatingId }))

  // --- piling in ---

  const startPileIn = (unit) => {
    checkSeq.current++
    const positions = startPositions(unit.unit_id)
    setDraft({
      unitId: unit.unit_id,
      positions,
      check: null,
      kind: 'pile_in',
      allowance: 3,
      locked: unit.locked_unit_model_ids,
    })
    runCheck(unit.unit_id, positions, 'pile_in')
  }

  const resetPileIn = () => {
    const { unitId } = draftRef.current
    const positions = startPositions(unitId)
    setDraft((d) => ({ ...d, positions, check: null }))
    runCheck(unitId, positions, 'pile_in')
  }

  const pileInDraft = async () => {
    const { unitId, positions } = draftRef.current
    if (await act(() => pileInUnit(game.id, asPayload(unitId, positions)))) {
      setDraft(NO_DRAFT)
      // (An overrun fight's pile-in: the unit can fight now.)
      setFights((n) => n + 1)
    }
  }

  const donePilingIn = async (seat) => {
    if (await act(() => finishPilingIn(game.id, { seat }))) setDraft(NO_DRAFT)
  }

  // --- charging ---

  const startCharge = (unit) => {
    checkSeq.current++
    if (unit.roll === null || unit.charged || unit.failed) {
      setDraft({ ...NO_DRAFT, unitId: unit.unit_id })
      return
    }
    setDraft({
      unitId: unit.unit_id,
      positions: startPositions(unit.unit_id),
      check: null,
      kind: 'charge',
      allowance: unit.roll,
      targetId: null,
    })
  }

  // `miracleDie`: an Act of Faith - that Miracle dice is one of its dice.
  const rollUnitCharge = async (unit, reroll = false, miracleDie = null) => {
    setError(null)
    try {
      const roll = reroll ? rerollCharge : rollCharge
      const payload = { unit_id: unit.unit_id }
      if (!reroll) payload.miracle_die = miracleDie
      const result = await roll(game.id, payload)
      setCharge(result)
      // The game again: the Miracle dice is spent.
      if (miracleDie !== null) setGame(await getGame(game.id))
      startCharge(result.units.find((u) => u.unit_id === unit.unit_id))
    } catch (err) {
      setError(err.message)
    }
  }

  // Ticking a charge target adds it to (or takes it off) the charge's
  // targets - the first of them the draft's `targetId`.
  const chooseChargeTarget = (unitIdToToggle) => {
    const current = draftRef.current
    const ids = current.options?.target_unit_ids ?? (current.targetId ? [current.targetId] : [])
    const targetIds = ids.includes(unitIdToToggle)
      ? ids.filter((i) => i !== unitIdToToggle)
      : [...ids, unitIdToToggle]
    const next = {
      ...current,
      targetId: targetIds[0] ?? null,
      options: { ...(current.options ?? {}), target_unit_ids: targetIds },
      check: null,
    }
    draftRef.current = next
    setDraft(next)
    runCheck(next.unitId, next.positions, 'charge', next.targetId)
  }

  const resetCharge = () => {
    const { unitId, targetId } = draftRef.current
    const positions = startPositions(unitId)
    setDraft((d) => ({ ...d, positions, check: null }))
    runCheck(unitId, positions, 'charge', targetId)
  }

  const chargeDraft = async () => {
    const { unitId, positions, targetId, options } = draftRef.current
    const payload = chargePayload(unitId, positions, targetId, options ?? {})
    if (await act(() => makeCharge(game.id, payload))) setDraft(NO_DRAFT)
  }

  if (!game) {
    return (
      <section>
        {error && <p className="error">{error}</p>}
        <p>Loading…</p>
      </section>
    )
  }

  const turnPlayer = game.players.find((p) => p.seat === game.turn_seat)
  const attacker = game.players.find((p) => p.seat === game.attacker_seat)
  const defender = game.players.find((p) => p.seat !== game.attacker_seat)
  const isSecondTurn = game.turn_seat !== null && game.turn_seat !== game.first_seat
  // Before a battle round's first turn, if any rules happen at its start.
  const roundStart = game.phase === 'start_of_round'
  let advanceLabel = 'Next phase'
  if (roundStart) advanceLabel = 'Begin the first turn'
  if (game.phase === 'fight') {
    if (!isSecondTurn) advanceLabel = 'End turn'
    else if (game.battle_round >= BATTLE_ROUNDS) advanceLabel = 'End game'
    else advanceLabel = 'End battle round'
  }

  return (
    <BoardOverlayContext.Provider value={setOverlay}>
    <section>
      <button type="button" onClick={onBack}>
        ← All games
      </button>
      <h2>
        {game.players.map((p) => p.user_name).join(' vs ')}
      </h2>
      {error && <p className="error">{error}</p>}
      <OpponentPanel game={game} onGame={setGame} onError={setError} />

      {game.status === 'setup' && (
        <button type="button" onClick={() => act(() => startGame(game.id))}>
          {layout?.deployment ? 'Start deployment' : 'Start first battle round'}
        </button>
      )}
      {game.status === 'deployment' && game.deployment_step === 'formations' && (
        <FormationsPanel
          game={game}
          onDeclared={(seat) => act(() => declareFormations(game.id, { seat }))}
          onChanged={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {((game.status === 'deployment' && game.deployment_step === 'first_turn') ||
        (scouting && scouts?.seat)) && (
          <PreBattlePanel
            game={game}
            scouts={scouts}
            draft={draft}
            checking={checking}
            onRoll={() => act(() => rollFirstTurn(game.id))}
            onPick={(unit) => {
              checkSeq.current++
              // One in Strategic Reserves is set down on the board first.
              const positions = unit.in_reserves ? null : startPositions(unit.unit_id)
              setDraft({
                ...NO_DRAFT,
                unitId: unit.unit_id,
                positions,
                kind: 'scout',
                allowance: unit.in_reserves ? undefined : unit.distance,
              })
              if (positions) runCheck(unit.unit_id, positions, 'scout')
            }}
            onSave={async () => {
              const { unitId, positions } = draftRef.current
              setError(null)
              try {
                setScouts(await scoutMove(game.id, asPayload(unitId, positions)))
                setDraft(NO_DRAFT)
                await act(() => getGame(game.id))
              } catch (err) {
                setError(err.message)
              }
            }}
            onDone={(seat) => {
              setDraft(NO_DRAFT)
              act(() => finishScouts(game.id, { seat }))
            }}
          />
        )}
      {game.status === 'deployment' && game.deployment_step === 'deploying' && (
        <DeploymentPanel
          game={game}
          deployment={deployment}
          draft={draft}
          checking={checking}
          onSelectUnit={(unitId) => {
            checkSeq.current++
            setDraft({ ...NO_DRAFT, unitId })
          }}
          onPickUp={() => {
            checkSeq.current++
            setDraft((d) => ({ ...NO_DRAFT, unitId: d.unitId }))
          }}
          onDeploy={deployDraft}
        />
      )}
      {game.status === 'in_progress' && (
        <div className="game-status">
          <p>
            Battle round <strong>{game.battle_round}</strong> of {BATTLE_ROUNDS} ·{' '}
            <strong>{turnPlayer?.user_name}</strong>'s turn
          </p>
          <ol className="phase-steps">
            {roundStart && <li className="current">Start of round</li>}
            {PHASES.map((p) => (
              <li key={p.id} className={p.id === game.phase ? 'current' : ''}>
                {p.name}
              </li>
            ))}
          </ol>
          <button type="button" onClick={() => act(() => advanceGame(game.id))}>
            {advanceLabel}
          </button>
        </div>
      )}
      {moving && (
        <ReservesPanel
          game={game}
          reserves={reserves}
          draft={draft}
          checking={checking}
          usingHomer={draft.kind === 'reinforce' && draft.homer === true}
          onSelectUnit={(unitId) => {
            checkSeq.current++
            homerRef.current = false
            setDraft({ ...NO_DRAFT, unitId, kind: 'reinforce' })
          }}
          onPickUp={() => {
            checkSeq.current++
            setDraft((d) => ({ ...NO_DRAFT, unitId: d.unitId, kind: 'reinforce', homer: d.homer }))
          }}
          onToggleHomer={async (unit) => {
            checkSeq.current++
            const homer = !homerRef.current
            homerRef.current = homer
            setDraft({ ...NO_DRAFT, unitId: unit.unit_id, kind: 'reinforce', homer })
            // Set down at the token, for the player to arrange.
            if (homer && unit.teleport_homer) {
              await setDown(unit.teleport_homer.x, unit.teleport_homer.y)
            }
          }}
          onBringIn={async () => {
            const { unitId, positions } = draftRef.current
            const payload = { ...asPayload(unitId, positions), teleport_homer: homerRef.current }
            if (await act(() => bringIn(game.id, payload))) {
              homerRef.current = false
              setDraft(NO_DRAFT)
            }
          }}
        />
      )}
      {moving && !endOfMovement && (
        <EmbarkedPanel
          game={game}
          embarked={embarked}
          draft={draft}
          checking={checking}
          onSelectUnit={(unitId) => {
            checkSeq.current++
            setDraft({ ...NO_DRAFT, unitId, kind: 'disembark' })
          }}
          onPickUp={() => {
            checkSeq.current++
            setDraft((d) => ({ ...NO_DRAFT, unitId: d.unitId, kind: 'disembark', options: d.options }))
          }}
          onEmbark={(unitId, transportId) =>
            act(() => embark(game.id, { unit_id: unitId, transport_unit_id: transportId }))
          }
          onToggleCombat={(on) => setDraftOptions({ combat_disembark: on })}
          onDisembark={async () => {
            const { unitId, positions, options } = draftRef.current
            const payload = {
              ...asPayload(unitId, positions),
              combat_disembark: Boolean(options?.combat_disembark),
            }
            if (await act(() => disembark(game.id, payload))) {
              setDraft(NO_DRAFT)
            }
          }}
        />
      )}
      <MissionPanel
        game={game}
        mission={mission}
        onAnswered={(m) => {
          setMission(m)
          getGame(game.id)
            .then(setGame)
            .catch((err) => setError(err.message))
        }}
        onError={setError}
      />
      <ScoringPanel game={game} onAction={act} onError={setError} />
      {battleShock &&
        (battleShock.pending.length > 0 ||
          battleShock.taken.length > 0 ||
          battleShock.battle_shocked.length > 0 ||
          commandPhase) && (
          <BattleShockPanel
            game={game}
            battleShock={battleShock}
            deployment={deployment}
            onChange={(b) => {
              setBattleShock(b)
              // The game again: CP spent, OC changed.
              getGame(game.id)
                .then(setGame)
                .catch((err) => setError(err.message))
            }}
            onError={setError}
          />
        )}
      {game.status === 'in_progress' && (
        <JudgedPanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {game.status === 'in_progress' && (
        <RelicsPanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {game.status === 'in_progress' && (
        <AbilitiesPanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {game.status === 'in_progress' && (
        <QuarryPanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {game.status === 'in_progress' && (
        <HagiomnifexPanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      {game.status === 'in_progress' && (
        <MiracleDicePanel
          game={game}
          onChange={() =>
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }
          onError={setError}
        />
      )}
      <PsychicPanel
        game={game}
        psychic={psychic}
        onUse={async (payload) => {
          setError(null)
          try {
            await castPsychic(game.id, payload)
            // A psychic roll of 1 Battle-shocks it; Soul Sight changes cover
            // (the game reloading refreshes this panel too).
            setGame(await getGame(game.id))
          } catch (err) {
            setError(err.message)
          }
        }}
      />
      <PhaseStepPanel
        game={game}
        step="start"
        state={phaseStart}
        onUse={(seat, a) =>
          act(() => applyPhaseStart(game.id, { seat, unit_id: a.unit_id, ability: a.ability }))
        }
        onActivate={activateInStep}
        onDone={(seat) => act(() => finishPhaseStart(game.id, { seat }))}
      />
      <PhaseStepPanel
        game={game}
        step="end"
        state={phaseEnd}
        onActivate={activateInStep}
        onDone={(seat) => act(() => finishPhaseEnd(game.id, { seat }))}
      />
      <TeleportHomerPanel
        game={game}
        homers={homers}
        placingUnitId={homerPlacing?.unitId ?? null}
        onPick={(seat, unitId) => setHomerPlacing({ seat, unitId })}
        onRemove={async (seat, unitId) => {
          try {
            setHomers(await placeTeleportHomer(game.id, { seat, unit_id: unitId }))
          } catch (err) {
            setError(err.message)
          }
        }}
        onDone={async (seat) => {
          setHomerPlacing(null)
          await act(() => finishTeleportHomers(game.id, { seat }))
        }}
      />
      <EmergencyPanel
        game={game}
        emergency={emergency}
        draft={draft}
        checking={checking}
        onSelectUnit={(unit) => {
          checkSeq.current++
          // Its models start where the backend suggests (those that fit).
          const positions = Object.fromEntries(
            unit.suggested.map((p) => [p.unit_model_id, { x: p.x, y: p.y, rotation: p.rotation }])
          )
          setDraft({ ...NO_DRAFT, unitId: unit.unit_id, positions, kind: 'emergency' })
          runCheck(unit.unit_id, positions, 'emergency')
        }}
        onToggleModel={(unit, unitModelId) => {
          const current = draftRef.current
          const positions = { ...(current.positions ?? {}) }
          if (positions[unitModelId] !== undefined) delete positions[unitModelId]
          else {
            // Back in, next to the wreck.
            const wreck = unit.wreck[0]
            positions[unitModelId] = { x: wreck.x + wreck.rx + 1, y: wreck.y, rotation: 0 }
          }
          setDraft({ ...current, positions, check: null })
          runCheck(unit.unit_id, positions, 'emergency')
        }}
        onPlace={async () => {
          const { unitId, positions } = draftRef.current
          if (await act(() => emergencyDisembark(game.id, asPayload(unitId, positions ?? {})))) {
            setDraft(NO_DRAFT)
          }
        }}
      />
      {(commandPhase || game?.phase === 'movement') && !reanimation?.placing && (
        <CommandPanel game={game} onError={setError} />
      )}
      <ResurrectionPanel
        game={game}
        resurrection={resurrection}
        onDeclare={(unit, cancel) =>
          act(() => declareResurrection(game.id, { seat: unit.seat, unit_id: unit.unit_id, cancel }))
        }
      />
      <ResurrectionPanel
        game={game}
        resurrection={turnEndReserves}
        title="Into Strategic Reserves at the end of the turn"
        declaredText="goes into Strategic Reserves at the end of this turn"
        declareLabel="Into Strategic Reserves at the end of this turn"
        onDeclare={(unit, cancel) =>
          act(() =>
            declareTurnEndReserves(game.id, { seat: unit.seat, unit_id: unit.unit_id, cancel })
          )
        }
      />
      {reanimation?.placing && (
        <ReanimationPanel
          game={game}
          reanimation={reanimation}
          draft={draft}
          checking={checking}
          onSelectUnit={(unit) => {
            checkSeq.current++
            // Its returned models start where the backend suggests.
            const positions = Object.fromEntries(
              unit.to_place.map((p) => [p.unit_model_id, { x: p.x, y: p.y, rotation: p.rotation }])
            )
            setDraft({ ...NO_DRAFT, unitId: unit.unit_id, positions, kind: 'reanimate' })
            runCheck(unit.unit_id, positions, 'reanimate')
          }}
          onPlace={async () => {
            const { unitId, positions } = draftRef.current
            if (await act(() => placeReanimated(game.id, asPayload(unitId, positions)))) {
              setDraft(NO_DRAFT)
            }
          }}
        />
      )}
      {game.status === 'in_progress' && (
        <AttackDecisionPanel
          game={game}
          onChange={() => {
            // The game again: the attack made (destroyed models off the
            // battlefield), or its next decision.
            setShots((n) => n + 1)
            setFights((n) => n + 1)
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }}
          onError={setError}
        />
      )}
      {overwatching && (
        <ShootingPanel
          game={game}
          player={game.players.find((p) => p.seat === overwatch.seat)}
          shooting={overwatch}
          overwatch={overwatch}
          focus={shootingFocus}
          onFocus={setShootingFocus}
          onShot={() => {
            // The game again: CP spent, destroyed models off the battlefield.
            setShots((n) => n + 1)
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }}
          onError={setError}
        />
      )}
      {moving && !endOfMovement && (
        <MovementPanel
          game={game}
          player={turnPlayer}
          movement={movement}
          draft={draft}
          checking={checking}
          onSelectUnit={selectMoveUnit}
          onToggleAdvance={toggleAdvance}
          onRerollAdvance={async (unit) => {
            try {
              setMovement(await rerollAdvance(game.id, { unit_id: unit.unit_id }))
            } catch (err) {
              setError(err.message)
            }
          }}
          onOptions={setDraftOptions}
          onReset={resetMove}
        />
      )}
      {roundStart && <RoundStartPanel game={game} onError={setError} />}
      {game.status === 'in_progress' && (
        <AbilityActionsPanel game={game} onAction={act} onError={setError} />
      )}
      {inMovement && (
        <ReactiveMovePanel
          game={game}
          moves={reactiveMoves}
          draft={draft}
          checking={checking}
          onRoll={async (m) => {
            try {
              setReactiveMoves(await rollReactiveMove(game.id, { unit_id: m.unit_id }))
            } catch (err) {
              setError(err.message)
            }
          }}
          onPick={(m, reach) => {
            const positions = startPositions(m.unit_id)
            checkSeq.current++
            setDraft({ ...NO_DRAFT, unitId: m.unit_id, positions, kind: 'react', allowance: reach })
            runCheck(m.unit_id, positions, 'react')
          }}
          onSave={async () => {
            const { unitId, positions } = draftRef.current
            if (await act(() => makeReactiveMove(game.id, asPayload(unitId, positions)))) {
              setDraft(NO_DRAFT)
            }
          }}
        />
      )}
      <SurgePanel
        game={game}
        deployment={deployment}
        surges={surges}
        draft={draft}
        checking={checking}
        onStart={async (payload) => {
          setError(null)
          try {
            setSurges(await startSurgeMove(game.id, payload))
          } catch (err) {
            setError(err.message)
          }
        }}
        onPick={(m) => {
          const positions = startPositions(m.unit_id)
          checkSeq.current++
          setDraft({ ...NO_DRAFT, unitId: m.unit_id, positions, kind: 'surge', allowance: m.distance })
          runCheck(m.unit_id, positions, 'surge')
        }}
        onSave={async () => {
          const { unitId, positions } = draftRef.current
          if (await act(() => makeSurgeMove(game.id, asPayload(unitId, positions)))) {
            setDraft(NO_DRAFT)
            setFights((n) => n + 1)
            setShots((n) => n + 1)
          }
        }}
      />
      {fighting && (
        <FightPanel
          game={game}
          fightState={fightState}
          focus={shootingFocus}
          onFocus={setShootingFocus}
          onFought={() => {
            // The game again: destroyed models are off the battlefield.
            setFights((n) => n + 1)
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }}
          onError={setError}
          draft={draft}
          checking={checking}
          consolidatingId={consolidatingId}
          onPickConsolidation={setConsolidationPick}
          onConsolidationPicks={(pickIds) => setDraftOptions({ pick_ids: pickIds })}
          onStartOverrun={(unit) => startPileIn({ ...unit, locked_unit_model_ids: [] })}
          onPileIn={pileInDraft}
          onResetPileIn={resetPileIn}
          onConsolidate={consolidateDraft}
          onResetConsolidation={resetConsolidation}
          onSkipConsolidation={skipConsolidating}
        />
      )}
      {fightPhase && !fighting && (
        <PileInPanel
          game={game}
          pileIn={pileIn}
          draft={draft}
          checking={checking}
          onSelectUnit={startPileIn}
          onReset={resetPileIn}
          onPileIn={pileInDraft}
          onDone={donePilingIn}
        />
      )}
      {chargePhase && (
        <ChargePanel
          game={game}
          player={turnPlayer}
          charge={charge}
          draft={draft}
          checking={checking}
          onSelectUnit={startCharge}
          onRoll={rollUnitCharge}
          onTarget={chooseChargeTarget}
          onOptions={setDraftOptions}
          onReset={resetCharge}
          onCharge={chargeDraft}
          onError={setError}
        />
      )}
      {(shootingPhase || game?.phase === 'fight') && (
        <ShootingStartPanel
          game={game}
          refreshKey={shots}
          onUsed={() => {
            // Models it destroyed come off the battlefield.
            setShots((n) => n + 1)
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }}
          onError={setError}
        />
      )}
      {shootingPhase && (
        <ShootingPanel
          game={game}
          player={turnPlayer}
          shooting={shooting}
          focus={shootingFocus}
          onFocus={setShootingFocus}
          onShot={() => {
            // The game again: destroyed models are off the battlefield.
            setShots((n) => n + 1)
            getGame(game.id)
              .then(setGame)
              .catch((err) => setError(err.message))
          }}
          onError={setError}
        />
      )}
      {shootingPhase && shooting && (
        <ShootScootPanel
          shooting={shooting}
          draft={draft}
          checking={checking}
          onPick={(unit) => {
            const positions = startPositions(unit.unit_id)
            checkSeq.current++
            setDraft({
              ...NO_DRAFT,
              unitId: unit.unit_id,
              positions,
              kind: 'scoot',
              allowance: unit.shoot_scoot_reach,
            })
            runCheck(unit.unit_id, positions, 'scoot')
          }}
          onSave={async () => {
            const { unitId, positions } = draftRef.current
            if (await act(() => shootScoot(game.id, asPayload(unitId, positions)))) {
              setDraft(NO_DRAFT)
              setShots((n) => n + 1)
            }
          }}
        />
      )}
      {game.status === 'finished' && (
        <p>
          <strong>Game over.</strong>{' '}
          {game.players.map((p) => `${p.user_name}: ${p.vp} VP`).join(' · ')}
        </p>
      )}

      <Gameboard
        layout={layout}
        attacker={attacker?.user_name}
        defender={defender?.user_name}
        pieces={boardPieces(
          game,
          deployment,
          draft,
          shootingPhase || fighting || overwatching
            ? shootingFocus
            : chargePhase
              ? { targetId: draft.targetId, targetIds: draft.options?.target_unit_ids }
              : {},
          highlighted
        )}
        rings={moveRings(deployment, movement, draft)}
        auras={[
          ...auraCircles(deployment, draft),
          ...wreckRings(emergency),
          ...overlayRanges(deployment, overlays),
        ]}
        objectiveControl={objectiveControl(game, deployment)}
        territoryLine={deployment?.territory?.line ?? null}
        markers={[
          ...(mission?.markers ?? []).map((m) => ({
            id: m.id,
            x: m.x,
            y: m.y,
            side: m.seat === game.attacker_seat ? 'attacker' : 'defender',
            title: `${game.players.find((p) => p.seat === m.seat)?.user_name}'s operation marker (${m.source}) - ${m.label}`,
          })),
          ...(homers?.tokens ?? []).map((t) => ({
            id: `homer-${t.unit_id}`,
            x: t.x,
            y: t.y,
            side: t.seat === game.attacker_seat ? 'attacker' : 'defender',
            title: `${t.name}'s Teleport Homer token`,
          })),
        ]}
        areaLabels={Object.fromEntries(
          (mission?.prompts ?? [])
            .filter((p) => p.kind === 'place_markers')
            .flatMap((p) => p.options.map((o) => [o.id, o.label.split(' ')[0]]))
        )}
        bubbles={[
          (moving || chargePhase || fightPhase) &&
            moveBubble(deployment, movement, draft, reach),
          sightBubble && { kind: 'shoot', regions: sightBubble.regions },
        ].filter(Boolean)}
        onBoardClick={
          homerPlacing !== null
            ? async (x, y) => {
                const { seat, unitId } = homerPlacing
                setHomerPlacing(null)
                try {
                  setHomers(
                    await placeTeleportHomer(game.id, { seat, unit_id: unitId, x, y })
                  )
                } catch (err) {
                  setError(err.message)
                }
              }
            : (game.status === 'deployment' ||
            draft.kind === 'reinforce' ||
            draft.kind === 'disembark' ||
            draft.kind === 'scout') &&
          draft.unitId !== null &&
          draft.positions === null
            ? setDown
            : null
        }
        onPieceMove={movePiece}
        onPieceRotate={rotatePiece}
        onPieceClick={moving || chargePhase || fightPhase || shootingPhase ? pickUnit : null}
        onPieceDrop={dropPiece}
      />
      {layoutId === null && (
        <p className="hint">
          No terrain layout for {attacker?.disposition_name ?? '—'} (attacker) vs{' '}
          {defender?.disposition_name ?? '—'} (defender) yet.
        </p>
      )}

      {game.status === 'in_progress' && (
        <TurnRecord game={game} deployment={deployment} onError={setError} />
      )}
      <AgentDebugPanel
        game={game}
        onChanged={() =>
          getGame(game.id)
            .then(setGame)
            .catch((err) => setError(err.message))
        }
      />
      {(game.status === 'in_progress' || game.status === 'finished') && (
        <ScoreHistory game={game} />
      )}

      <div className="game-players">
        {game.players.map((player) => (
          <PlayerCard key={player.id} game={game} player={player} onAction={act} />
        ))}
      </div>
    </section>
    </BoardOverlayContext.Provider>
  )
}

export default GameView
