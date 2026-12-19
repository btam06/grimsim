import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
  faCircleInfo,
  faCopy,
  faFileLines,
  faPencil,
  faXmark,
} from '@fortawesome/free-solid-svg-icons'

// Icon-only action buttons used across list items. The label is kept as the
// button's tooltip and accessible name, so it still reads as "Edit" etc.
function IconButton({ active, icon, label, onClick, variant }) {
  return (
    <button
      type="button"
      className={`icon-button icon-button--${variant}${active ? ' active' : ''}`}
      onClick={onClick}
      title={label}
      aria-label={label}
      {...(active === undefined ? {} : { 'aria-pressed': active })}
    >
      <FontAwesomeIcon icon={icon} />
    </button>
  )
}

export function EditButton({ onClick }) {
  return <IconButton icon={faPencil} label="Edit" variant="edit" onClick={onClick} />
}

export function CopyButton({ onClick }) {
  return <IconButton icon={faCopy} label="Copy" variant="copy" onClick={onClick} />
}

export function RemoveButton({ onClick, label = 'Remove' }) {
  return <IconButton icon={faXmark} label={label} variant="delete" onClick={onClick} />
}

export function DatasheetButton({ onClick }) {
  return <IconButton icon={faFileLines} label="Datasheet" variant="datasheet" onClick={onClick} />
}

export function DeleteButton({ onClick }) {
  return <IconButton icon={faXmark} label="Delete" variant="delete" onClick={onClick} />
}

// Shows (or hides) more about something - e.g. a detachment's rules.
export function InfoButton({ active, label = 'Info', onClick }) {
  return <IconButton active={active} icon={faCircleInfo} label={label} variant="info" onClick={onClick} />
}
