import { useEffect, useRef, useState } from 'react'
import './styles/HexBackground.css'

export default function HexBackground({ theme = 'dark', intensity = 1, ripple = true }) {
  const canvasRef = useRef(null)
  const sceneRef = useRef(null)
  const latest = useRef({ theme, intensity, ripple })
  const [fallback, setFallback] = useState(false)

  useEffect(() => {
    latest.current = { theme, intensity, ripple }
    sceneRef.current?.setTheme(theme)
    sceneRef.current?.setIntensity(intensity)
  }, [theme, intensity, ripple])

  useEffect(() => {
    let alive = true
    let cleanup = () => {}
    ;(async () => {
      try {
        const { createHexScene } = await import('../lib/hexScene')
        if (!alive) return
        const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
        const scene = createHexScene(canvasRef.current, {
          theme: latest.current.theme, intensity: latest.current.intensity, reducedMotion: reduced,
        })
        sceneRef.current = scene
        const move = (e) => scene.pointerMove(e.clientX, e.clientY)
        const down = (e) => { if (latest.current.ripple) scene.pointerDown(e.clientX, e.clientY) }
        const leave = () => scene.pointerLeave()
        window.addEventListener('pointermove', move, { passive: true })
        window.addEventListener('pointerdown', down, { passive: true })
        document.documentElement.addEventListener('pointerleave', leave)
        cleanup = () => {
          window.removeEventListener('pointermove', move)
          window.removeEventListener('pointerdown', down)
          document.documentElement.removeEventListener('pointerleave', leave)
          scene.dispose()
          sceneRef.current = null
        }
      } catch {
        if (alive) setFallback(true)       
      }
    })()
    return () => { alive = false; cleanup() }
  }, [])

  return (
    <div aria-hidden="true" data-testid="hex-background" className="hex-bg">
      {fallback
        ? <div className="hex-bg__fallback" />
        : <canvas ref={canvasRef} data-testid="hex-canvas" className="hex-bg__canvas" />}
      <div className="hex-bg__vignette" />
    </div>
  )
}