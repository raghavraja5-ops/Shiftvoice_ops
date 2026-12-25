import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { api, ApiError, message } from './api'

let skew = 0 // the server's clock minus this phone's
export const serverNow = () => Date.now() / 1000 + skew

export interface Live<T> { data: T | null; error: string | null; offline: boolean; gone: boolean }

/** Data that keeps itself up to date while the page is open. */
export class LiveStore<T extends object> {
  private snap: Live<T> = { data: null, error: null, offline: false, gone: false }
  private subs = new Set<() => void>()
  private timer = 0
  private busy = false
  private last = ''
  constructor(private path: (now: T | null) => string, private token: string | null = null, private every = 1500) {}

  get = () => this.snap
  subscribe = (f: () => void) => {
    this.subs.add(f)
    if (this.subs.size === 1) { this.load(); this.timer = window.setInterval(() => { if (!document.hidden) this.load() }, this.every); document.addEventListener('visibilitychange', this.wake) }
    return () => { this.subs.delete(f); if (!this.subs.size) { clearInterval(this.timer); document.removeEventListener('visibilitychange', this.wake) } }
  }
  private wake = () => { if (!document.hidden) this.load() }
  private put(next: Partial<Live<T>>) {
    if (Object.entries(next).every(([k, v]) => this.snap[k as keyof Live<T>] === v)) return
    this.snap = { ...this.snap, ...next }
    this.subs.forEach(f => f())
  }
  /** Ask again now. Used after every action, so the screen is never waiting for the next look. */
  load = async (fresh = false) => {
    if (this.busy && !fresh) return
    this.busy = true
    const path = this.path(fresh ? null : this.snap.data)
    try {
      const d = await api<T>(path, undefined, { token: this.token, wait: 12000 })
      if (d) {
        if ('now' in d) skew = (d.now as number) - Date.now() / 1000
        const text = JSON.stringify({ ...d, now: 0 })
        if (text !== this.last) { this.last = text; this.put({ data: d, error: null, offline: false }) } else this.put({ error: null, offline: false })
      } else this.put({ error: null, offline: false })
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0
      this.put({ error: message(e), offline: status === 0, gone: status === 401 || status === 404 })
    } finally { this.busy = false }
  }
}

export const useLive = <T extends object>(s: LiveStore<T>) => useSyncExternalStore(s.subscribe, s.get)

/** Seconds since 1970, ticking, for waiting times and countdowns. */
export function useNow(on = true) {
  const [t, set] = useState(serverNow)
  useEffect(() => { if (!on) return; const i = setInterval(() => set(serverNow()), 1000); return () => clearInterval(i) }, [on])
  return t
}

/** Runs one action at a time and remembers why the last one failed, so the message can sit beside the button. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const run = async (key: string, f: () => Promise<unknown>) => {
    if (busy) return false
    setBusy(key); setError(null)
    try { await f(); return true } catch (e) { if (alive.current) setError(message(e)); return false } finally { if (alive.current) setBusy(null) }
  }
  return { busy, error, run, clear: () => setError(null) }
}

/** Things said one after another. Each waits for the one before, so nothing a person says is ever dropped. */
export function useQueue() {
  const tail = useRef<Promise<unknown>>(Promise.resolve())
  const [waiting, setWaiting] = useState(0), [error, setError] = useState<string | null>(null)
  const push = (f: () => Promise<unknown>) => {
    setWaiting(n => n + 1); setError(null)
    const done = tail.current.then(async () => { try { await f(); return true } catch (e) { setError(message(e)); return false } finally { setWaiting(n => n - 1) } })
    tail.current = done
    return done
  }
  return { busy: waiting > 0, error, push, clear: () => setError(null) }
}
