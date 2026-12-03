export const SQRT3 = Math.sqrt(3)

export function mulberry32(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function hexLayout(cols, rows, radius, rand = mulberry32(7)) {
  const w = SQRT3 * radius
  const dz = 1.5 * radius
  const count = cols * rows
  const pos = new Float32Array(count * 2)
  const seed = new Float32Array(count)
  const x0 = -((cols - 1) * w + w / 2) / 2
  const z0 = -((rows - 1) * dz) / 2
  let i = 0
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      pos[i * 2] = x0 + c * w + (r % 2 ? w / 2 : 0)
      pos[i * 2 + 1] = z0 + r * dz
      seed[i] = rand()
      i++
    }
  }
  return { count, pos, seed }
}

export function falloff(d, sigma) {
  return Math.exp(-(d * d) / (sigma * sigma))
}

export function autopilot(t, halfWidth, halfDepth) {
  return {
    x: Math.sin(t * 0.21) * halfWidth * 0.55 + Math.sin(t * 0.47 + 1.3) * halfWidth * 0.15,
    z: Math.cos(t * 0.17 + 0.6) * halfDepth * 0.45,
  }
}

export function ease(current, target, dt, speed) {
  return current + (target - current) * (1 - Math.exp(-dt * speed))
}
