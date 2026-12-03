import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { AlertCircle, Check, FileText } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getErrorMessage } from '../api'
import Logo from '../components/Logo'
import ThemeToggle from '../components/ThemeToggle'
import GoogleIcon from '../components/GoogleIcon'
import './styles/SignupPage.css'

const POINTS = [
  'Upload PDFs up to 16 MB',
  'Semantic search that understands meaning',
  'Private by default: your data stays yours',
  'Free plan, no credit card required',
]
const FIELDS = [
  { key: 'name', label: 'Full name', type: 'text', auto: 'name' },
  { key: 'email', label: 'Email', type: 'email', auto: 'email' },
  { key: 'password', label: 'Password', type: 'password', auto: 'new-password' },
  { key: 'confirm', label: 'Confirm password', type: 'password', auto: 'new-password' },
]

export default function SignupPage() {
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const { register } = useAuth()
  const navigate = useNavigate()
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!form.name || !form.email || !form.password) { setError('Please complete all fields.'); return }
    if (form.name.trim().length < 2) { setError('Your name must be at least 2 characters.'); return }
    if (form.password.length < 8) { setError('Your password must be at least 8 characters.'); return }
    if (form.password !== form.confirm) { setError('The passwords do not match.'); return }
    setLoading(true); setError(null)
    try {
      await register(form.name.trim(), form.email.trim(), form.password)
      navigate('/app')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="signup">
      <aside className="signup__aside glass">
        <div className="signup__brand"><Logo onClick={() => navigate('/')} /></div>
        <h2 className="display signup__headline">Your documents,<br /><em>finally answerable.</em></h2>
        <div className="signup__points">
          {POINTS.map((p) => (
            <div key={p} className="signup__point">
              <span className="signup__tick"><Check size={12} strokeWidth={2.5} /></span>
              {p}
            </div>
          ))}
        </div>
        <div className="signup__preview panel" aria-hidden="true">
          <div className="eyebrow signup__preview-title"><FileText size={12} /> contract.pdf</div>
          {[100, 80, 95, 65].map((w, i) => <div key={i} className={`signup__line${i === 2 ? ' signup__line--hot' : ''}`} style={{ width: `${w}%` }} />)}
          <div className="signup__preview-q">“Summarise the termination clause”</div>
        </div>
      </aside>

      <main className="signup__main glass">
        <div className="signup__theme"><ThemeToggle /></div>
        <h1 className="display signup__title">Create your account</h1>

        <button type="button" className="btn btn-outline btn-lg btn-block" onClick={() => { window.location.href = '/api/auth/google' }}>
          <GoogleIcon /> Sign up with Google
        </button>
        <div className="divider">or use your email</div>

        <form onSubmit={handleSubmit} noValidate>
          {error && <div className="alert signup__error" role="alert"><AlertCircle size={16} /> {error}</div>}
          {FIELDS.map(({ key, label, type, auto }) => (
            <div className="field" key={key}>
              <label className="label" htmlFor={`s-${key}`}>{label}</label>
              <input id={`s-${key}`} type={type} className="input" value={form[key]} onChange={set(key)} autoComplete={auto} />
            </div>
          ))}
          <p className="signup__terms">By creating an account you agree to the Terms of Service and Privacy Policy.</p>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading}>{loading ? 'Creating account…' : 'Create account'}</button>
        </form>

        <p className="signup__switch">Already have an account? <Link to="/login" className="link">Sign in</Link></p>
      </main>
    </div>
  )
}