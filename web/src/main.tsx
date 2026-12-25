import { PhoneIcon } from '@phosphor-icons/react'
import { lazy, StrictMode, Suspense, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Route, Switch, useLocation } from 'wouter'
import { CallLayer } from './call/screen'
import { StartPage } from './demo/start'
import { api, message, saved } from './lib/api'
import { useLive } from './lib/live'
import { ringElsewhere } from './lib/push'
import { useRinging } from './lib/ringing'
import { demo, Session, SessionContext } from './lib/session'
import { Button, Empty, Loading, Toasts } from './ui/base'
import './styles.css'

// Staff never download the manager's screens.
const Lead = lazy(() => import('./lead'))
const CrewPage = lazy(() => import('./crew/crew').then(m => ({ default: m.CrewPage })))
const DemoPage = lazy(() => import('./demo/demo').then(m => ({ default: m.DemoPage })))

// Read once: a screen inside the side-by-side view, or a one-time sign-in link.
const as = new URLSearchParams(location.search).get('as')
const invite = new URLSearchParams(location.hash.slice(1)).get('join')
if (invite) history.replaceState(null, '', '/')
const TOKEN = 'sv.token3'

function App() {
  const [token, setToken] = useState<string | null>(() => as ? demo.get()?.people.find(p => p.key === as)?.token ?? null : saved.get(TOKEN))
  const [note, setNote] = useState<string | null>(null), [joining, setJoining] = useState(!!invite), [, go] = useLocation()
  const enter = (t: string) => { if (!as) saved.set(TOKEN, t); setNote(null); setToken(t) }
  useEffect(() => { if (invite) api<{ token: string }>('join', { code: invite }).then(d => enter(d!.token), e => setNote(message(e))).finally(() => setJoining(false)) }, []) // eslint-disable-line
  const leave = (why?: string) => { if (token && !why) void ringElsewhere(token).catch(() => {}); if (!as) saved.set(TOKEN, null); if (why) demo.clear(); setNote(why ?? null); setToken(null); go('/') }
  if (joining) return <div className="mx-auto max-w-md p-6"><Loading /></div>
  if (!token) return <StartPage note={note} enter={p => { go('/'); enter(p.token) }} />
  return <><SignedIn key={token} token={token} leave={leave} />{!as && <PassPhone token={token} enter={t => { go('/'); enter(t) }} />}</>
}

function SignedIn({ token, leave }: { token: string; leave: (why?: string) => void }) {
  const s = useMemo(() => new Session(token), [token])
  const { data: d, gone, error } = useLive(s.live)
  useEffect(() => { if (gone) leave('You’ve been signed out. Ask your manager for a new link, or open the sample restaurant.') }, [gone]) // eslint-disable-line
  const value = useMemo(() => d && { s, d }, [s, d])
  if (!value) return <div className="mx-auto max-w-2xl px-4 pt-16">{error ? <Empty title="Can’t reach ShiftVoice" action={<Button onClick={() => void s.live.load(true)}>Try again</Button>}>{error}</Empty> : <Loading />}</div>
  return <SessionContext value={value}><CallLayer>{value.d.me.role === 'staff' ? <CrewPage leave={() => leave()} /> : <Lead leave={() => leave()} />}</CallLayer></SessionContext>
}

/** On one device, the sample restaurant offers to become the person whose phone is ringing. */
function PassPhone({ token, enter }: { token: string; enter: (token: string) => void }) {
  const [d] = useState(demo.get), mine = d?.people.find(p => p.token === token), key = useRinging(mine ? d : null), p = d?.people.find(x => x.key === key)
  if (!mine || !p || p.token === token) return null
  return <button type="button" onClick={() => enter(p.token)} className="enter press fixed inset-x-4 lg:bottom-6 bottom-[calc(6.25rem+env(safe-area-inset-bottom))] z-30 mx-auto flex h-14 max-w-sm items-center gap-3 rounded-full bg-ink pr-2 text-sm pl-5 font-medium text-canvas shadow-float"><span className="min-w-0 flex-1 truncate text-left">{p.name}’s phone is ringing</span><span className="inline-flex h-10 items-center gap-2 rounded-full bg-mint px-4 text-sm text-ink"><PhoneIcon weight="fill" className="size-4" />Open</span></button>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Suspense fallback={<div className="mx-auto max-w-2xl px-4 pt-16"><Loading /></div>}><Switch><Route path="/demo" component={DemoPage} /><Route component={App} /></Switch></Suspense>
    <Toasts />
  </StrictMode>,
)
if (import.meta.env.PROD) navigator.serviceWorker?.register('/sw.js').catch(() => {})
