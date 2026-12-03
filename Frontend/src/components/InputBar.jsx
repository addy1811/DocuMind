import { useState, useRef } from 'react'
import { ArrowUp } from 'lucide-react'
import './styles/InputBar.css'

export default function InputBar({ onSend, disabled }) {
  const [value, setValue] = useState('')
  const textareaRef = useRef(null)
  const ready = Boolean(value.trim()) && !disabled

  const handleSend = () => {
    if (!ready) return
    onSend(value.trim())
    setValue('')
    textareaRef.current.style.height = 'auto'
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleInput = (e) => {
    setValue(e.target.value)
    e.target.style.height = 'auto'
    e.target.style.height = Math.min(e.target.scrollHeight, 140) + 'px'
  }

  return (
    <div className="inputbar">
      <div className={`inputbar__box${value ? ' inputbar__box--active' : ''}`}>
        <textarea
          ref={textareaRef}
          className="inputbar__field"
          value={value}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question about this document"
          aria-label="Your question"
          disabled={disabled}
          rows={1}
        />
        <button className={`inputbar__send${ready ? ' inputbar__send--ready' : ''}`} onClick={handleSend} disabled={!ready} aria-label="Send question">
          {disabled ? <span className="animate-spin-slow inputbar__spinner" /> : <ArrowUp size={18} />}
        </button>
      </div>
      <p className="inputbar__hint">Press Enter to send, Shift+Enter for a new line</p>
    </div>
  )
}