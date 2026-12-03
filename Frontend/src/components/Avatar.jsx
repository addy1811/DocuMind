import { useState } from 'react'
import './styles/Avatar.css'

export function initials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return '?'
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

export default function Avatar({ user, size = 36 }) {
  const [failedUrl, setFailedUrl] = useState(null)
  const box = { width: size, height: size }      
  if (user?.avatar_url && failedUrl !== user.avatar_url) {
    return <img className="avatar avatar--photo" src={user.avatar_url} alt="" referrerPolicy="no-referrer" onError={() => setFailedUrl(user.avatar_url)} style={box} />
  }
  return <span className="avatar avatar--initials" aria-hidden="true" style={{ ...box, fontSize: size * 0.38 }}>{initials(user?.name)}</span>
}