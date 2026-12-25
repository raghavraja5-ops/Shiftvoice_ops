import { lazy, StrictMode, Suspense, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Route, Switch, useLocation } from 'wouter'
import { api, message, saved } from './lib/api'
import { useLive } from './lib/live'
import { demo, Session, SessionContext } from './lib/session'
import { Button, Empty, Loading, Toasts } from './ui/base'
import './styles.css'

// Each kind of person only downloads their own screens.
const MenuPage = lazy(() => import('./customer/menu').then(m => ({ default: m.MenuPage })))
const OrderPage = lazy(() => import('./customer/order').then(m => ({ default: m.OrderPage })))
const BookPage = lazy(() => import('./customer/book').then(m => ({ default: m.BookPage })))
const DemoPage = lazy(() => import('./demo/demo').then(m => ({ default: m.DemoPage })))
const StartPage = lazy(() => import('./staff/start').then(m => ({ default: m.StartPage })))
const CookPage = lazy(() => import('./staff/cook').then(m => ({ default: m.CookPage })))
const Desk = lazy(() => import('./staff/desk').then(m => ({ default: m.Desk })))

// Read once: a phone inside the three-phone view, or a one-time invite link.
const as = new URLSearchParams(location.search).get('as')
const invite = new URLSearchParams(location.hash.slice(1)).get('join')
if (invite) history.replaceState(null, '', '/')

function Staff() {
  const [token, setToken] = useState<string | null>(() => as ? demo.get()?.people.find(p => p.key === as)?.token ?? null : saved.get('sv.token'))
  const [note, setNote] = useState<string | null>(null), [joining, setJoining] = useState(!!invite)
  const [, go] = useLocation()
  useEffect(() => { if (invite && joining) api<{ token: string }>('join', { code: invite }).then(d => { saved.set('sv.token', d!.token); setToken(d!.token) }, e => setNote(message(e))).finally(() => setJoining(false)) }, []) // eslint-disable-line
  const leave = (why?: string) => { if (!as) saved.set('sv.token', null); if (why) saved.set('sv.demo2', null); setNote(why ?? null); setToken(null); go('/') }
  if (joining) return <div className="mx-auto max-w-md p-6"><Loading /></div>
  if (!token) return <StartPage note={note} enter={p => { if (!as) saved.set('sv.token', p.token); setNote(null); setToken(p.token) }} />
  return <SignedIn key={token} token={token} leave={leave} />
}

function SignedIn({ token, leave }: { token: string; leave: (why?: string) => void }) {
  const s = useMemo(() => new Session(token), [token])
  const { data: d, gone, error } = useLive(s.live)
  useEffect(() => { if (d) s.outlet = d.outlet }, [s, d])
  useEffect(() => { if (gone) leave('You’ve been signed out. Ask your manager for a new invite, or open the sample restaurant.') }, [gone]) // eslint-disable-line
  const value = useMemo(() => d && { s, d }, [s, d])
  if (!value) return <div className="mx-auto max-w-2xl px-4 pt-16">{error ? <Empty title="Can’t reach ShiftVoice" action={<Button onClick={() => void s.live.load(true)}>Try again</Button>}>{error}</Empty> : <Loading />}</div>
  return (
    <SessionContext value={value}>
      {value.d.me.role === 'cook' ? <CookPage leave={() => leave()} /> : (
        <Desk leave={() => leave()} />
      )}
    </SessionContext>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Suspense fallback={<div className="mx-auto max-w-2xl px-4 pt-16"><Loading /></div>}><Switch>
      <Route path="/menu/:r">{p => <MenuPage r={p.r} />}</Route>
      <Route path="/order/:track">{p => <OrderPage track={p.track} />}</Route>
      <Route path="/book/:r">{p => <BookPage r={p.r} />}</Route>
      <Route path="/demo" component={DemoPage} />
      <Route component={Staff} />
    </Switch></Suspense>
    <Toasts />
  </StrictMode>,
)
if (import.meta.env.PROD) navigator.serviceWorker?.register('/sw.js').catch(() => {})
