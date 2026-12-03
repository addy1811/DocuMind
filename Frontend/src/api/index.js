import axios from 'axios'

/* ── token storage ── */
const TOKEN_KEY = 'dm-token'

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export const setToken = (token) => {
  try { localStorage.setItem(TOKEN_KEY, token) } catch { /* storage blocked: session lasts until refresh */ }
}
export const clearToken = () => {
  try { localStorage.removeItem(TOKEN_KEY) } catch { /* nothing to clear */ }
}

/* ── axios instance ── */
const api = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

// every request carries the login token
api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// a 401 anywhere except login/register means the token is missing, expired or invalid
const AUTH_PATHS = ['/auth/login', '/auth/register']
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const url = err.config?.url || ''
    if (err.response?.status === 401 && !AUTH_PATHS.some((p) => url.startsWith(p))) {
      clearToken()
      window.dispatchEvent(new Event('dm:unauthorized'))
    }
    return Promise.reject(err)
  }
)

/* ── readable error text (FastAPI sends detail as a string, or a list for 422) ── */
export function getErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  if (!err?.response) return 'Cannot reach the server. Please check your connection and try again.'
  const detail = err.response.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) return detail[0]?.msg || fallback
  return fallback
}

/* ── auth ── */
export const registerUser = async (name, email, password) => {
  const res = await api.post('/auth/register', { name, email, password })
  return res.data
}

export const loginUser = async (email, password) => {
  const res = await api.post('/auth/login', { email, password })
  return res.data
}

export const getMe = async () => {
  const res = await api.get('/auth/me')
  return res.data
}

/* ── profile ── */
export const updateProfile = async (name) => {
  const res = await api.patch('/auth/me', { name })
  return res.data
}

export const uploadAvatar = async (file) => {
  const formData = new FormData()
  formData.append('file', file)
  const res = await api.post('/auth/me/avatar', formData)
  return res.data
}

export const removeAvatar = async () => {
  const res = await api.delete('/auth/me/avatar')
  return res.data
}

/* ── documents ── */
export const uploadDocument = async (file) => {
  const formData = new FormData()
  formData.append('file', file)
  // no manual Content-Type: the browser must add the multipart boundary itself
  const res = await api.post('/doc/upload', formData)
  return res.data
}

export const listDocument = async () => {
  const res = await api.get('/doc/')
  return res.data
}

export const deleteDocument = async (docId) => {
  const res = await api.delete(`/doc/${docId}`)
  return res.data
}

/* ── chat ── */
export const askQuestion = async (docId, question) => {
  const res = await api.post('/chat/ask', { doc_id: docId, question })
  return res.data
}

export const getChatHistory = async (docId) => {
  const res = await api.get(`/chat/history/${docId}`)
  return res.data
}

export const clearChatHistory = async (docId) => {
  const res = await api.delete(`/chat/history/${docId}`)
  return res.data
}

export const healthCheck = async () => {
  const res = await api.get('/health')
  return res.data
}