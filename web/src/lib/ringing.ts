import { useEffect, useState } from 'react'
import { api } from './api'
import type { Demo } from './types'

/** Whose phone is ringing in the sample restaurant. */
export function useRinging(d: Demo | null) {
  const [who, setWho] = useState<string | null>(null), token = d?.people.find(p => p.role === 'owner')?.token
  useEffect(() => {
    if (!token) return
    let on = true
    const look = () => { if (!document.hidden) api<{ calls: { person: string; state: string }[] }>('ringing', undefined, { token }).then(r => { if (on) setWho(r?.calls.find(c => c.state === 'ringing')?.person ?? null) }, () => {}) }
    look(); const i = setInterval(look, 1500)
    return () => { on = false; clearInterval(i) }
  }, [token])
  return who
}
