import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import api, { getErrorMessage } from '../services/api'

const initialPasswords = {
  current_password: '',
  new_password: '',
  confirm_password: '',
}

function passwordStrength(password) {
  if (!password) return 0
  return [
    password.length >= 8,
    password.length >= 12,
    /[a-z]/.test(password) && /[A-Z]/.test(password),
    /\d/.test(password),
    /[^a-zA-Z0-9]/.test(password),
  ].filter(Boolean).length
}

export default function ChangePasswordModal({ onClose }) {
  const navigate = useNavigate()
  const { clearUser } = useAuth()
  const [passwords, setPasswords] = useState(initialPasswords)
  const [visible, setVisible] = useState({})
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const strength = passwordStrength(passwords.new_password)

  useEffect(() => {
    function closeOnEscape(event) {
      if (event.key === 'Escape' && !busy) onClose()
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [busy, onClose])

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (passwords.new_password !== passwords.confirm_password) {
      setError('The new password and confirmation do not match.')
      return
    }
    if (passwords.new_password === passwords.current_password) {
      setError('Choose a new password that is different from your current password.')
      return
    }
    setBusy(true)
    try {
      await api.post('/auth/change-password', {
        current_password: passwords.current_password,
        new_password: passwords.new_password,
      })
      setSuccess('Password changed. Redirecting you to sign in…')
      window.setTimeout(() => {
        clearUser()
        navigate('/login', { replace: true })
      }, 900)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
      setBusy(false)
    }
  }

  function update(field, value) {
    setPasswords((current) => ({ ...current, [field]: value }))
  }

  return (
    <div
      className="account-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose()
      }}
    >
      <section
        aria-labelledby="change-password-title"
        aria-modal="true"
        className="account-modal"
        role="dialog"
      >
        <div className="account-modal-header">
          <div>
            <span className="eyebrow">ACCOUNT SECURITY</span>
            <h2 id="change-password-title">Change password</h2>
          </div>
          <button
            aria-label="Close change password dialog"
            className="sidebar-toggle"
            disabled={busy}
            onClick={onClose}
            type="button"
          >
            ×
          </button>
        </div>
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        {success && <div className="alert alert-success" role="status">{success}</div>}
        <form onSubmit={submit}>
          {[
            ['current_password', 'Current password', 'current-password'],
            ['new_password', 'New password', 'new-password'],
            ['confirm_password', 'Confirm new password', 'new-password'],
          ].map(([field, label, autocomplete]) => (
            <div className="mb-3" key={field}>
              <label className="form-label" htmlFor={field}>{label}</label>
              <div className="password-input-wrap">
                <input
                  autoFocus={field === 'current_password'}
                  autoComplete={autocomplete}
                  className="form-control"
                  disabled={busy}
                  id={field}
                  minLength={field === 'current_password' ? undefined : 8}
                  onChange={(event) => update(field, event.target.value)}
                  required
                  type={visible[field] ? 'text' : 'password'}
                  value={passwords[field]}
                />
                <button
                  aria-label={`${visible[field] ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
                  className="password-visibility"
                  onClick={() => setVisible((current) => ({ ...current, [field]: !current[field] }))}
                  type="button"
                >
                  {visible[field] ? 'Hide' : 'Show'}
                </button>
              </div>
              {field === 'new_password' && (
                <div
                  aria-label="Password strength"
                  aria-valuemax="5"
                  aria-valuemin="0"
                  aria-valuenow={strength}
                  className="password-strength"
                  role="progressbar"
                >
                  <div className="password-strength-track">
                    <span className={`strength-${strength}`} />
                  </div>
                  <small>
                    {passwords.new_password.length < 8
                      ? 'Use at least 8 characters.'
                      : strength < 3
                        ? 'Password strength: weak'
                        : strength < 4
                          ? 'Password strength: fair'
                          : 'Password strength: strong'}
                  </small>
                </div>
              )}
            </div>
          ))}
          <div className="d-flex justify-content-end gap-2">
            <button className="btn btn-outline-secondary" disabled={busy} onClick={onClose} type="button">
              Cancel
            </button>
            <button className="btn btn-primary" disabled={busy} type="submit">
              {busy ? 'Updating…' : 'Update password'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
