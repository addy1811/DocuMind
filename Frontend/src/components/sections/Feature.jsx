import { Search, Scissors, Sparkles, Database, History, Lock } from 'lucide-react'
import Tag from './Tag'
import '../styles/Feature.css'

const FEATURES = [
  { Icon: Search, title: 'Semantic search', desc: 'Finds meaning, not just keywords. Ask about a "car" and it surfaces passages about an "automobile".' },
  { Icon: Scissors, title: 'Page-aware chunking', desc: 'Documents are split into overlapping, sentence-aware passages that never cross a page, so every answer can point to its source.' },
  { Icon: Sparkles, title: 'Grounded answers', desc: 'Claude answers strictly from your document and cites the page for each fact. No outside knowledge, no guessing.' },
  { Icon: Database, title: 'Persistent index', desc: 'Embeddings are stored on disk with ChromaDB, so a server restart never costs you an indexed document.' },
  { Icon: History, title: 'Conversation history', desc: 'Every question and answer is saved, so you can reopen a document and continue exactly where you stopped.' },
  { Icon: Lock, title: 'Private by default', desc: 'Your documents never train a model. They stay on infrastructure you control.' },
]

export default function Feature() {
  return (
    <section id="features" className="section section-tint features">
      <div className="container">
        <div className="section-head dm-reveal">
          <Tag>Features</Tag>
          <h2 className="display section-title">Everything you need<br /><em>to master a document.</em></h2>
        </div>
        <div className="features__grid dm-reveal">
          {FEATURES.map((f) => (
            <div key={f.title} className="card card-hover features__card">
              <div className="features__icon"><f.Icon size={21} strokeWidth={1.75} /></div>
              <h3 className="features__title">{f.title}</h3>
              <p className="features__desc">{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}