import { createContext, useContext } from 'react'
import { api, saved } from './api'
import { LiveStore } from './live'
import type { CrewState, Demo, LeadState, State } from './types'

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
  act = async (kind: string, body: object = {}) => { const r = await api<{ n?: number; means?: string }>('do', { outlet: this.outlet, ...body, kind }, { token: this.token }); await this.live.load(true); return r! }
  post = async <T,>(path: string, body: object) => { const r = await api<T>(path, body, { token: this.token }); await this.live.load(true); return r! }
  get = async <T,>(path: string) => (await api<T>(path, undefined, { token: this.token }))!
}

export const SessionContext = createContext<{ s: Session; d: State } | null>(null)
export const useLead = () => useContext(SessionContext) as { s: Session; d: LeadState }
export const useCrew = () => useContext(SessionContext) as { s: Session; d: CrewState }

const KEY = 'sv.demo4'
export const demo = {
  get: () => saved.get<Demo>(KEY),
  clear: () => saved.set(KEY, null),
  async start() { const d = await api<Demo>('demo', {}); saved.set(KEY, d); return d! },
}
