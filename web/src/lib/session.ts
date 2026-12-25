import { createContext, useContext } from 'react'
import { api, saved } from './api'
import { LiveStore } from './live'
import type { Demo, State } from './types'
import { speak } from './voice'

export interface Reply { heard?: string; text: string; lang: string; voice: string | null }

/** One signed-in person on this screen: their live data and everything they can do. */
export class Session {
  outlet = ''
  readonly live: LiveStore<State>
  constructor(readonly token: string) {
    this.live = new LiveStore<State>(now => `state?outlet=${this.outlet}${now ? `&rev=${now.rev}` : ''}`, token)
  }
  pick = (outlet: string) => { this.outlet = outlet; return this.live.load(true) }
  private async send(path: string, body: object | FormData, aloud: boolean) {
    const r = await api<Reply>(path, body, { token: this.token })
    if (aloud) speak(r?.voice)
    await this.live.load(true)
    return r!
  }
  act = (kind: string, body: object = {}, aloud = false) => this.send('do', { outlet: this.outlet, ...body, kind }, aloud)
  say = (what: string | Blob) => {
    const f = new FormData(), rid = crypto.randomUUID?.() ?? String(Math.random())
    f.append('rid', rid); f.append('outlet', this.outlet)
    if (typeof what === 'string') f.append('text', what); else f.append('audio', what, 'talk')
    return this.send('say', f, typeof what !== 'string')
  }
  post = async <T,>(path: string, body: object) => { const r = await api<T>(path, body, { token: this.token }); await this.live.load(true); return r! }
}

export const SessionContext = createContext<{ s: Session; d: State } | null>(null)
export const useSession = () => useContext(SessionContext)!

export const demo = {
  get: () => saved.get<Demo>('sv.demo2'),
  async start() { const d = await api<Demo>('demo', {}); saved.set('sv.demo2', d); return d! },
}
