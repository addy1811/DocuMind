import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, Camera, Trash2, Check } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { updateProfile, uploadAvatar, removeAvatar, getErrorMessage } from '../api'
import Avatar from '../components/Avatar'
import ThemeToggle from '../components/ThemeToggle'
import './styles/ProfilePage.css'

const MAX_KB = 2048
const TYPES = ['image/png', 'image/jpeg', 'image/webp']

export default function ProfilePage() {
  const { user, updateUser } = useAuth()
  const navigate = useNavigate()
  const fileRef = useRef(null)
  const [name, setName] = useState(user?.name || '')
  const [busy, setBusy] = useState(null)        
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(null)

  const cleaned = name.split(/\s+/).filter(Boolean).join(' ')
  const nameChanged = cleaned !== user?.name
  const nameValid = cleaned.length >= 2 && cleaned.length <= 100

  const run = async (kind, task, done) => {
    setBusy(kind); setError(null); setSaved(null)
    try { updateUser(await task()); setSaved(done) }
    catch (err) { setError(getErrorMessage(err, 'Could not save your changes. Please try again.')) }
    finally { setBusy(null) }
  }

  const saveName = (e) => {
    e.preventDefault()
    if (!nameValid || !nameChanged) return
    run('name', () => updateProfile(cleaned), 'Your name has been updated.').then(() => setName(cleaned))
  }

  const pickFile = (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''                           
    if (!file) return
    if (!TYPES.includes(file.type)) { setError('Please choose a PNG, JPEG or WebP image.'); setSaved(null); return }
    if (file.size > MAX_KB * 1024) { setError(`The picture must be smaller than ${MAX_KB / 1024} MB.`); setSaved(null); return }
    run('photo', () => uploadAvatar(file), 'Your profile picture has been updated.')
  }

  const hasPicture = Boolean(user?.avatar_url)

  return (
    <div className="profile">
      <header className="profile__bar">
        <button className="btn btn-outline" onClick={() => navigate('/app')}><ArrowLeft size={16} /> Back to documents</button>
        <ThemeToggle />
      </header>

      <main className="profile__card panel animate-fade-up">
        <p className="eyebrow profile__eyebrow">Account</p>
        <h1 className="display profile__title">Your profile</h1>
        <p className="profile__lead">Update how your name and picture appear in DocuMind.</p>

        {error && <div className="alert profile__alert" role="alert">{error}</div>}
        {saved && <div className="notice profile__notice" role="status"><Check size={16} /> {saved}</div>}

        <section className="profile__picture" aria-labelledby="pic-h">
          <Avatar user={user} size={84} />
          <div>
            <h2 id="pic-h" className="profile__picture-title">Profile picture</h2>
            <p className="profile__picture-hint">PNG, JPEG or WebP, up to 2 MB.</p>
            <div className="profile__picture-actions">
              <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={pickFile} />
              <button className="btn btn-primary" disabled={busy !== null} onClick={() => fileRef.current?.click()}>
                <Camera size={16} /> {busy === 'photo' ? 'Uploading…' : hasPicture ? 'Change picture' : 'Upload picture'}
              </button>
              {hasPicture && (
                <button className="btn btn-outline" disabled={busy !== null} onClick={() => run('photo', removeAvatar, 'Your profile picture has been removed.')}>
                  <Trash2 size={16} /> Remove
                </button>
              )}
            </div>
          </div>
        </section>

        <form onSubmit={saveName} noValidate>
          <div className="field">
            <label className="label" htmlFor="p-name">Full name</label>
            <input id="p-name" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} autoComplete="name" />
            {!nameValid && name !== '' && <p className="profile__field-error">Use between 2 and 100 characters.</p>}
          </div>
          <div className="field">
            <label className="label" htmlFor="p-email">Email</label>
            <input id="p-email" className="input profile__readonly" value={user?.email || ''} readOnly disabled />
            <p className="profile__field-hint">Your email address is used to sign in and cannot be changed here.</p>
          </div>
          <button type="submit" className="btn btn-primary btn-lg" disabled={busy !== null || !nameChanged || !nameValid}>
            {busy === 'name' ? 'Saving…' : 'Save changes'}
          </button>
        </form>
      </main>
    </div>
  )
}