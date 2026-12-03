import { useEffect, useState } from 'react'
import { FileText, Trash2, Loader2, AlertCircle } from 'lucide-react'
import { listDocument, deleteDocument, getErrorMessage } from '../api'
import './styles/DocumentList.css'

export default function DocumentList({ onOpen }) {
  const [docs, setDocs] = useState(null)        
  const [error, setError] = useState(null)
  const [busyId, setBusyId] = useState(null)

  useEffect(() => {
    let alive = true
    listDocument()
      .then((data) => { if (alive) setDocs(data.documents) })
      .catch((err) => { if (!alive) return; setError(getErrorMessage(err, 'We could not load your documents.')); setDocs([]) })
    return () => { alive = false }
  }, [])

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.filename}" and its conversation? This cannot be undone.`)) return
    setBusyId(doc.doc_id); setError(null)
    try {
      await deleteDocument(doc.doc_id)
      setDocs((list) => list.filter((d) => d.doc_id !== doc.doc_id))
    } catch (err) {
      setError(getErrorMessage(err, 'We could not delete the document.'))
    } finally {
      setBusyId(null)
    }
  }

  if (docs === null) return <p className="doclist__loading">Loading your documents…</p>

  return (
    <section aria-label="Your documents">
      <div className="doclist__head">
        <h2 className="doclist__title">Your documents</h2>
        <span className="eyebrow">{docs.length}</span>
      </div>

      {error && <div className="alert doclist__error" role="alert"><AlertCircle size={16} /> {error}</div>}

      {docs.length === 0 ? (
        <p className="doclist__empty">No documents yet. Upload a PDF above to get started.</p>
      ) : (
        <ul className="doclist__items">
          {docs.map((doc) => (
            <li key={doc.doc_id} className="doclist__item glass">
              <div className="doclist__icon"><FileText size={18} strokeWidth={1.75} /></div>
              <div className="doclist__info">
                <p className="doclist__name">{doc.filename}</p>
                <p className="doclist__meta">{doc.chunk_count} passages · {Math.max(1, Math.round(doc.char_count / 1000))}k characters</p>
              </div>
              <button className="btn btn-primary doclist__open" onClick={() => onOpen(doc.doc_id)}>Open</button>
              <button className="btn btn-outline icon-btn doclist__delete" onClick={() => handleDelete(doc)} disabled={busyId === doc.doc_id} aria-label={`Delete ${doc.filename}`}>
                {busyId === doc.doc_id ? <Loader2 size={16} className="animate-spin-slow" /> : <Trash2 size={16} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}