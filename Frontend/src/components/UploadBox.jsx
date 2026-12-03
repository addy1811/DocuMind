import { useState, useRef } from 'react'
import { FileText, UploadCloud, X, AlertCircle, ArrowRight } from 'lucide-react'
import './styles/UploadBox.css'

const formatSize = (bytes) => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function UploadBox({ onUpload, uploading, progress, error }) {
  const [dragging, setDragging] = useState(false)
  const [file, setFile] = useState(null)
  const inputRef = useRef(null)

  const handleFile = (f) => {
    if (!f) return
    if (f.type !== 'application/pdf') { onUpload(null, 'Only PDF files are supported.'); return }
    setFile(f)
  }
  const handleDrop = (e) => { e.preventDefault(); setDragging(false); handleFile(e.dataTransfer.files[0]) }
  const openPicker = () => inputRef.current?.click()

  const zoneClass = `upload__zone glass${dragging ? ' upload__zone--dragging' : ''}${file ? ' upload__zone--filled' : ''}`

  return (
    <div>
      <div
        className={zoneClass}
        role={file ? undefined : 'button'} tabIndex={file ? -1 : 0}
        onDrop={handleDrop}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onClick={() => !file && openPicker()}
        onKeyDown={(e) => { if (!file && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openPicker() } }}
      >
        <input ref={inputRef} type="file" accept=".pdf,application/pdf" hidden onChange={(e) => handleFile(e.target.files[0])} />

        {!file ? (
          <>
            <UploadCloud className="upload__icon" size={36} strokeWidth={1.5} />
            <p className="upload__title">Drop your PDF here</p>
            <p className="upload__hint">or <span className="link">browse your files</span></p>
            <p className="upload__limit">PDF only, up to 16 MB</p>
          </>
        ) : (
          <div className="animate-fade-in">
            <div className="upload__file">
              <div className="upload__file-icon"><FileText size={20} /></div>
              <div className="upload__file-info">
                <p className="upload__file-name">{file.name}</p>
                <p className="upload__file-size">{formatSize(file.size)}</p>
              </div>
              {!uploading && (
                <button type="button" className="btn btn-ghost icon-btn" aria-label="Remove file" onClick={(e) => { e.stopPropagation(); setFile(null) }}><X size={18} /></button>
              )}
            </div>

            {uploading && (
              <div className="upload__progress">
                <div className="upload__bar"><div className="upload__bar-fill" style={{ width: `${progress}%` }} /></div>
                <p className="upload__progress-text">Processing your document… {progress}%</p>
              </div>
            )}
          </div>
        )}
      </div>

      {error && <div className="alert upload__error" role="alert"><AlertCircle size={16} /> {error}</div>}

      <button className="btn btn-primary btn-lg btn-block upload__submit" onClick={() => file && onUpload(file)} disabled={!file || uploading}>
        {uploading ? <><span className="animate-spin-slow upload__spinner" /> Uploading…</> : <>Upload and start chatting <ArrowRight size={16} /></>}
      </button>
    </div>
  )
}