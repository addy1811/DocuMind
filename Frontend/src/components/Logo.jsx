import markLight from '../assets/logo-mark.png'
import markDark from '../assets/logo-mark-dark.png'
import './styles/Logo.css'

export default function Logo({ size = 22, onClick }) {
  const mark = { height: size + 6 }   
  return (
    <span className={`logo${onClick ? ' logo--link' : ''}`} onClick={onClick}>
      <img className="logo__mark logo__mark--light" src={markLight} alt="" style={mark} />
      <img className="logo__mark logo__mark--dark" src={markDark} alt="" style={mark} />
    </span>
  )
}