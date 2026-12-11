import { useState } from 'react'
import { importList } from '../api'

// Makes a list from one exported as text (the app's "copy as text"), named
// `name` (or as the text names it) and owned by `userId` - `children` are the
// fields for those. Units are priced from the stored points, whatever the
// text says; what couldn't be imported as written is listed after.
function ImportListForm({ name, userId, onOpenList, onDone, onCancel, children }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setResult(
        await importList({
          text,
          name: name.trim() || null,
          user_id: userId === '' ? null : Number(userId),
        })
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    return (
      <div className="import-result">
        <p>
          Made <strong>{result.list.name}</strong> with {result.unit_count} unit
          {result.unit_count === 1 ? '' : 's'}.
        </p>
        {result.warnings.length > 0 && (
          <>
            <h4>Not imported as written</h4>
            <ul>
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </>
        )}
        {result.repriced.length > 0 && (
          <>
            <h4>Repriced from the stored points</h4>
            <ul>
              {result.repriced.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </>
        )}
        <button type="button" onClick={() => onOpenList(result.list)}>
          Open List
        </button>
        <button type="button" onClick={onDone}>
          Back to Lists
        </button>
      </div>
    )
  }

  return (
    <form className="import-form" onSubmit={submit}>
      {children}
      <p className="hint">
        Paste a list copied as text from the app. Its faction, detachments and units come from the
        text.
      </p>
      <textarea
        className="import-text"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={16}
        required
      />
      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={busy || !text.trim()}>
        {busy ? 'Importing…' : 'Import List'}
      </button>
      <button type="button" onClick={onCancel}>
        Cancel
      </button>
    </form>
  )
}

export default ImportListForm
