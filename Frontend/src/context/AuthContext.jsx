import { createContext, useContext, useState, useEffect } from 'react'
import * as api from '../api'

const AuthContext = createContext(null)

function captureOAuthToken() {
  if (window.location.pathname !== '/app') return
  const params = new URLSearchParams(window.location.search)
  const token = params.get('token')
  if (!token) return
  api.setToken(token)
  params.delete('token')
  const qs = params.toString()
  window.history.replaceState({}, '', window.location.pathname + (qs ? `?${qs}` : ''))
}
captureOAuthToken()

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(() => Boolean(api.getToken()))

  useEffect(() => {
    if (!api.getToken()) return
    let alive = true
    api.getMe()
      .then((u) => { if (alive) setUser(u) })
      .catch(() => { })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])

  useEffect(() => {
    const onUnauthorized = () => setUser(null)
    window.addEventListener('dm:unauthorized', onUnauthorized)
    return () => window.removeEventListener('dm:unauthorized', onUnauthorized)
  }, [])

  const startSession = (data) => {
    api.setToken(data.access_token)
    setUser(data.user)
  }

  const login = async (email, password) => startSession(await api.loginUser(email, password))
  const register = async (name, email, password) => startSession(await api.registerUser(name, email, password))

  const updateUser = (u) => setUser(u)

  const logout = () => {
    api.clearToken()
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)