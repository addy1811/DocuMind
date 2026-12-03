import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Menu, X } from 'lucide-react'
import Logo from '../components/Logo'
import ThemeToggle from '../components/ThemeToggle'
import './styles/Navbar.css'

const LINKS = [
  { id: 'features', label: 'Features' },
  { id: 'testimonials', label: 'Customers' },
  { id: 'pricing', label: 'Pricing' },
  { id: 'contact', label: 'Contact' },
]

export default function Navbar() {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()

  const go = (id) => {
    setOpen(false)
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
  }

  return (
    <>
      <nav className="navbar" aria-label="Main">
        <div className="navbar__inner">
          <div className="navbar__logo"><Logo onClick={() => navigate('/')} /></div>

          <div className="navbar__links">
            {LINKS.map(({ id, label }) => (
              <button key={id} className="navbar__link" onClick={() => go(id)}>{label}</button>
            ))}
          </div>

          <div className="navbar__actions">
            <ThemeToggle />
            <button className="btn btn-ghost navbar__desktop-only" onClick={() => navigate('/login')}>Sign in</button>
            <button className="btn btn-primary navbar__desktop-only" onClick={() => navigate('/signup')}>Get started</button>
            <button className="btn btn-outline icon-btn navbar__menu-btn" onClick={() => setOpen((o) => !o)}
                    aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open}>
              {open ? <X size={18} /> : <Menu size={18} />}
            </button>
          </div>
        </div>
      </nav>

      {open && (
        <div className="navbar-drawer glass">
          {LINKS.map(({ id, label }) => (
            <button key={id} className="navbar-drawer__link" onClick={() => go(id)}>{label}</button>
          ))}
          <div className="navbar-drawer__cta">
            <button className="btn btn-outline btn-lg" onClick={() => navigate('/login')}>Sign in</button>
            <button className="btn btn-primary btn-lg" onClick={() => navigate('/signup')}>Get started</button>
          </div>
        </div>
      )}
    </>
  )
}