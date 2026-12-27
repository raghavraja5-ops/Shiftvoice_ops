import { lazy, useEffect, useMemo, useState } from 'react'
import { useLocation } from 'wouter'
import { auth, type Welcome } from './auth/auth'
import { ChoosePin } from './auth/pin'
import { SignIn } from './auth/sign-in'
import { CallLayer } from './call/screen'
import { api } from './lib/api'
import { BASE } from './lib/base'
import { useLive } from './lib/live'
import { ringElsewhere } from './lib/push'
import { demo, FRAME, Session, SessionContext } from './lib/session'
import type { Role } from './lib/types'
import { Button, Empty, Loading } from './ui/base'

// Staff never download the manager's screens.
const Lead = lazy(() => import('./lead')), Crew = lazy(() => import('./crew'))

/** Everything under /owner, /manager or /staff. The address only picks the sign-in page: what someone sees comes from their account. */
export function Area({ role }: { role: Role }) {
  const [token, setToken] = useState<string | null>(() => FRAME ? demo.get()?.people.find(p => p.key === FRAME)?.token ?? null : auth.get(role))
  const [note, setNote] = useState<string | null>(null), [at, go] = useLocation()
  const enter = (w: Welcome) => { auth.enter(w); setNote(null); if (w.role === role) { setToken(w.token); go(at, { replace: true, state: { scan: !!history.state?.scan } }) } else go(`~${BASE}${w.role}`, { replace: true }) }
  const leave = (why?: string) => {
    if (FRAME) return
    if (token && !why) { void ringElsewhere(token).catch(() => {}); void api('sign-out', {}, { token }).catch(() => {}) }
    auth.leave(role); setNote(why ?? null); setToken(null); go('/')
  }
  if (!token) return <SignIn role={role} note={note} enter={enter} />
  return <SignedIn key={token} token={token} leave={leave} />
}

function SignedIn({ token, leave }: { token: string; leave: (why?: string) => void }) {
  const s = useMemo(() => new Session(token), [token]), { data: d, gone, error } = useLive(s.live)
  useEffect(() => { if (gone) leave('You’ve been signed out. Sign in again.') }, [gone]) // eslint-disable-line
  useEffect(() => { if (d) document.title = `${d.restaurant} · ShiftVoice` }, [d?.restaurant])
  const value = useMemo(() => d && { s, d }, [s, d])
  if (!value) return <div className="mx-auto max-w-2xl px-4 pt-16">{error ? <Empty title="Can’t reach ShiftVoice" action={<Button onClick={() => void s.live.load(true)}>Try again</Button>}>{error}</Empty> : <Loading />}</div>
  const me = value.d.me, out = () => leave()
  return <SessionContext value={value}>{me.sign_in && !me.pin && !FRAME ? <ChoosePin /> : <CallLayer>{me.role === 'staff' ? <Crew leave={out} /> : <Lead leave={out} />}</CallLayer>}</SessionContext>
}
