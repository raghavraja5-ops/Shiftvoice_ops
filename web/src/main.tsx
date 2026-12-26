import { PhoneIcon } from '@phosphor-icons/react'
import { lazy, StrictMode, Suspense, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Route, Router, Switch, useLocation } from 'wouter'
import { BASE } from './lib/base'
import { CallLayer } from './call/screen'
import { Intro } from './demo/intro'
import { StartPage } from './demo/start'
import { api, message, saved } from './lib/api'
import { useLive } from './lib/live'
import { ringElsewhere } from './lib/push'
import { usePhones } from './lib/ringing'
import { demo, FRAME as as, Session, SessionContext } from './lib/session'
import type { Place } from './lib/types'
import { Button, Empty, Loading, Toasts } from './ui/base'
import './styles.css'

// Staff never download the manager's screens.
const Lead = lazy(() => import('./lead'))
const CrewPage = lazy(() => import('./crew/crew').then(m => ({ default: m.CrewPage })))
const DemoPage = lazy(() => import('./demo/demo').then(m => ({ default: m.DemoPage })))

// Read once: which drawn device this screen is in, or a one-time sign-in link.
const frame = new URLSearchParams(location.search).get('frame')
if (frame) document.documentElement.dataset.frame = frame
const invite = new URLSearchParams(location.hash.slice(1)).get('join')
if (invite) history.replaceState(null, '', BASE)
const TOKEN = 'sv.token5', SEEN = 'sv.seen'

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
  useEffect(() => { if (gone) leave('You’ve been signed out. Ask your manager for a new link, or open a sample restaurant.') }, [gone]) // eslint-disable-line
  const value = useMemo(() => d && { s, d }, [s, d])
  if (!value) return <div className="mx-auto max-w-2xl px-4 pt-16">{error ? <Empty title="Can’t reach ShiftVoice" action={<Button onClick={() => void s.live.load(true)}>Try again</Button>}>{error}</Empty> : <Loading />}</div>
  return <SessionContext value={value}><CallLayer>{value.d.me.role === 'staff' ? <CrewPage leave={() => leave()} /> : <Lead leave={() => leave()} />}</CallLayer></SessionContext>
}

/** On one device, the sample restaurant offers to become the person whose phone is ringing. */
function PassPhone({ token, enter }: { token: string; enter: (token: string) => void }) {
  const [d] = useState(() => demo.of(token)), mine = d?.people.find(p => p.token === token), key = usePhones(d).ringing, p = d?.people.find(x => x.key === key)
  if (!mine || !p || p.token === token) return null
  return <button type="button" onClick={() => enter(p.token)} className="enter press fixed inset-x-4 bottom-[calc(5.5rem+var(--bottom))] z-30 mx-auto flex h-14 max-w-sm items-center gap-4 rounded-xl bg-ink pr-2 pl-5 text-sm font-medium text-canvas lg:bottom-6"><span className="min-w-0 flex-1 truncate text-left">{p.name}’s phone is ringing</span><span className="inline-flex h-10 items-center gap-2 rounded-lg bg-canvas pr-4 pl-3.5 text-ink"><PhoneIcon weight="fill" className="size-4" />Open</span></button>
}

/** The intro comes up by itself once, before anything else, and stays reachable after that. */
function Pages() {
  const [seen, setSeen] = useState(() => !!(as || invite || saved.get(SEEN) || saved.get(TOKEN))), [at, go] = useLocation()
  const done = (place?: Place) => { saved.set(SEEN, true); if (place) demo.open(place); go('/demo'); setSeen(true) }
  if (!seen || at === '/intro') return <Intro done={done} />
  return <Switch><Route path="/demo" component={DemoPage} /><Route component={App} /></Switch>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Router base={BASE.slice(0, -1)}>
      <Suspense fallback={<div className="mx-auto max-w-2xl px-4 pt-16"><Loading /></div>}><Pages /></Suspense>
      <Toasts />
    </Router>
  </StrictMode>,
)
if (import.meta.env.PROD) navigator.serviceWorker?.register(BASE + 'sw.js').catch(() => {})
