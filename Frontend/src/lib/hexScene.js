import * as THREE from 'three'
import { hexLayout, autopilot, ease } from './hexGrid'

const COLS = 96
const ROWS = 70
const RADIUS = 0.5
const BODY_R = RADIUS * 0.93         
const RIM_IN = RADIUS * 0.72

export const THEMES = {
  dark: {
    body: '#040c16', glow: '#00bfff', rim: '#0b3456',
    bodyLight: 0.8, rimBase: 0.34, glowGain: 1.0,
    wallMin: 0.35, litBase: 0.10, litDiff: 0.26,      
  },
  light: {
    body: '#e3f1fb', glow: '#0ea5e9', rim: '#7db9de',
    bodyLight: 1.0, rimBase: 0.75, glowGain: 1.0,
    wallMin: 0.72, litBase: 0.50, litDiff: 0.30,       
  },
}

const VERT =  `
  attribute vec2 aPos;
  attribute float aSeed;
  uniform float uTime, uIdle, uHover, uSigma, uBodyDepth, uRipR, uRipAmp, uFogNear, uFogFar;
  uniform vec2 uPointer, uRip;
  varying float vLift, vFade, vY;
  varying vec3 vN;

  float liftAt(vec2 p, float seed) {
    float wave = 0.5 + 0.5 * sin(p.x * 0.33 + uTime * 0.55 + seed * 6.2831) * sin(p.y * 0.29 - uTime * 0.42);
    float h = uIdle * (0.10 + 0.20 * wave) + 0.03 * seed;
    float d = length(p - uPointer);
    h += uHover * 1.7 * exp(-(d * d) / (uSigma * uSigma));
    float rd = length(p - uRip) - uRipR;
    h += uRipAmp * 0.75 * exp(-(rd * rd) * 1.8);
    return h;
  }

  void main() {
    float lift = liftAt(aPos, aSeed);
    vec3 p = position;
    #ifdef IS_RING
      p.y = lift + 0.003;
    #else
      p.y = position.y * (uBodyDepth + lift) - uBodyDepth;
    #endif
    p.xz += aPos;
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    vFade = 1.0 - smoothstep(uFogNear, uFogFar, -mv.z);
    vLift = lift;
    vY = position.y;
    vN = normal;
  }
`

const FRAG_BODY = `
  uniform vec3 uBody, uGlow;
  uniform float uIntensity, uGlowGain, uBodyLight, uOpacity, uWallMin, uLitBase, uLitDiff;
  varying float vLift, vFade, vY;
  varying vec3 vN;
  void main() {
    vec3 L = normalize(vec3(0.35, 1.0, 0.25));
    float diff = max(dot(normalize(vN), L), 0.0);
    float g = smoothstep(0.18, 1.25, vLift) * uIntensity * uGlowGain;   // the idle wave stays dark; only hover and ripples light up
    vec3 base = uBody * (uWallMin + (1.0 - uWallMin) * diff) * uBodyLight;
    vec3 lit = uGlow * (uLitBase + uLitDiff * diff);
    vec3 col = mix(base, lit, g * 0.85);
    col += uGlow * g * g * 0.35 * vY * (1.0 - step(0.5, vN.y));   // walls (not the top face) glow towards the top edge
    gl_FragColor = vec4(col, vFade * uOpacity);
    #include <colorspace_fragment>
  }
`

const FRAG_RING =  `
  uniform vec3 uGlow, uRim;
  uniform float uIntensity, uGlowGain, uRimBase, uOpacity, uTime;
  varying float vLift, vFade;
  void main() {
    float g = smoothstep(0.22, 1.2, vLift) * uIntensity * uGlowGain;
    vec3 cold = uRim * uRimBase * (0.5 + 0.5 * uIntensity);
    vec3 hot = mix(uGlow * 1.25, vec3(1.0), g * g * 0.28);   // bright edge with a white-hot core under the pointer
    vec3 col = mix(cold, hot, g);
    gl_FragColor = vec4(col, clamp(vFade * uOpacity * (0.45 + 0.55 * uIntensity + g), 0.0, 1.0));
    #include <colorspace_fragment>
  }
`

function hexCorner(k, r) {
  const a = Math.PI / 6 + (k * Math.PI) / 3          
  return [Math.cos(a) * r, Math.sin(a) * r]
}


function prismGeometry(r) {
  const pos = []
  const nor = []
  const tri = (a, b, c, n) => { pos.push(...a, ...b, ...c); nor.push(...n, ...n, ...n) }
  for (let k = 0; k < 6; k++) {
    const [x0, z0] = hexCorner(k, r)
    const [x1, z1] = hexCorner(k + 1, r)
    tri([0, 1, 0], [x1, 1, z1], [x0, 1, z0], [0, 1, 0])                      
    const mx = (x0 + x1) / 2, mz = (z0 + z1) / 2
    const len = Math.hypot(mx, mz)
    const n = [mx / len, 0, mz / len]
    tri([x0, 0, z0], [x1, 0, z1], [x1, 1, z1], n)                             
    tri([x0, 0, z0], [x1, 1, z1], [x0, 1, z0], n)
  }
  const g = new THREE.InstancedBufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
  return g
}

function ringGeometry(rOut, rIn) {
  const pos = []
  const nor = []
  for (let k = 0; k < 6; k++) {
    const [ox0, oz0] = hexCorner(k, rOut)
    const [ox1, oz1] = hexCorner(k + 1, rOut)
    const [ix0, iz0] = hexCorner(k, rIn)
    const [ix1, iz1] = hexCorner(k + 1, rIn)
    pos.push(ox0, 0, oz0, ox1, 0, oz1, ix1, 0, iz1, ox0, 0, oz0, ix1, 0, iz1, ix0, 0, iz0)
    for (let i = 0; i < 6; i++) nor.push(0, 1, 0)
  }
  const g = new THREE.InstancedBufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
  return g
}

export function createHexScene(canvas, { theme = 'dark', intensity = 1, reducedMotion = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' })
  renderer.setClearColor(0x000000, 0)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 120)
  const group = new THREE.Group()
  group.position.set(0, 0, -5)
  scene.add(group)

  const { count, pos, seed } = hexLayout(COLS, ROWS, RADIUS)
  const halfWidth = (COLS * Math.sqrt(3) * RADIUS) / 2
  const halfDepth = (ROWS * 1.5 * RADIUS) / 2

  const shared = {
    uTime: { value: 0 }, uIdle: { value: reducedMotion ? 0 : 1 }, uHover: { value: 0 }, uSigma: { value: 3.1 },
    uBodyDepth: { value: 1.6 }, uPointer: { value: new THREE.Vector2(0, 0) },
    uRip: { value: new THREE.Vector2(0, 0) }, uRipR: { value: 0 }, uRipAmp: { value: 0 },
    uFogNear: { value: 10 }, uFogFar: { value: 40 },
    uIntensity: { value: intensity }, uOpacity: { value: 1 },
    uBody: { value: new THREE.Color() }, uGlow: { value: new THREE.Color() }, uRim: { value: new THREE.Color() },
    uBodyLight: { value: 1 }, uRimBase: { value: 1 }, uGlowGain: { value: 1 },
    uWallMin: { value: 0.35 }, uLitBase: { value: 0.1 }, uLitDiff: { value: 0.26 },
  }

  const bodyGeo = prismGeometry(BODY_R)
  const ringGeo = ringGeometry(BODY_R, RIM_IN)
  for (const g of [bodyGeo, ringGeo]) {
    g.setAttribute('aPos', new THREE.InstancedBufferAttribute(pos, 2))
    g.setAttribute('aSeed', new THREE.InstancedBufferAttribute(seed, 1))
    g.instanceCount = count
  }
  const make = (geo, frag, defines, side = THREE.FrontSide) => {
    const mat = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: frag, uniforms: shared, defines, transparent: true, side })
    const mesh = new THREE.Mesh(geo, mat)
    mesh.frustumCulled = false
    group.add(mesh)
    return mat
  }
  const bodyMat = make(bodyGeo, FRAG_BODY, {})
  const ringMat = make(ringGeo, FRAG_RING, { IS_RING: '' }, THREE.DoubleSide)   

  function setTheme(name) {
    const t = THEMES[name] || THEMES.dark
    shared.uBody.value.set(t.body)
    shared.uGlow.value.set(t.glow)
    shared.uRim.value.set(t.rim)
    shared.uBodyLight.value = t.bodyLight
    shared.uRimBase.value = t.rimBase
    shared.uGlowGain.value = t.glowGain
    shared.uWallMin.value = t.wallMin
    shared.uLitBase.value = t.litBase
    shared.uLitDiff.value = t.litDiff
  }
  setTheme(theme)

  const raycaster = new THREE.Raycaster()
  const ndc = new THREE.Vector2()
  const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0)
  const hit = new THREE.Vector3()
  const toGround = (clientX, clientY) => {
    const rect = canvas.getBoundingClientRect()
    ndc.set(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1)
    raycaster.setFromCamera(ndc, camera)
    return raycaster.ray.intersectPlane(plane, hit) ? { x: hit.x - group.position.x, z: hit.z - group.position.z } : null
  }

  const state = {
    target: { x: 0, z: 0 }, current: { x: 0, z: 0 },
    hoverTarget: 0, lastMove: -1e9, rippleStart: -1e9,
    running: false, raf: 0, last: 0, time: 0, disposed: false,
  }

  function pointerMove(clientX, clientY) {
    const g = toGround(clientX, clientY)
    if (!g) return
    state.target = g
    state.hoverTarget = 1
    state.lastMove = state.time
  }
  function pointerDown(clientX, clientY) {
    const g = toGround(clientX, clientY)
    if (!g) return
    shared.uRip.value.set(g.x, g.z)
    state.rippleStart = state.time
  }
  function pointerLeave() { state.lastMove = -1e9 }

  function resize() {
    const w = canvas.clientWidth || window.innerWidth
    const h = canvas.clientHeight || window.innerHeight
    const dpr = Math.min(window.devicePixelRatio || 1, w * h > 2.2e6 ? 1 : 1.5)
    renderer.setPixelRatio(dpr)
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    const k = Math.min(1.3, Math.max(1, 1.15 / camera.aspect))   
    shared.uFogNear.value = 10 * k
    shared.uFogFar.value = 40 * k
    camera.position.set(0, 11.5 * k, 10.5 * k)
    camera.lookAt(0, 0, -3)
    camera.updateProjectionMatrix()
  }

  function frame(now) {
    if (state.disposed) return
    state.raf = requestAnimationFrame(frame)
    const dt = Math.min(0.05, (now - state.last) / 1000 || 0.016)
    state.last = now
    state.time += dt
    const t = state.time

    const idle = t - state.lastMove > 3.5
    if (idle && !reducedMotion) {
      const a = autopilot(t, halfWidth * 0.5, halfDepth * 0.4)
      state.target = { x: a.x, z: a.z }
    }
    const hoverGoal = reducedMotion ? (idle ? 0 : 1) : idle ? 0.55 : 1
    shared.uHover.value = ease(shared.uHover.value, hoverGoal, dt, 3)
    state.current.x = ease(state.current.x, state.target.x, dt, 9)
    state.current.z = ease(state.current.z, state.target.z, dt, 9)
    shared.uPointer.value.set(state.current.x, state.current.z)

    const since = t - state.rippleStart
    shared.uRipR.value = since * 9
    shared.uRipAmp.value = since < 3.2 ? Math.exp(-since * 1.1) : 0

    shared.uTime.value = t
    renderer.render(scene, camera)
  }

  function start() {
    if (state.running || state.disposed) return
    state.running = true
    state.last = performance.now()
    state.raf = requestAnimationFrame(frame)
  }
  function stop() {
    state.running = false
    cancelAnimationFrame(state.raf)
  }

  const onVisibility = () => (document.hidden ? stop() : start())
  document.addEventListener('visibilitychange', onVisibility)
  const ro = new ResizeObserver(resize)
  ro.observe(canvas)
  resize()
  if (!document.hidden) start()

  return {
    pointerMove, pointerDown, pointerLeave,
    setTheme,
    setIntensity(v) { shared.uIntensity.value = v },
    renderAt(seconds) { state.time = seconds; state.last = performance.now(); frame(state.last); cancelAnimationFrame(state.raf) },
    stop, start,
    dispose() {
      state.disposed = true
      stop()
      document.removeEventListener('visibilitychange', onVisibility)
      ro.disconnect()
      bodyGeo.dispose(); ringGeo.dispose(); bodyMat.dispose(); ringMat.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
    },
    stats: { instances: count },
  }
}
