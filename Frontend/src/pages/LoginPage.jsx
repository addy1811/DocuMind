import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getErrorMessage } from '../api'
import Logo from '../components/Logo'
import ThemeToggle from '../components/ThemeToggle'
import GoogleIcon from '../components/GoogleIcon'
import './styles/LoginPage.css'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const { login } = useAuth()
  const navigate = useNavigate()

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!email || !password) { setError('Enter your email and password to continue.'); return }
    setLoading(true); setError(null)
    try {
      await login(email.trim(), password)
      navigate('/app')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth">
      <div className="auth__theme"><ThemeToggle /></div>

      <div className="auth__card panel">
        <div className="auth__head">
          <div className="auth__logo"><Logo onClick={() => navigate('/')} /></div>
          <h1 className="display auth__title">Welcome back</h1>
          <p className="auth__sub">Sign in to continue to your documents.</p>
        </div>

        <button type="button" className="btn btn-outline btn-lg btn-block" onClick={() => { window.location.href = '/api/auth/google' }}>
          <GoogleIcon /> Continue with Google
        </button>

        <div className="divider">or sign in with email</div>

        <form onSubmit={handleSubmit} noValidate>
          {error && <div className="alert auth__error" role="alert"><AlertCircle size={16} /> {error}</div>}
          <div className="field">
            <label className="label" htmlFor="l-email">Email</label>
            <input id="l-email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </div>
          <div className="field auth__submit-field">
            <label className="label" htmlFor="l-pass">Password</label>
            <input id="l-pass" type="password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </div>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading}>{loading ? 'Signing in…' : 'Sign in'}</button>
        </form>

        <p className="auth__switch">New to DocuMind? <Link to="/signup" className="link">Create an account</Link></p>
      </div>
    </div>
  )
}