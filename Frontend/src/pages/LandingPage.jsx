import { useEffect } from 'react'
import Navbar from '../components/Navbar'
import Hero from '../components/sections/Hero'
import Feature from '../components/sections/Feature'
import Pricing from '../components/sections/Pricing'
import Contact from '../components/sections/Contact'
import Footer from '../components/sections/Footer'
import './styles/LandingPage.css'

function useReveal() {
  useEffect(() => {
    const obs = new IntersectionObserver((entries) => {
      entries.forEach((entry, i) => {
        if (entry.isIntersecting) {
          setTimeout(() => entry.target.classList.add('dm-visible'), i * 90)
          obs.unobserve(entry.target)
        }
      })
    }, { threshold: 0.1 })
    document.querySelectorAll('.dm-reveal').forEach((el) => obs.observe(el))
    return () => obs.disconnect()
  }, [])
}

export default function LandingPage() {
  useReveal()
  return (
    <div className="landing">
      <Navbar />
      <Hero /><Feature /><Pricing /><Contact /><Footer />
    </div>
  )
}