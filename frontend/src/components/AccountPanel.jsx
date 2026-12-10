import { useEffect, useState } from 'react'
import {
  addAccount,
  changeMyPassword,
  getMe,
  listAccounts,
  removeAccount,
  setAccountAdmin,
  setAccountPassword,
} from '../api'
import ConfirmDialog from './ConfirmDialog'
import Field from './Field'
import { DeleteButton } from './IconButtons'

// The site's logins (nginx's basic auth in production; see
// backend/app/services/accounts.py): your own password, and - for admins -
// everyone's logins. Changes are live on the next request.
function AccountPanel() {
  const [me, setMe] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    getMe()
      .then(setMe)
      .catch((err) => setError(err.message))
  }, [])

  if (error) return <section><h2>Account</h2><p className="error">{error}</p></section>
  if (!me) return null
  if (!me.enabled) {
    return (
      <section>
        <h2>Account</h2>
        <p className="hint">
          There are no logins to manage here. They're the production site's password
          (see docs/deploy.md).
        </p>
      </section>
    )
  }
  return (
    <section>
      <h2>Account</h2>
      <p>
        Logged in as <strong>{me.name}</strong>
        {me.admin && ' (admin)'}
      </p>
      <OwnPassword />
      {me.admin && <Logins me={me.name} />}
    </section>
  )
}

function OwnPassword() {
  const [password, setPassword] = useState('')
  const [again, setAgain] = useState('')
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    setMessage(null)
    if (password !== again) {
      setError("The passwords don't match.")
      return
    }
    try {
      await changeMyPassword(password)
      setPassword('')
      setAgain('')
      setMessage('Password changed. Your browser will ask for the new one.')
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <form onSubmit={submit}>
      <h3>Change your password</h3>
      {error && <p className="error">{error}</p>}
      {message && <p className="hint">{message}</p>}
      <Field label="New password">
        <input
          type="password"
          autoComplete="new-password"
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </Field>
      <Field label="Again">
        <input
          type="password"
          autoComplete="new-password"
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          required
        />
      </Field>
      <button type="submit">Change Password</button>
    </form>
  )
}

function Logins({ me }) {
  const [accounts, setAccounts] = useState([])
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [admin, setAdmin] = useState(false)
  const [resetting, setResetting] = useState(null)
  const [resetPassword, setResetPassword] = useState('')
  const [removing, setRemoving] = useState(null)
  const [error, setError] = useState(null)

  const refresh = () => listAccounts().then(setAccounts).catch((err) => setError(err.message))

  useEffect(() => {
    refresh()
  }, [])

  const run = async (action) => {
    setError(null)
    try {
      await action()
      refresh()
      return true
    } catch (err) {
      setError(err.message)
      return false
    }
  }

  const add = async (e) => {
    e.preventDefault()
    const done = await run(() => addAccount({ name, password, admin }))
    if (done) {
      setName('')
      setPassword('')
      setAdmin(false)
    }
  }

  const reset = async (e) => {
    e.preventDefault()
    const done = await run(() => setAccountPassword(resetting, resetPassword))
    if (done) {
      setResetting(null)
      setResetPassword('')
    }
  }

  return (
    <>
      <h3>Logins</h3>
      {error && <p className="error">{error}</p>}
      <ul>
        {accounts.map((a) => (
          <li key={a.name}>
            <strong>{a.name}</strong>
            {a.name === me && ' (you)'}{' '}
            <label>
              <input
                type="checkbox"
                checked={a.admin}
                disabled={a.name === me}
                onChange={(e) => run(() => setAccountAdmin(a.name, e.target.checked))}
              />
              admin
            </label>{' '}
            {a.name !== me && (
              <>
                <button type="button" onClick={() => setResetting(a.name)}>
                  Set Password
                </button>
                <DeleteButton onClick={() => setRemoving(a.name)} />
              </>
            )}
            {resetting === a.name && (
              <form className="inline-controls" onSubmit={reset}>
                <input
                  type="password"
                  autoComplete="new-password"
                  placeholder={`New password for ${a.name}`}
                  minLength={8}
                  value={resetPassword}
                  onChange={(e) => setResetPassword(e.target.value)}
                  required
                  autoFocus
                />
                <button type="submit">Save</button>
                <button
                  type="button"
                  onClick={() => {
                    setResetting(null)
                    setResetPassword('')
                  }}
                >
                  Cancel
                </button>
              </form>
            )}
          </li>
        ))}
      </ul>

      <form onSubmit={add}>
        <h3>Add a login</h3>
        <Field label="Name">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            pattern="[A-Za-z0-9._\-]{1,64}"
            title="Letters, digits, '.', '_' or '-'"
            autoComplete="off"
            required
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            autoComplete="new-password"
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </Field>
        <label>
          <input type="checkbox" checked={admin} onChange={(e) => setAdmin(e.target.checked)} />
          Admin (can manage logins)
        </label>
        <button type="submit">Add Login</button>
      </form>

      <ConfirmDialog
        open={removing !== null}
        title="Remove login"
        message={`Remove ${removing}'s login? They won't be able to open the site.`}
        confirmLabel="Remove"
        onConfirm={async () => {
          const name = removing
          setRemoving(null)
          await run(() => removeAccount(name))
        }}
        onCancel={() => setRemoving(null)}
      />
    </>
  )
}

export default AccountPanel
