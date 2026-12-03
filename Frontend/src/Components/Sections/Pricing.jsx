import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check } from 'lucide-react'
import Tag from './Tag'
import '../styles/Pricing.css'

const PLANS = [
  { name: 'Starter', price: { monthly: '₹0', yearly: '₹0' }, period: '/month', cta: 'Get started',
    desc: 'For individuals trying document Q&A for the first time.',
    features: ['5 documents per month', '16 MB maximum file size', '50 questions per day', '7-day chat history'] },
  { name: 'Pro', price: { monthly: '₹499', yearly: '₹399' }, period: '/month', cta: 'Get started', featured: true,
    desc: 'For professionals who work with large documents every day.',
    features: ['Unlimited documents', '50 MB maximum file size', 'Unlimited questions', 'Permanent chat history', 'Priority processing'] },
  { name: 'Enterprise', price: { monthly: 'Custom', yearly: 'Custom' }, period: '', cta: 'Contact sales',
    desc: 'Self-hosted deployment on your own infrastructure and API keys.',
    features: ['Self-hosted on your servers', 'No file-size limit', 'Team collaboration', 'Custom integrations', 'SLA and dedicated support'] },
]

function BillingToggle({ cycle, onChange }) {
  const yearly = cycle === 'yearly'
  return (
    <div className="billing">
      <span className={`billing__label${yearly ? '' : ' billing__label--on'}`}>Monthly</span>
      <button className="billing__switch" role="switch" aria-checked={yearly} aria-label="Bill yearly" onClick={() => onChange(yearly ? 'monthly' : 'yearly')}>
        <span className={`billing__knob${yearly ? ' billing__knob--yearly' : ''}`} />
      </button>
      <span className={`billing__label${yearly ? ' billing__label--on' : ''}`}>Yearly</span>
      <span className="tag billing__save">Save 20%</span>
    </div>
  )
}

function PlanCard({ plan, cycle, onSelect }) {
  return (
    <div className={`card card-hover plan${plan.featured ? ' plan--featured' : ''}`}>
      {plan.featured && <span className="plan__badge">MOST POPULAR</span>}
      <h3 className="plan__name">{plan.name}</h3>
      <div className="plan__price-row">
        <span key={cycle + plan.name} className="display plan__price">{plan.price[cycle]}</span>
        {plan.period && <span className="plan__period">{plan.period}</span>}
      </div>
      <p className="plan__desc">{plan.desc}</p>
      <ul className="plan__features">
        {plan.features.map((f) => (
          <li key={f} className="plan__feature"><Check className="plan__check" size={16} strokeWidth={2.25} /> {f}</li>
        ))}
      </ul>
      <button className={`btn btn-lg btn-block ${plan.featured ? 'btn-primary' : 'btn-outline'}`} onClick={() => onSelect(plan)}>{plan.cta}</button>
    </div>
  )
}

export default function Pricing() {
  const navigate = useNavigate()
  const [cycle, setCycle] = useState('monthly')
  const select = (plan) => plan.name === 'Enterprise'
    ? document.getElementById('contact')?.scrollIntoView({ behavior: 'smooth' })
    : navigate('/signup')

  return (
    <section id="pricing" className="section pricing">
      <div className="container">
        <div className="section-head center dm-reveal">
          <Tag>Pricing</Tag>
          <h2 className="display section-title">Start free.<br /><em>Scale when you need to.</em></h2>
          <p className="lead pricing__intro">Simple plans that grow with your document library.</p>
        </div>
        <div className="dm-reveal"><BillingToggle cycle={cycle} onChange={setCycle} /></div>
        <div className="pricing__grid dm-reveal">
          {PLANS.map((p) => <PlanCard key={p.name} plan={p} cycle={cycle} onSelect={select} />)}
        </div>
      </div>
    </section>
  )
}