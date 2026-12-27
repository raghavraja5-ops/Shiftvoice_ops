import { lazy, StrictMode, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Redirect, Route, Router, Switch, useLocation } from 'wouter'
import { Area } from './area'
import { AREAS, auth, type Welcome } from './auth/auth'
import { SignIn } from './auth/sign-in'
import { PAGES } from './lead/pages'
import { api, message, saved } from './lib/api'
import { BASE } from './lib/base'
import { demo } from './lib/session'
import type { Place, Role } from './lib/types'
import { Loading, Toasts } from './ui/base'
import './styles.css'

const JudgesPage = lazy(() => import('./auth/judges').then(m => ({ default: m.JudgesPage })))
const DemoPage = lazy(() => import('./demo/demo').then(m => ({ default: m.DemoPage })))
const Intro = lazy(() => import('./demo/intro').then(m => ({ default: m.Intro })))

// Read once: which drawn device this screen is in, or a one-time sign-in link.
const frame = new URLSearchParams(location.search).get('frame')
if (frame) document.documentElement.dataset.frame = frame
const invite = new URLSearchParams(location.hash.slice(1)).get('join')
if (invite) history.replaceState(null, '', BASE)
let used = false
// The private link for reviewers. Kept by this browser and taken out of the address, so a screenshot or a copied address doesn't pass it on.
const query = new URLSearchParams(location.search), key = query.get('key')
if (key && /\/judges\/?$/.test(location.pathname)) { saved.set('sv.judge', key); query.delete('key'); history.replaceState(null, '', location.pathname + (query.size ? `?${query}` : '')) }

/** The front door: a sign-in link, the area this browser was in last, or the sign-in form. Older addresses such as /schedule still arrive. */
function Entry() {
  const [at, go] = useLocation(), [note, setNote] = useState<string | null>(null), [joining, setJoining] = useState(!!invite && !used)
  const page = (role: Role) => `/${role}${role !== 'staff' && PAGES.some(p => p.to === at) ? at.replace(/\/$/, '') : ''}`
  const enter = (w: Welcome) => { auth.enter(w); go(page(w.role), { replace: true }) }
  useEffect(() => { if (!joining || used) return; used = true; api<Welcome>('join', { code: invite }).then(w => enter(w!), e => { setNote(message(e)); setJoining(false) }) }, []) // eslint-disable-line
  if (joining) return <div className="mx-auto max-w-md p-6"><Loading /></div>
  const last = note ? null : auth.last()
  if (last) return <Redirect replace to={page(last)} />
  return <SignIn note={note} enter={enter} />
}

function IntroPage() {
  const [, go] = useLocation()
  return <Intro done={(place?: Place) => { if (place) demo.open(place); go(place ? '/demo' : '/') }} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Router base={BASE.slice(0, -1)}>
      <Suspense fallback={<div className="mx-auto max-w-2xl px-4 pt-16"><Loading /></div>}><Switch>
        {AREAS.map(a => <Route key={a.id} path={`/${a.id}`} nest><Area key={a.id} role={a.id} /></Route>)}
        <Route path="/judges" component={JudgesPage} /><Route path="/demo" component={DemoPage} /><Route path="/intro" component={IntroPage} />
        <Route component={Entry} />
      </Switch></Suspense>
      <Toasts />
    </Router>
  </StrictMode>,
)
if (import.meta.env.PROD) navigator.serviceWorker?.register(BASE + 'sw.js').catch(() => {})
