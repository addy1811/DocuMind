import { useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Sparkles, UserRound } from 'lucide-react'
import { linkCitations, citedPages } from '../lib/citations'
import './styles/MessageBubble.css'

const MD_COMPONENTS = {
  a: ({ href, children }) =>
    href === '#cite'
      ? <span className="cite">{children}</span>
      : <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
  table: ({ children }) => <div className="md-table-wrap"><table>{children}</table></div>,
}

function Details({ meta }) {
  const parts = [
    meta.model,
    meta.route && `${meta.route} route`,
    meta.steps != null && `${meta.steps} step${meta.steps === 1 ? '' : 's'}`,
    meta.tools?.length ? `tools: ${[...new Set(meta.tools)].join(', ')}` : null,
    meta.cost != null && `$${Number(meta.cost).toFixed(4)}`,
    meta.cached && 'from cache',
    meta.blocked && 'blocked by input guard',
  ].filter(Boolean)
  return <div className="msg__details">{parts.join(' · ')}</div>
}

export default function MessageBubble({ message, showDetails = false }) {
  const isUser = message.role === 'user'
  const side = isUser ? 'user' : 'ai'
  const linked = useMemo(() => (isUser ? '' : linkCitations(message.content)), [isUser, message.content])
  const pages = useMemo(() => (isUser ? [] : citedPages(message.content)), [isUser, message.content])

  return (
    <div className={`msg msg--${side} animate-slide-in`}>
      {!isUser && <div className="msg__avatar msg__avatar--ai"><Sparkles size={16} /></div>}

      <div className={`msg__bubble msg__bubble--${side}`}>
        {isUser ? (
          <div className="msg__text">{message.content}</div>
        ) : (
          <div className="md">
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD_COMPONENTS}>{linked}</ReactMarkdown>
          </div>
        )}

        {pages.length > 0 && (
          <div className="msg__sources" data-testid="sources">
            <span>Sources</span>
            {pages.map((p) => <span key={p} className="cite">p. {p}</span>)}
          </div>
        )}

        {showDetails && message.meta && <Details meta={message.meta} />}

        <div className="msg__time">
          {new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </div>
      </div>

      {isUser && <div className="msg__avatar msg__avatar--user"><UserRound size={16} /></div>}
    </div>
  )
}