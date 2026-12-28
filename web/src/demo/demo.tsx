import { ArrowClockwiseIcon, InfoIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { Link, useLocation } from 'wouter'
import { cn } from '@/lib/format'
import { useAction } from '@/lib/live'
import { api, ApiError } from '@/lib/api'
import { Pin } from '@/auth/sign-in'
import { usePhones, type Phones } from '@/lib/ringing'
import { demo, PLACES } from '@/lib/session'
import type { Demo, DemoPerson, Lang, Place } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Choice, IconButton, Mark, Problem, Select, useWide } from '@/ui/base'
import { Device } from './device'

const LANG: Record<string, Lang> = { Tamil: 'ta-IN', Hindi: 'hi-IN', Telugu: 'te-IN', Kannada: 'kn-IN', English: 'en-IN' }

const small = matchMedia('(max-width: 40rem)'), watch = (f: () => void) => { small.addEventListener('change', f); return () => small.removeEventListener('change', f) }

/** The one thing to do next, read from what is really happening in the restaurant. */
function next(d: Demo, p: Phones, fresh?: string): [step: number, text: ReactNode] {
  const of = (key: string | null) => d.people.find(x => x.key === key), star = of(d.star) ?? d.people.find(x => x.role === 'staff')!, owner = d.people.find(x => x.role === 'owner')!, c = p.cover, lang = LANG[star.lang] ?? 'en-IN'
  const rings = of(p.ringing), talks = p.talking.map(of).find(x => x?.role === 'staff')
  if (rings) return [2, <>{rings.name}’s phone is ringing. Tap <strong lang={LANG[rings.lang]} className="font-medium text-ink">{WORDS[LANG[rings.lang] ?? 'en-IN'].answer}</strong>{LANG[rings.lang] !== 'en-IN' && ' (Answer)'}.</>]
  if (c?.state === 'calling' && talks) return [2, <>Speak {talks.lang}, or type in English. Ask who’s calling or for more pay, then say yes or no.</>]
  if (c?.state === 'calling') return [2, <>The next person is being called.</>]
  if (c?.state === 'manager') return [2, <>Nobody has taken it yet. On the iPad, choose someone, offer more pay or run short.</>]
  if (c?.state === 'covered' && c.by) return [3, <>{c.by} is covering for {c.for}. See the roster and pay on the iPad, or press Talk and ask what {c.by} said.</>]
  if (c?.state === 'stopped') return [3, <>{owner.name} chose to run short. Start again to try another way.</>]
  const added = of(fresh ?? null)
  if (added) return [1, <>{added.name} is on the iPhone. If {added.name} can do the same work, {added.name}’s phone can ring when {star.name} can’t come.</>]
  return [1, <>On {star.name}’s phone, tap <strong lang={lang} className="font-medium text-ink">{WORDS[lang].cant}</strong>{lang !== 'en-IN' && ' (I can’t come)'} for tomorrow, then the red button.</>]
}

/** The owner's or manager's iPad next to one staff phone, both live. The phone moves to whoever is being called. */
export function DemoPage() {
  const [place, setPlace] = useState(demo.at), [d, setD] = useState(demo.get), [who, setWho] = useState(d?.star ?? ''), [lead, setLead] = useState('vijay'), [at, setAt] = useState<'desk' | 'phone'>('phone')
  const a = useAction(), wide = useWide(), tiny = useSyncExternalStore(watch, () => small.matches), [, go] = useLocation(), was = useRef<string | null>(null)
  const show = (x: Demo) => { was.current = null; setFresh(''); setWho(x.star); setLead('vijay'); setAt('phone'); setD(x) }
  const [asks, setAsks] = useState(false), [pin, setPin] = useState('')
  const start = (p = place, pin?: string) => a.run('new', async () => {
    setD(null)
    try { show(await demo.start(p, pin)); setAsks(false); setPin('') } catch (e) { if (!(e instanceof ApiError) || e.status !== 401) throw e; setAsks(true); setPin(''); if (pin) throw e }
  })
  const now = usePhones(d, () => void start())
  const open = (p: Place) => { if (a.busy || p === place) return; setPlace(p); demo.open(p); const has = demo.get(p); if (has) show(has); else void start(p) }
  useEffect(() => { if (!d) void start() }, []) // eslint-disable-line
  // The phone follows the ringing, but never away from someone who is still talking.
  const busy = now.talking.includes(who)
  // Someone added on the iPad gets a phone here at once. It opens when their sign-in link is copied or their code is scanned.
  const [fresh, setFresh] = useState(''), want = useRef<string | null>(null), scanned = useRef<number | null>(null), all = now.people?.join()
  const opens = (key: string) => { if (!d?.people.some(p => p.key === key)) { want.current = key; return } want.current = null; setFresh(key); pick(key) }
  useEffect(() => {
    if (!d || !now.people) return
    const add = now.people.filter(k => !d.people.some(p => p.key === k)), gone = d.people.filter(p => !now.people!.includes(p.key)), token = d.people.find(p => p.role === 'owner')?.token
    if (!add.length && !gone.length) return
    let on = true
    void Promise.all(add.map(key => api<DemoPerson>('demo/phone', { key }, { token }))).then(got => {
      if (!on) return
      const x = { ...d, people: [...d.people.filter(p => !gone.includes(p)), ...got.filter(p => !!p)] }
      demo.save(x); setD(x)
      if (gone.some(p => p.key === who)) setWho(x.people.find(p => p.key === x.star)?.key ?? x.people.find(p => p.role === 'staff')!.key)
      if (gone.some(p => p.key === lead)) setLead(x.people.find(p => p.role === 'owner')!.key)
    }, () => {})
    return () => { on = false }
  }, [all]) // eslint-disable-line
  useEffect(() => { if (want.current) opens(want.current) }, [d]) // eslint-disable-line
  useEffect(() => {
    if (!now.people) { scanned.current = null; return }
    const at = now.joined?.at ?? 0
    if (scanned.current !== null && at > scanned.current) opens(now.joined!.key)
    scanned.current = at
  }, [now.joined?.at, !now.people]) // eslint-disable-line
  useEffect(() => {
    const told = (e: MessageEvent) => { if (e.origin === location.origin && typeof e.data?.signIn === 'string') opens(e.data.signIn) }
    addEventListener('message', told)
    return () => removeEventListener('message', told)
  }) // the newest list of people each time
  useEffect(() => { if (busy) return; if (now.ringing && now.ringing !== was.current && d?.people.some(p => p.key === now.ringing && p.role === 'staff')) setWho(now.ringing); was.current = now.ringing }, [now.ringing, busy]) // eslint-disable-line
  const staff = d?.people.filter(p => p.role === 'staff') ?? [], star = staff.find(p => p.key === d?.star), leads = d?.people.filter(p => p.role === 'owner' || (p.role === 'manager' && p.outlet === star?.outlet)).reverse() ?? []
  const [step, text] = d ? next(d, now, who === fresh ? fresh : undefined) : [1, 'Opening the restaurant'], id = d?.people[0].token
  function pick(key: string) { const p = d!.people.find(x => x.key === key)!; if (p.role === 'staff') { setWho(key); setAt('phone') } else { setLead(key); setAt('desk') } }
  const option = (p: DemoPerson) => <option key={p.key} value={p.key}>{p.name}, {p.role === 'staff' ? `${p.lang}, ${p.title.toLowerCase()}` : p.role_name.toLowerCase()}</option>
  if (asks && !d) return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col px-5 pt-[calc(1.5rem+var(--top))] pb-[calc(1.5rem+var(--bottom))]">
      <div className="flex min-h-12 items-center justify-between gap-4"><Link href="/" className="press flex items-center gap-3 rounded-xl font-medium"><Mark />ShiftVoice</Link></div>
      <form className="my-auto grid gap-5 py-10" onSubmit={e => { e.preventDefault(); void start(place, pin) }}>
        <div className="grid gap-2"><h1 className="text-2xl">Open a private copy</h1><p className="text-ink-2">Both screens side by side, in a restaurant only you can see.</p></div>
        <Pin label="PIN" value={pin} onChange={setPin} /><Problem>{a.error}</Problem>
        <Button type="submit" look="primary" busy={!!a.busy} disabled={pin.length < 5}>Open</Button>
      </form>
    </main>
  )
  return (
    <div className="flex h-dvh flex-col bg-well">
      <header className="pt-safe"><div className="flex h-16 items-center gap-2 px-4 lg:gap-6 lg:px-6">
        <Link href="/" aria-label="ShiftVoice, sign in" className="press flex h-10 items-center gap-3 rounded-xl font-medium max-[23rem]:hidden"><Mark /><span className="max-lg:hidden">ShiftVoice</span></Link>
        <Choice label="Restaurant" options={PLACES} value={place} onChange={v => open(v as Place)} className="bg-well-2 max-lg:flex-1 max-sm:[&>button]:px-2 max-[23rem]:[&>button]:px-1 max-[23rem]:[&>button]:text-xs" />
        <span className="hidden flex-1 lg:block" />
        <Button size="sm" look="plain" className="hover:bg-well-2 max-lg:hidden" onClick={() => go('/intro')}>How it works</Button>
        <Button size="sm" look="white" className="max-lg:hidden" busy={!!a.busy} onClick={() => start()} icon={<ArrowClockwiseIcon weight="bold" className="size-4" />}>Start again</Button>
        <IconButton label="How it works" className="bg-canvas lg:hidden" onClick={() => go('/intro')}><InfoIcon weight="bold" className="size-5" /></IconButton>
        <IconButton label="Start again" className="bg-canvas lg:hidden" disabled={!!a.busy} onClick={() => start()}><ArrowClockwiseIcon weight="bold" className="size-5" /></IconButton>
      </div></header>
      <div className="flex min-h-11 items-center gap-3 px-4 pb-3 lg:justify-center lg:px-6">
        <p role="status" className="flex min-w-0 flex-1 items-start gap-3 text-sm text-ink-2 lg:flex-none lg:text-base"><span className="shrink-0 font-medium text-ink">Step {step} of 3</span><span>{text}</span></p>
        {!wide && at === 'desk' && staff.some(p => p.key === now.ringing) && <Button size="sm" look="primary" onClick={() => pick(now.ringing!)}>Open</Button>}
      </div>
      <Problem className="px-4 pb-3 lg:justify-center">{a.error}</Problem>
      {d && !wide && <label className="px-4 pb-3"><span className="sr-only">Whose screen</span><Select value={at === 'phone' ? who : lead} onChange={e => pick(e.target.value)}><optgroup label="iPad">{leads.map(option)}</optgroup><optgroup label="iPhone">{staff.map(option)}</optgroup></Select></label>}
      <main className={cn('flex min-h-0 flex-1 justify-center gap-8 lg:px-6 lg:pb-6', !wide && !tiny && 'pb-6')}>
        {d && <section aria-label="Owner or manager" className={cn('min-h-0 min-w-0 flex-col gap-3', wide ? 'flex flex-[1173_1_0] max-w-[1173px]' : at === 'desk' ? 'flex w-full' : 'hidden')}>
          {wide && <Choice label="Whose iPad" className="self-center bg-well-2" options={leads.map(p => ({ id: p.key, name: `${p.name}, ${p.role_name.toLowerCase()}` }))} value={lead} onChange={setLead} />}
          <div className="min-h-0 flex-1"><Device key={id! + lead} kind="tablet" frame={wide} who={lead} role={leads.find(p => p.key === lead)?.role ?? 'owner'} label="iPad, owner or manager" /></div>
        </section>}
        {d && <section aria-label="Staff" className={cn('min-h-0 min-w-0 flex-col gap-3', wide ? 'flex w-[clamp(17rem,24vw,24.6875rem)] shrink-0' : at === 'phone' ? 'flex w-full' : 'hidden')}>
          {wide && <label><span className="sr-only">Whose iPhone</span><Select value={who} onChange={e => setWho(e.target.value)}>{staff.map(option)}</Select></label>}
          <div className="min-h-0 flex-1"><Device key={id! + who} kind="phone" frame={!tiny} who={who} role="staff" label="iPhone, staff" /></div>
        </section>}
      </main>
    </div>
  )
}
