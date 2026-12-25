import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

const player = new Audio()
let ready = false
// Phones only allow sound after a touch, so the first touch anywhere plays a silent clip.
addEventListener('pointerdown', () => {
  if (ready) return
  ready = true
  player.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='
  player.play().catch(() => {})
}, { capture: true })
export const speak = (id?: string | null) => { if (id) { player.src = `/api/voice/${id}`; player.play().catch(() => {}) } }
export const hush = () => player.pause()

export type Phase = 'idle' | 'starting' | 'listening' | 'thinking'
const TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus']

/** Hold to talk, or tap once to start and again to send. Space and Enter work the same way. */
export function useTalk(send: (clip: Blob) => Promise<void>, fail: (why: string) => void) {
  const [phase, setPhase] = useState<Phase>('idle')
  const ring = useRef<HTMLSpanElement>(null)
  const s = useRef({ want: false, latched: false, down: 0, from: 0, rec: null as MediaRecorder | null, stream: null as MediaStream | null, limit: 0, frame: 0, ctx: null as AudioContext | null })
  const cb = useRef({ send, fail }); cb.current = { send, fail }

  const release = useCallback(() => {
    const x = s.current
    x.stream?.getTracks().forEach(t => t.stop()); x.stream = null
    cancelAnimationFrame(x.frame); x.ctx?.close().catch(() => {}); x.ctx = null
    ring.current?.style.setProperty('--level', '0')
  }, [])
  const stop = useCallback(() => { const x = s.current; x.want = false; clearTimeout(x.limit); if (x.rec?.state === 'recording') x.rec.stop() }, [])

  const meter = (stream: MediaStream) => {
    const x = s.current
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    try {
      const ctx = x.ctx = new AudioContext(), a = ctx.createAnalyser(), data = new Uint8Array(256)
      a.fftSize = 256; ctx.createMediaStreamSource(stream).connect(a)
      let shown = 0
      const draw = () => {
        a.getByteTimeDomainData(data)
        const peak = Math.min(1, Math.sqrt(data.reduce((n, v) => n + (v - 128) ** 2, 0) / data.length) / 34)
        shown += (peak - shown) * 0.25
        ring.current?.style.setProperty('--level', shown.toFixed(3))
        x.frame = requestAnimationFrame(draw)
      }
      draw()
    } catch { /* the ring simply stays still */ }
  }

  const start = async () => {
    const x = s.current
    if (x.want || phase === 'thinking') return
    x.want = true; x.latched = false; hush(); setPhase('starting')
    try { x.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }) } catch (e) {
      x.want = false; setPhase('idle')
      cb.current.fail((e as Error).name === 'NotAllowedError' ? 'The microphone is blocked. Allow it in your browser settings, or type instead.' : 'No microphone found. You can type instead.')
      return
    }
    if (!x.want && !x.latched) { release(); setPhase('idle'); cb.current.fail('The microphone is on now. Hold and talk.'); return }
    const type = TYPES.find(t => MediaRecorder.isTypeSupported(t)), chunks: Blob[] = []
    const rec = x.rec = new MediaRecorder(x.stream!, type ? { mimeType: type, audioBitsPerSecond: 32000 } : {})
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
    rec.onstop = async () => {
      release()
      if (Date.now() - x.from < 450) { setPhase('idle'); cb.current.fail('Hold the button while you talk.'); return }
      setPhase('thinking')
      try { await cb.current.send(new Blob(chunks, { type: rec.mimeType })) } finally { setPhase('idle') }
    }
    x.from = Date.now(); rec.start(); setPhase('listening'); meter(x.stream!)
    x.limit = window.setTimeout(stop, 24000)
  }
  useEffect(() => () => { stop(); release() }, [stop, release])

  const lift = () => {
    const x = s.current
    if (!x.down) return
    const quick = Date.now() - x.down < 350
    x.down = 0
    if (!x.want) return
    if (quick) x.latched = true; else window.setTimeout(stop, 180)
  }
  const bind = {
    onPointerDown: (e: PointerEvent<HTMLButtonElement>) => {
      if (e.button) return
      e.preventDefault(); e.currentTarget.focus({ preventScroll: true })
      const x = s.current
      if (x.want && x.latched) { stop(); return }
      try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* not every pointer can be captured */ }
      x.down = Date.now(); void start()
    },
    onPointerUp: lift, onPointerCancel: lift,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.repeat || (e.key !== ' ' && e.key !== 'Enter')) return
      e.preventDefault()
      const x = s.current
      if (x.want) stop(); else { void start(); x.latched = true }
    },
    onContextMenu: (e: { preventDefault(): void }) => e.preventDefault(),
  }
  return { phase, bind, ring }
}
