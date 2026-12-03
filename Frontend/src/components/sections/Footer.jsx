import Logo from '../../components/Logo'
import '../styles/Footer.css'

export default function Footer() {
  return (
    <footer className="footer">
      <div className="footer__brand"><Logo size={20} /></div>
      <p className="footer__copy">© {new Date().getFullYear()} DocuMind. All rights reserved.</p>
    </footer>
  )
}