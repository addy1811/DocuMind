import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, Plus, Trash2, Sparkles, AlertCircle } from 'lucide-react'
import { askQuestion, clearChatHistory, getChatHistory, getErrorMessage } from '../api'
import MessageBubble from '../Components/MessageBubble'
import InputBar from '../Components/InputBar'
import './styles/ChatPage.css'

const DETAILS_KEY = 'dm-details'
const readDetailsFlag = () => {
  try { return localStorage.getItem(DETAILS_KEY) === '1' } catch { return false }
}

// each saved exchange becomes a question bubble and an answer bubble
const toMessages = (history) => history.flatMap((h) => [
  { id: `${h.id}_q`, role: 'user', content: h.question, timestamp: h.timestamp },
  { id: `${h.id}_a`, role: 'ai',   content: h.answer,   timestamp: h.timestamp },
])


export default function ChatPage({ docId }) {
  const navigate = useNavigate()
  const [docName, setDocName]         = useState('')
  const [messages, setMessages]       = useState([])
  const [status, setStatus]           = useState('loading')     
  const [loading, setLoading]         = useState(false)         
  const [error, setError]             = useState(null)
  const [showDetails, setShowDetails] = useState(readDetailsFlag)
  const [openedAt]                    = useState(() => new Date().toISOString())
  const bottomRef                     = useRef(null)

  useEffect(() => {
    let alive = true
    getChatHistory(docId)
      .then((data) => {
        if (!alive) return
        setDocName(data.filename)
        setMessages(toMessages(data.chat_history))
        setStatus('ready')
      })
      .catch((err) => {
        if (!alive) return
        setStatus(err.response?.status === 404 ? 'missing' : 'failed')
        setError(getErrorMessage(err))
      })
    return () => { alive = false }
  }, [docId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const toggleDetails = () => {
    setShowDetails((v) => {
      try { localStorage.setItem(DETAILS_KEY, v ? '0' : '1') } catch {}
      return !v
    })
  }

  const handleSend = async (question) => {
    const t = Date.now()
    setMessages((prev) => [...prev, { id: `${t}_q`, role: 'user', content: question, timestamp: new Date(t).toISOString() }])
    setLoading(true)
    setError(null)
    try {
      const data = await askQuestion(docId, question)
      setMessages((prev) => [...prev, {
        id: `${t}_a`, role: 'ai', content: data.answer, timestamp: new Date().toISOString(),
        meta: {
          model: data.model, route: data.route, steps: data.steps, tools: data.tools_used,
          cached: data.cached, blocked: data.blocked, cost: data.usage?.cost_usd,
        },
      }])
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const handleClear = async () => {
    if (!window.confirm('Clear the whole conversation for this document?')) return
    try {
      await clearChatHistory(docId)
      setMessages([])
      setError(null)
    } catch (err) {
      setError(getErrorMessage(err, 'We could not clear the conversation.'))
    }
  }

  if (status === 'loading') {
    return (
      <div className="chat chat--center">
        <span className="animate-spin-slow chat__spinner" />
      </div>
    )
  }

  if (status !== 'ready') {
    return (
      <div className="chat chat--center">
        <h1 className="chat__problem-title">{status === 'missing' ? 'Document not found' : 'We could not open this document'}</h1>
        <p className="chat__problem-text">
          {status === 'missing' ? 'It may have been deleted, or it belongs to a different account.' : error}
        </p>
        <div className="chat__problem-actions">
          {status === 'failed' && <button className="btn btn-outline" onClick={() => window.location.reload()}>Try again</button>}
          <button className="btn btn-primary" onClick={() => navigate('/app')}>Back to my documents</button>
        </div>
      </div>
    )
  }

  const welcome = {
    id: 'welcome', role: 'ai', timestamp: openedAt,
    content: `Ask me anything about **${docName}**. I answer only from this document, and every fact in my answer comes with the page it was found on.`,
  }
  const visible = messages.length ? messages : [welcome]

  return (
    <div className="chat">
      <div className="chat__head">
        <button className="btn btn-outline icon-btn" onClick={() => navigate('/app')} aria-label="Back to my documents"><ArrowLeft size={18} /></button>

        <div className="chat__heading">
          <p className="chat__doc">{docName}</p>
          <p className="chat__subtitle">Answers come only from this document</p>
        </div>

        <label className="chat__details-toggle" title="Show the model, route and cost for each answer">
          <input type="checkbox" checked={showDetails} onChange={toggleDetails} /> <span className="chat__details-text">Details</span>
        </label>
        <button className="btn btn-outline chat__head-btn" onClick={handleClear}><Trash2 size={14} /> Clear</button>
        <button className="btn btn-primary chat__head-btn" onClick={() => navigate('/app')}><Plus size={14} /> New document</button>
      </div>

      <div className="chat__feed">
        {visible.map((msg) => <MessageBubble key={msg.id} message={msg} showDetails={showDetails} />)}

        {loading && (
          <div className="chat__typing-row" aria-live="polite" aria-label="DocuMind is writing an answer">
            <div className="chat__typing-avatar"><Sparkles size={16} /></div>
            <div className="chat__typing">
              {[0, 1, 2].map((i) => <div key={i} className="chat__dot" style={{ animationDelay: `${i * 0.2}s` }} />)}
            </div>
          </div>
        )}

        {error && <div role="alert" className="alert chat__error"><AlertCircle size={16} /> {error}</div>}
        <div ref={bottomRef} />
      </div>

      <InputBar onSend={handleSend} disabled={loading} />
    </div>
  )
}