import { useEffect, useRef } from 'react'
import { Sparkles, AlertCircle } from 'lucide-react'
import MessageBubble from '../components/MessageBubble'
import './styles/ChatWindow.css'

export default function ChatWindow({ messages, loading, error }) {
  const bottomRef = useRef(null)
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, loading])

  return (
    <div className="chatwin">
      {messages.length === 0 && !loading && (
        <div className="chatwin__empty">
          <Sparkles size={32} strokeWidth={1.5} />
          <h2 className="chatwin__empty-title">Ask anything about your document</h2>
          <p className="chatwin__empty-text">Answers are drawn only from the document you uploaded.</p>
        </div>
      )}

      {messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)}

      {loading && (
        <div className="chatwin__typing-row">
          <div className="chatwin__avatar"><Sparkles size={16} /></div>
          <div className="chatwin__typing">
            {[0, 1, 2].map((i) => <div key={i} className="chatwin__dot" style={{ animationDelay: `${i * 0.2}s` }} />)}
          </div>
        </div>
      )}

      {error && <div className="alert chatwin__error" role="alert"><AlertCircle size={16} /> {error}</div>}
      <div ref={bottomRef} />
    </div>
  )
}