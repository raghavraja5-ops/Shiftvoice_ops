import { CalendarBlankIcon, HeartIcon } from '@phosphor-icons/react'
import { useMemo, useRef, useState } from 'react'
import { Link, useLocation } from 'wouter'
import { api, saved } from '@/lib/api'
import { cn, plural, rupees } from '@/lib/format'
import { LiveStore, useAction, useLive } from '@/lib/live'
import type { PublicMenu } from '@/lib/types'
import { Button, Choice, Empty, inputClass, Loading, Panel, Problem, Sheet, Stepper, Veg } from '@/ui/base'

const visitor = () => { let v = saved.get<string>('sv.visitor'); if (!v) { v = Array.from(crypto.getRandomValues(new Uint8Array(12)), b => b.toString(16).padStart(2, '0')).join(''); saved.set('sv.visitor', v) } return v }

export function MenuPage({ r }: { r: string }) {
  const start = new URLSearchParams(location.search)
  const [outlet, setOutlet] = useState(start.get('outlet') ?? 'indiranagar')
  const table = start.get('table')
  const store = useMemo(() => new LiveStore<PublicMenu>(() => `menu?r=${encodeURIComponent(r)}&outlet=${outlet}`), [r, outlet])
  const { data: d, gone, error } = useLive(store)
  const [, go] = useLocation()
  const [cart, setCart] = useState<Record<string, number>>({}), [review, setReview] = useState(false), [name, setName] = useState('')
  const [wanted, setWanted] = useState<string[]>([])
  const [vegOnly, setVegOnly] = useState(false)
  const a = useAction(), sections = useRef<Record<string, HTMLElement | null>>({})
  if (gone) return <Empty title="This menu link has expired">Ask the restaurant for a new one.</Empty>
  if (!d) return <div className="mx-auto max-w-2xl px-4 pt-6">{error ? <Empty title="Can’t open the menu" action={<Button onClick={() => void store.load(true)}>Try again</Button>}>{error}</Empty> : <Loading />}</div>

  const can = (x: PublicMenu['items'][number]) => table ? x.sell : x.deliver
  const lines = d.items.filter(x => cart[x.id]).map(x => ({ x, n: cart[x.id] })), total = lines.reduce((n, l) => n + l.x.price * l.n, 0), count = lines.reduce((n, l) => n + l.n, 0)
  const gone_ = lines.filter(l => !can(l.x) || (l.x.left !== null && l.n > l.x.left))
  const set = (id: string, n: number) => setCart(c => ({ ...c, [id]: n }))
  const want = (id: string) => { setWanted(w => [...w, id]); api('wanted', { r, outlet, dish: id, who: visitor() }).catch(() => setWanted(w => w.filter(x => x !== id))) }
  const order = () => a.run('order', async () => { const o = await api<{ track: string }>('order', { r, outlet, table, name, lines: lines.map(l => [l.x.id, l.n]) }); go(`/order/${o!.track}`) })
  const courses = d.courses.map(c => ({ c, items: d.items.filter(x => x.course === c && (!vegOnly || x.veg)) })).filter(g => g.items.length)
  return (
    <div className="mx-auto min-h-dvh max-w-2xl pb-[calc(7rem+env(safe-area-inset-bottom))]">
      <header className="pt-safe"><div className="flex items-start justify-between gap-3 px-5 pt-5 pb-4"><div><h1 className="text-2xl font-semibold">{d.restaurant}</h1><p className="text-sm text-ink-2">{table ? `Table ${table}, ` : ''}{d.outlets.find(o => o.id === d.outlet)?.name}</p></div><Button size="sm" render={<Link href={`/book/${r}`} />} nativeButton={false}><CalendarBlankIcon weight="bold" className="size-4" />Book a table</Button></div></header>
      <nav aria-label="Courses" className="no-bar sticky top-0 z-10 flex gap-2 overflow-x-auto bg-canvas px-4 py-2.5">
        <button type="button" aria-pressed={vegOnly} onClick={() => setVegOnly(v => !v)} className={cn('press flex h-10 shrink-0 items-center gap-2 rounded-full bg-surface px-4 text-sm font-semibold shadow-card', vegOnly && 'bg-brand-soft text-brand-ink')}><Veg veg />Veg only</button>
        {courses.map(g => <button key={g.c} type="button" onClick={() => sections.current[g.c]?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })} className="press h-10 shrink-0 rounded-full px-3 text-sm font-semibold text-ink-2 hover:bg-fill">{g.c}</button>)}
      </nav>
      <main className="grid gap-7 px-4 pt-2">
        {!table && d.outlets.length > 1 && <Choice label="Outlet" options={d.outlets} value={d.outlet} onChange={o => { setOutlet(o); setCart({}) }} />}
        {courses.map(g => (
          <section key={g.c} ref={e => { sections.current[g.c] = e }} className="scroll-mt-16"><h2 className="mb-2.5 px-1 text-lg font-semibold">{g.c}</h2>
            <Panel>{g.items.map(x => (
              <div key={x.id} data-dish={x.id} className="flex min-h-18 items-center gap-3 border-t border-line px-4 py-3 first:border-0">
                <Veg veg={x.veg} className="self-start mt-1" />
                <div className="min-w-0 flex-1"><p className={cn('font-medium', !can(x) && 'text-ink-2')}>{x.name}</p><p className="flex items-center gap-2 text-sm text-ink-2 tabular-nums">{rupees(x.price)}{!can(x) && <span className="font-semibold text-bad">Finished</span>}{can(x) && x.left !== null && <span className="font-semibold text-warn">Only {x.left} left</span>}</p></div>
                {can(x) ? cart[x.id] ? <Stepper small label={x.name} value={cart[x.id]} max={Math.min(20, x.left ?? 20)} onChange={n => set(x.id, n)} /> : <Button size="sm" aria-label={`Add ${x.name}`} onClick={() => set(x.id, 1)}>Add</Button>
                  : !x.sell && (wanted.includes(x.id) ? <span className="flex h-9 items-center gap-1.5 text-sm text-ink-2"><HeartIcon weight="fill" className="size-4" />Noted</span> : <Button size="sm" aria-label={`I wanted this: ${x.name}`} onClick={() => want(x.id)}>I wanted this</Button>)}
              </div>
            ))}</Panel>
          </section>
        ))}
        <p className="px-1 text-center text-sm text-ink-3">Sample restaurant. No real food or payment.</p>
      </main>
      {count > 0 && <div className="enter fixed inset-x-0 bottom-0 z-20 bg-canvas px-4 pt-2 pb-safe"><Button look="primary" size="lg" className="mx-auto flex w-full max-w-xl [&>span]:w-full [&>span]:justify-between" onClick={() => setReview(true)}><span>{plural(count, 'item')} · {rupees(total)}</span><span>Review order</span></Button></div>}
      <Sheet open={review && count > 0} onClose={() => { setReview(false); a.clear() }} title="Your order" note={table ? `Table ${table}` : `From ${d.outlets.find(o => o.id === d.outlet)?.name}. Pay when it arrives.`}
        footer={<><Problem>{a.error ?? (gone_[0] ? `${gone_[0].x.name} ${can(gone_[0].x) ? `has only ${gone_[0].x.left} left` : 'just finished'}. Change it to continue.` : null)}</Problem><Button look="primary" size="lg" busy={!!a.busy} disabled={!name.trim() || gone_.length > 0} onClick={order}>Place order · {rupees(total)}</Button></>}>
        <div className="divide-y divide-line">{lines.map(({ x, n }) => <div key={x.id} className="flex min-h-16 items-center gap-3 py-2"><div className="min-w-0 flex-1"><p className="font-medium">{x.name}</p><p className="text-sm text-ink-2 tabular-nums">{rupees(x.price * n)}</p></div>{can(x) ? <Stepper small label={x.name} value={n} max={Math.min(20, x.left ?? 20)} onChange={v => set(x.id, v)} /> : <Button size="sm" look="danger" onClick={() => set(x.id, 0)}>Remove</Button>}</div>)}</div>
        <label className="mt-4 mb-1 grid gap-2 text-sm font-semibold">Your name<input value={name} onChange={e => setName(e.target.value)} maxLength={30} autoComplete="given-name" enterKeyHint="done" className={cn(inputClass, 'font-normal')} /></label>
      </Sheet>
    </div>
  )
}
