import { createContext, useContext } from 'react'
import { api, saved } from './api'
import { LiveStore } from './live'
import type { CrewState, Demo, LeadState, Place, State } from './types'

/** The person shown inside one of the drawn devices of the demo. Nobody can switch there. */
export const FRAME = new URLSearchParams(location.search).get('as')

/** Tells the demo page around this device whose sign-in link was just used, so the drawn iPhone opens as them. */
export const signIn = (person: string) => { if (FRAME && parent !== window) parent.postMessage({ signIn: person.split('.').at(-1) }, location.origin) }

/** One signed-in person on this screen: their live data and everything they can do. */
export class Session {
  outlet = ''
  from = ''
  readonly live: LiveStore<State>
  constructor(readonly token: string) {
    this.live = new LiveStore<State>(now => `state?outlet=${this.outlet}&from=${this.from}${now ? `&rev=${now.rev}` : ''}`, token)
  }
  pick = (outlet: string) => { this.outlet = outlet; return this.live.load(true) }
  week = (from: string) => { this.from = from; return this.live.load(true) }
  act = async (kind: string, body: object = {}) => { const r = await api<{ n?: number; means?: string; names?: string[] }>('do', { outlet: this.outlet, ...body, kind }, { token: this.token }); await this.live.load(true); return r! }
  post = async <T,>(path: string, body: object | FormData, wait?: number) => { const r = await api<T>(path, body, { token: this.token, wait }); await this.live.load(true); return r! }
  get = async <T,>(path: string) => (await api<T>(path, undefined, { token: this.token }))!
}

export const SessionContext = createContext<{ s: Session; d: State } | null>(null)
export const useLead = () => useContext(SessionContext) as { s: Session; d: LeadState }
export const useCrew = () => useContext(SessionContext) as { s: Session; d: CrewState }

const KEY = 'sv.demo5', AT = 'sv.place', all = () => saved.get<Partial<Record<Place, Demo>>>(KEY) ?? {}, at = () => saved.get<Place>(AT) ?? 'erode'
export const PLACES: { id: Place; name: string }[] = [{ id: 'erode', name: 'Erode Mess' }, { id: 'dhaba', name: 'Delhi Dhaba' }]
/** The sample restaurants this browser has opened, each kept as it was left. */
export const demo = {
  at,
  get: (place: Place = at()): Demo | null => all()[place] ?? null,
  of: (token: string): Demo | null => Object.values(all()).find(d => d.people.some(p => p.token === token)) ?? null,
  open: (place: Place) => saved.set(AT, place),
  save: (d: Demo) => saved.set(KEY, { ...all(), [d.place]: d }),
  clear: () => saved.set(KEY, { ...all(), [at()]: undefined }),
  async start(place: Place = at(), pin?: string): Promise<Demo> { const d = (await api<Demo>('demo', { place, pin, key: saved.get<string>('sv.judge') }))!; saved.set(AT, place); saved.set(KEY, { ...all(), [place]: d }); return d },
}
