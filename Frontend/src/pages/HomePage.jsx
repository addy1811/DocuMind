import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadDocument, getErrorMessage } from '../api'
import UploadBox from '../components/UploadBox'
import DocumentList from '../components/DocumentList'
import ProfileMenu from '../components/ProfileMenu'
import ThemeToggle from '../components/ThemeToggle'
import Logo from '../components/Logo'
import './styles/HomePage.css'

export default function HomePage() {
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)
  const [progress, setProgress] = useState(0)
  const navigate = useNavigate()

  const handleUpload = async (file, validationError) => {
    if (validationError) { setError(validationError); return }
    if (!file) return
    setUploading(true); setError(null)
    const interval = setInterval(() => setProgress((p) => Math.min(p + 8, 85)), 200)
    try {
      const data = await uploadDocument(file)
      clearInterval(interval)
      setProgress(100)
      setTimeout(() => navigate(`/chat/${data.doc_id}`), 400)
    } catch (err) {
      clearInterval(interval)
      setProgress(0)
      setError(getErrorMessage(err, 'The upload failed. Please try again.'))
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="home">
      <header className="home__header">
        <Logo />
        <div className="home__tools">
          <ThemeToggle />
          <ProfileMenu />
        </div>
      </header>

      <div className="home__intro animate-fade-up">
        <h1 className="display home__title">Chat with<br /><em>your documents.</em></h1>
        <p className="lead home__lead">Upload a PDF and ask anything. Every answer comes from your document and cites its page.</p>
      </div>

      <div className="home__upload animate-fade-up delay-200">
        <UploadBox onUpload={handleUpload} uploading={uploading} progress={progress} error={error} />
      </div>

      <div className="home__docs">
        <DocumentList onOpen={(id) => navigate(`/chat/${id}`)} />
      </div>
    </div>
  )
}