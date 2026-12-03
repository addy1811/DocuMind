import { useState } from 'react'
import { Mail, MapPin, Clock, Send } from 'lucide-react'
import Tag from './Tag'
import '../styles/Contact.css'

const EMAIL = 'adityamewar061@gmail.com'
const INFO = [
  { Icon: Mail, label: 'Email', value: EMAIL },
  { Icon: MapPin, label: 'Location', value: 'Dehradun, Uttarakhand, India' },
  { Icon: Clock, label: 'Response time', value: 'Within 24 hours' },
]

export default function Contact() {
  const [form, setForm] = useState({ name: '', email: '', message: '' })
  const [opened, setOpened] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = (e) => {
    e.preventDefault()
    const subject = encodeURIComponent(`DocuMind enquiry from ${form.name.trim()}`)
    const body = encodeURIComponent(`${form.message.trim()}\n\n${form.name.trim()}\n${form.email.trim()}`)
    window.location.href = `mailto:${EMAIL}?subject=${subject}&body=${body}`
    setOpened(true)
  }

  return (
    <section id="contact" className="section section-tint contact">
      <div className="container contact__container">
        <div className="section-head center dm-reveal">
          <Tag>Contact</Tag>
          <h2 className="display section-title">Get in touch</h2>
          <p className="lead contact__intro">Questions, feedback or a custom plan? Send a message and we will reply within one business day.</p>
        </div>

        <div className="panel contact__card dm-reveal">
          <div className="contact__info">
            <h3 className="contact__heading">We are here to help</h3>
            <p className="contact__text">Whether you are a lawyer, researcher or student, DocuMind is built to get you to the right page faster.</p>
            <div className="contact__list">
              {INFO.map((it) => (
                <div key={it.label} className="contact__row">
                  <div className="contact__icon"><it.Icon size={18} strokeWidth={1.75} /></div>
                  <div>
                    <div className="eyebrow contact__label">{it.label}</div>
                    <div className="contact__value">{it.value}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <form className="contact__form" onSubmit={submit}>
            <h3 className="contact__form-title">Send a message</h3>
            <div className="field"><label className="label" htmlFor="c-name">Full name</label><input id="c-name" className="input" required value={form.name} onChange={set('name')} autoComplete="name" /></div>
            <div className="field"><label className="label" htmlFor="c-email">Email</label><input id="c-email" type="email" className="input" required value={form.email} onChange={set('email')} autoComplete="email" /></div>
            <div className="field"><label className="label" htmlFor="c-msg">Message</label><textarea id="c-msg" className="input" required placeholder="How can we help?" value={form.message} onChange={set('message')} /></div>
            <button type="submit" className="btn btn-primary btn-lg btn-block"><Send size={16} /> Send message</button>
            {opened && <p className="notice contact__note">Your email app should have opened with the message ready to send. If it did not, write to {EMAIL}.</p>}
          </form>
        </div>
      </div>
    </section>
  )
}