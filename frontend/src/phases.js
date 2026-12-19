import {
  faArrowsUpDownLeftRight,
  faBolt,
  faChessBoard,
  faCrosshairs,
  faCrown,
  faHourglassEnd,
  faHourglassStart,
  faKhanda,
  faPersonRunning,
} from '@fortawesome/free-solid-svg-icons'

// When an ability or stratagem happens (abilities' timings - see the
// backend's app/seeds/ability_timings.py - and stratagems'), in the order
// they come in a battle round: the icon shown for it and what it's called.
export const PHASES = [
  { phase: 'pre_battle', icon: faChessBoard, label: 'Before the battle' },
  { phase: 'round_start', icon: faHourglassStart, label: 'Start of the battle round' },
  { phase: 'command', icon: faCrown, label: 'Command phase' },
  { phase: 'movement', icon: faArrowsUpDownLeftRight, label: 'Movement phase' },
  { phase: 'shooting', icon: faCrosshairs, label: 'Shooting phase' },
  { phase: 'charge', icon: faPersonRunning, label: 'Charge phase' },
  { phase: 'fight', icon: faKhanda, label: 'Fight phase' },
  { phase: 'turn_end', icon: faHourglassEnd, label: 'End of the turn' },
  { phase: 'any', icon: faBolt, label: 'Any phase' },
]

// The phases stratagems are timed in (a stratagem with no timings can be
// used in any phase).
export const STRATAGEM_PHASES = PHASES.filter((p) =>
  ['charge', 'command', 'fight', 'movement', 'shooting'].includes(p.phase)
)

// Whose turn, by an ability timing's `turn` and a stratagem timing's.
export const STRATAGEM_TURNS = { either: null, opponent_turn: "opponent's turn", your_turn: 'your turn' }
export const TURNS = { opponent: "opponent's turn", own: 'your turn' }
