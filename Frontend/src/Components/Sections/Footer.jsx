export default function Footer() {
  return (
    <footer style={{ background: 'var(--bg)', borderTop: '1px solid var(--border)', padding: '40px 24px', textAlign: 'center', fontSize: 14, color: 'var(--muted)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10, marginBottom: 12 }}>
        <span style={{ fontFamily: 'Syne, sans-serif', fontWeight: 700, fontSize: 16, color: 'var(--text)' }}>DocuMind</span>
      </div>
      <p>© 2026 DocuMind..</p>
    </footer>
  )
}