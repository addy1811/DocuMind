import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronDown, LogOut, UserRound } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import Avatar from '../components/Avatar'
import './styles/ProfileMenu.css'

export default function ProfileMenu() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const wrap = useRef(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e) => { if (!wrap.current?.contains(e.target)) setOpen(false) }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('pointerdown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])

  const viewProfile = () => { setOpen(false); navigate('/profile') }
  const signOut = () => { setOpen(false); logout(); navigate('/login') }

  return (
    <div ref={wrap} className="profile-menu">
      <button type="button" className="profile-menu__trigger" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} aria-label="Account menu">
        <Avatar user={user} size={34} />
        <ChevronDown size={15} className={`profile-menu__chevron${open ? ' profile-menu__chevron--open' : ''}`} />
      </button>

      {open && (
        <div className="profile-menu__popup" role="menu">
          <div className="profile-menu__head">
            <p className="profile-menu__name">{user?.name}</p>
            <p className="profile-menu__email">{user?.email}</p>
          </div>
          <button type="button" role="menuitem" className="profile-menu__item" onClick={viewProfile}><UserRound size={16} /> View profile</button>
          <button type="button" role="menuitem" className="profile-menu__item" onClick={signOut}><LogOut size={16} /> Log out</button>
        </div>
      )}
    </div>
  )
}