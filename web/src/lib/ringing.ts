import { useEffect, useState } from 'react'
import { api } from './api'
import type { Demo } from './types'

/** What is happening on the phones of the sample restaurant: who's ringing, who's talking, and how the search for cover stands. */
export interface Phones { ringing: string | null; talking: string[]; cover: { state: 'calling' | 'manager' | 'covered' | 'stopped'; for: string | null; by: string | null } | null; people: string[] | null; joined: { key: string; at: number } | null }
const QUIET: Phones = { ringing: null, talking: [], cover: null, people: null, joined: null }
export function usePhones(d: Demo | null, onGone?: () => void) {
  const [now, setNow] = useState(QUIET), token = d?.people.find(p => p.role === 'owner')?.token
  useEffect(() => {
    setNow(QUIET)
    if (!token) return
    let on = true
    const look = () => { if (!document.hidden) api<{ calls: { person: string; state: string }[]; cover: Phones['cover']; people: string[]; joined: Phones['joined'] }>('ringing', undefined, { token }).then(r => {
      if (on && r) setNow({ ringing: r.calls.find(c => c.state === 'ringing')?.person ?? null, talking: r.calls.filter(c => c.state === 'live').map(c => c.person), cover: r.cover, people: r.people, joined: r.joined })
    }, e => { if (on && e.status === 401) onGone?.() }) }
    look(); const i = setInterval(look, 1500)
    return () => { on = false; clearInterval(i) }
  }, [token]) // eslint-disable-line
  return now
}
