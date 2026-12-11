import { useEffect, useRef, useState } from 'react'
import { importList } from '../api'

// Pastes in a list exported as text (the app's "copy as text") and makes a
// list of it. Units are priced from the stored points, whatever the text
// says; what couldn't be imported as written is listed after.
function ImportListDialog({ open, onClose, onImported, onOpenList }) {
  const dialogRef = useRef(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
    if (open) {
      setText('')
      setError(null)
      setResult(null)
    }
  }, [open])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const out = await importList({ text })
      setResult(out)
      onImported()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog ref={dialogRef} className="app-dialog app-dialog--wide" onClose={onClose}>
      <h3>Import list</h3>
      {result ? (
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
          <div className="inline-controls">
            <button type="button" onClick={() => onOpenList(result.list)}>
              Open list
            </button>
            <button type="button" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit}>
          <p>Paste a list copied as text from the app.</p>
          <textarea
            className="import-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={16}
            required
          />
          {error && <p className="error">{error}</p>}
          <div className="inline-controls">
            <button type="submit" disabled={busy || !text.trim()}>
              {busy ? 'Importing…' : 'Import'}
            </button>
            <button type="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </dialog>
  )
}

export default ImportListDialog
