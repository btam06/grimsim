import { faCircleInfo } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useState } from 'react'

// Text followed by an info button that shows (and hides) its description
// under it - tapped rather than hovered, so it works on touch screens - or
// just the text, if there's no description. Inside a label, the button
// doesn't tick its input.
export function Described({ children, description }) {
  const [open, setOpen] = useState(false)
  if (!description) return children
  const toggle = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setOpen(!open)
  }
  return (
    <>
      <span className="described">
        {children}{' '}
        <button
          type="button"
          className={`icon-button described-icon${open ? ' active' : ''}`}
          aria-expanded={open}
          aria-label={open ? 'Hide description' : 'Show description'}
          title={open ? 'Hide description' : 'Show description'}
          onClick={toggle}
        >
          <FontAwesomeIcon icon={faCircleInfo} />
        </button>
      </span>
      {open && <span className="described-text card-text">{description}</span>}
    </>
  )
}

// One radio group per faction ability with rule options (e.g. Doctrina
// Imperatives), for picking which option is active for one side - or none,
// unless its options are `required` (no "None").
export function RuleOptionPicker({ side, abilities, choices, onChange }) {
  return abilities.map((ability) => {
    const options = ability.required
      ? ability.rule_options
      : ['', ...ability.rule_options]
    return (
      <div key={ability.key} className="radio-group">
        <Described description={ability.description}>
          {side} — {ability.name}
        </Described>
        {options.map((option) => (
          <label key={option || 'none'} className="radio-option">
            <input
              type="radio"
              name={`${side}-rule-${ability.key}`}
              checked={(choices[ability.key] ?? '') === option}
              onChange={() => onChange({ ...choices, [ability.key]: option })}
            />
            <Described description={ability.option_descriptions?.[option]}>
              {option || 'None'}
            </Described>
          </label>
        ))}
      </div>
    )
  })
}
