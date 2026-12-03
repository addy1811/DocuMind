import { BrowserRouter, Routes, Route, Navigate, useParams, useLocation } from 'react-router-dom'
import { ThemeProvider, useTheme } from './context/themeContext'
import { AuthProvider, useAuth } from './context/AuthContext'
import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import SignupPage from './pages/SignupPage'
import HomePage from './pages/HomePage'
import ChatPage from './pages/ChatPage'
import ProfilePage from './pages/ProfilePage'
import HexBackground from './components/HexBackground'
import './App.css'

function FullScreenLoader() {
  return (
    <div className="app-loader">
      <span className="animate-spin-slow app-loader__spinner" />
    </div>
  )
}

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <FullScreenLoader />
  if (!user) return <Navigate to="/login" replace />
  return children
}

function GuestRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <FullScreenLoader />
  if (user) return <Navigate to="/app" replace />
  return children
}


function hexLook(pathname) {
  if (pathname.startsWith('/chat')) return { intensity: 0.4, ripple: false }
  if (pathname.startsWith('/profile')) return { intensity: 0.5, ripple: false }
  if (pathname.startsWith('/app')) return { intensity: 0.8, ripple: true }
  return { intensity: 1, ripple: true }
}

function Shell({ children }) {
  const { theme } = useTheme()
  const { pathname } = useLocation()
  const { intensity, ripple } = hexLook(pathname)
  return (
    <>
      <HexBackground theme={theme} intensity={intensity} ripple={ripple} />
      <div className="app-shell">{children}</div>
    </>
  )
}

function ChatRoute() {
  const { docId } = useParams()
  return <ChatPage key={docId} docId={docId} />
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Shell>
          <Routes>
            <Route path="/"             element={<LandingPage />} />
            <Route path="/login"        element={<GuestRoute><LoginPage /></GuestRoute>} />
            <Route path="/signup"       element={<GuestRoute><SignupPage /></GuestRoute>} />
            <Route path="/app"          element={<ProtectedRoute><HomePage /></ProtectedRoute>} />
            <Route path="/profile"      element={<ProtectedRoute><ProfilePage /></ProtectedRoute>} />
            <Route path="/chat/:docId"  element={<ProtectedRoute><ChatRoute /></ProtectedRoute>} />
            <Route path="/chat"         element={<Navigate to="/app" replace />} />
            <Route path="*"             element={<Navigate to="/" replace />} />
          </Routes>
          </Shell>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  )
}