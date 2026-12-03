import { useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowUp } from 'lucide-react'
import '../styles/Hero.css'

const MESSAGES = [
  { role: 'user', text: 'What is the penalty for theft under Section 379?' },
  { role: 'ai', text: 'Imprisonment of up to three years, a fine, or both (p.\u00a041).' },
  { role: 'user', text: 'Summarise the termination clause.' },
]

function ChatMock() {
  return (
    <div className="mock panel" aria-hidden="true">
      <div className="mock__bar">
        {[0, 1, 2].map((i) => <span key={i} className="mock__dot" />)}
        <span className="mock__file">contract.pdf</span>
      </div>

      <div className="mock__body">
        {MESSAGES.map((m, i) => <div key={i} className={`mock__msg mock__msg--${m.role}`}>{m.text}</div>)}
        <div className="mock__typing">
          {[0, 1, 2].map((i) => <span key={i} className="mock__typing-dot" style={{ animationDelay: `${i * 0.2}s` }} />)}
        </div>
      </div>

      <div className="mock__input">
        <div className="mock__field">Ask a question about this document</div>
        <div className="mock__send"><ArrowUp size={16} /></div>
      </div>
    </div>
  )
}

export default function Hero() {
  const navigate = useNavigate()
  return (
    <section className="hero">
      <div className="hero__scrim" />
      <div className="container hero__container">
        <div className="hero__grid">
          <div className="dm-reveal">
            <h1 className="display hero__title">Ask your documents.<br /><em>Get cited answers.</em></h1>
            <p className="lead hero__lead">
              Upload a PDF and ask questions in plain language. DocuMind answers only from your document and cites the page for every fact, so you can verify it in seconds.
            </p>
            <div className="hero__actions">
              <button className="btn btn-primary btn-lg" onClick={() => navigate('/signup')}>Start for free <ArrowRight size={16} /></button>
              <button className="btn btn-outline btn-lg" onClick={() => document.getElementById('features')?.scrollIntoView({ behavior: 'smooth' })}>See how it works</button>
            </div>
          </div>
          <div className="hero__visual dm-reveal"><ChatMock /></div>
        </div>
      </div>
    </section>
  )
}