import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { getErrorMessage } from '../services/api'
import logo from '../../../logo.webp'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [passwordVisible, setPasswordVisible] = useState(false)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setIsSubmitting(true)
    try {
      const user = await login(email, password)
      const dashboard = { MANAGER: '/manager', HR: '/hr', EMPLOYEE: '/employee' }[user.role]
      navigate(dashboard, { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="login-layout">
      <section aria-labelledby="login-title" className="card login-card">
        <div className="card-body">
          <div className="login-brand">
            <span className="login-logo-container">
              <img className="login-logo" src={logo} alt="MOURI Tech" />
            </span>
          </div>
          <h1 id="login-title">Employee Leave Management System</h1>
          <p className="text-secondary mb-4">Sign in with your work account.</p>
          {error && <div className="alert alert-danger" role="alert">{error}</div>}
          <form onSubmit={handleSubmit}>
            <div className="mb-3">
              <label className="form-label" htmlFor="email">Email address</label>
              <input
                autoComplete="username"
                className="form-control form-control-lg"
                id="email"
                name="email"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </div>
            <div className="mb-4">
              <label className="form-label" htmlFor="password">Password</label>
              <div className="password-input-wrap">
                <input
                  autoComplete="current-password"
                  className="form-control form-control-lg"
                  id="password"
                  name="password"
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type={passwordVisible ? 'text' : 'password'}
                  value={password}
                />
                <button
                  aria-label={passwordVisible ? 'Hide password' : 'Show password'}
                  className="password-visibility"
                  onClick={() => setPasswordVisible((visible) => !visible)}
                  type="button"
                >
                  <svg aria-hidden="true" fill="none" viewBox="0 0 20 20">
                    <path d="M1.7 10s3-5 8.3-5 8.3 5 8.3 5-3 5-8.3 5-8.3-5-8.3-5Z" stroke="currentColor" strokeWidth="1.5" />
                    <circle cx="10" cy="10" r="2.2" stroke="currentColor" strokeWidth="1.5" />
                    {passwordVisible && <path d="m3 3 14 14" stroke="currentColor" strokeWidth="1.5" />}
                  </svg>
                </button>
              </div>
            </div>
            <button className="btn btn-primary btn-lg w-100" disabled={isSubmitting} type="submit">
              {isSubmitting && <span aria-hidden="true" className="spinner-border spinner-border-sm me-2" />}
              {isSubmitting ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </section>
    </div>
  )
}
