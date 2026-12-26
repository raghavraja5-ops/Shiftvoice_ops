import { useSyncExternalStore } from 'react'
import { message } from './api'

/** What's playing. There is one player for the whole app, so starting one recording stops the last. */
interface Playing { key: string | null; state: 'idle' | 'loading' | 'on' | 'paused'; at: number; failed: string | null; error: string | null }
let now: Playing = { key: null, state: 'idle', at: 0, failed: null, error: null }
let el: HTMLAudioElement | null = null, real = false, done: (() => void) | undefined
const subs = new Set<() => void>(), kept = new Map<string, Promise<Blob>>(), links = new Map<string, string>()
const put = (next: Partial<Playing>) => { now = { ...now, ...next }; subs.forEach(f => f()) }

/** A moment of silence. A phone only plays sound that starts on a tap, and the recording may still be on its way by then. */
const quiet = () => { const b = new Uint8Array(844), v = new DataView(b.buffer), t = (o: number, s: string) => [...s].forEach((c, i) => { b[o + i] = c.charCodeAt(0) }); t(0, 'RIFF'); v.setUint32(4, 836, true); t(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 16000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); t(36, 'data'); v.setUint32(40, 800, true); return URL.createObjectURL(new Blob([b], { type: 'audio/wav' })) }

function player() {
  if (el) return el
  el = new Audio()
  el.addEventListener('timeupdate', () => { if (real) put({ at: el!.currentTime }) })
  el.addEventListener('pause', () => { if (real && now.state === 'on' && !el!.ended) put({ state: 'paused' }) })
  el.addEventListener('play', () => { if (real) put({ state: 'on' }) })
  el.addEventListener('ended', () => { if (!real) return; put({ state: 'idle', key: null, at: 0 }); done?.() })
  return el
}

/** Fetched once, and kept while the page is open. */
export function fetched(key: string, load: () => Promise<Blob>) {
  let p = kept.get(key)
  if (!p) { p = load(); kept.set(key, p); p.catch(() => kept.delete(key)) }
  return p
}
export const stop = () => { if (now.key) { real = false; el?.pause(); put({ key: null, state: 'idle', at: 0 }) } }

/** Plays from the start or from a second in, or pauses if it's already playing. */
export async function play(key: string, load: () => Promise<Blob>, opts: { from?: number; end?: () => void } = {}) {
  const a = player()
  if (now.key === key && real) {
    if (opts.from !== undefined) { a.currentTime = opts.from; put({ at: opts.from }); void a.play(); return }
    if (now.state === 'on') a.pause(); else void a.play()
    return
  }
  if (now.key === key && now.state === 'loading') return
  real = false; done = opts.end
  put({ key, state: 'loading', at: opts.from ?? 0, failed: null, error: null })
  a.src = links.get('') ?? (links.set('', quiet()), links.get('')!); a.play().catch(() => {})
  try {
    const blob = await fetched(key, load)
    if (now.key !== key) return
    if (!links.has(key)) links.set(key, URL.createObjectURL(blob))
    a.src = links.get(key)!; real = true
    if (opts.from) a.currentTime = opts.from
    await a.play()
  } catch (e) { if (now.key === key) { real = false; put({ key: null, state: 'idle', at: 0, failed: key, error: e instanceof DOMException ? null : message(e) }) } }
}
export const useSound = () => useSyncExternalStore(f => { subs.add(f); return () => { subs.delete(f) } }, () => now)
