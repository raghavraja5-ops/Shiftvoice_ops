import { CaretRightIcon, MagnifyingGlassIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { clock, cn, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { Dish, Stop } from '@/lib/types'
import { wordsFor } from '@/lib/words'
import { Badge, Button, Choice, Empty, inputClass, notify, Panel, Problem, Section, Sheet, Stepper, Veg } from '@/ui/base'
import { PageTitle } from './shell'

export function DishState({ x }: { x: Dish }) {
  const { d } = useSession(), w = wordsFor(d.me.role, d.me.lang)
  if (!x.sell) return <Badge tone="bad">{w.off}</Badge>
  if (x.left !== null) return <Badge tone="warn">{x.left} {d.me.role === 'cook' ? w.low : 'left'}</Badge>
  if (!x.deliver) return <Badge tone="warn">Tables only</Badge>
  return null
}

export function DishList({ dishes, onPick, find }: { dishes: Dish[]; onPick?: (x: Dish) => void; find: string }) {
  const { d } = useSession()
  const shown = dishes.filter(x => x.name.toLowerCase().includes(find.trim().toLowerCase()))
  if (!shown.length) return <Panel><Empty title="No dish with that name">Try a shorter word.</Empty></Panel>
  return d.courses.map(c => {
    const xs = shown.filter(x => x.course === c)
    return xs.length > 0 && (
      <Section key={c} title={c}><Panel>{xs.map(x => {
        const row = <><Veg veg={x.veg} /><span className="min-w-0 flex-1"><span className={cn('block font-medium', !x.sell && 'text-ink-2')}>{x.name}</span>{(x.price !== undefined || x.why) && <span className="block text-sm text-ink-2 tabular-nums">{x.why ? `No ${x.why.toLowerCase()}` : rupees(x.price!)}</span>}</span><DishState x={x} />{onPick && <CaretRightIcon weight="bold" className="size-4 text-ink-3" />}</>
        const look = 'flex min-h-15 w-full items-center gap-3 border-t border-line px-4 py-2 text-left first:border-0'
        return onPick ? <button key={x.id} type="button" onClick={() => onPick(x)} className={cn('press-row hover:bg-fill', look)}>{row}</button> : <div key={x.id} className={look}>{row}</div>
      })}</Panel></Section>
    )
  })
}

/** Change one dish by hand. */
export function DishSheet({ x, outlet, onClose, done }: { x: Dish | null; outlet: string; onClose: () => void; done?: (text: string) => void }) {
  const { d } = useSession(), w = wordsFor(d.me.role, d.me.lang)
  const [last, setLast] = useState(x)
  if (x && x !== last) setLast(x)
  return <Sheet open={!!x} onClose={onClose} title={last?.name ?? ''} note={last && (last.sell ? last.left !== null ? `${last.left} ${w.low}` : w.on : `${w.off}, ${clock(last.since!)}`)}>{last && <DishActions key={last.id} x={last} outlet={outlet} close={onClose} done={done} />}</Sheet>
}
function DishActions({ x, outlet, close, done }: { x: Dish; outlet: string; close: () => void; done?: (text: string) => void }) {
  const { s, d } = useSession()
  const a = useAction(), w = wordsFor(d.me.role, d.me.lang)
  const [left, setLeft] = useState(x.left ?? 5)
  const can = d.can.includes('stock.report')
  const why = x.why ? d.stops.find(t => t.name === x.why && t.outlet === outlet) : null
  const report = (action: string, item = x.id, n?: number) => a.run(action, async () => { const r = await s.act('report', { action, item, left: n, outlet }); close(); if (done) done(r.text); else notify(r.text) })
  return (
    <div className="grid gap-3 pt-1">
      {can && x.sell && <>
        <div className="flex items-center justify-between gap-3 rounded-2xl border border-line p-3 pl-4"><span className="font-medium">{w.plates}</span><Stepper label={w.plates} value={left} min={1} max={50} onChange={setLeft} /></div>
        <Button size="lg" busy={a.busy === 'low'} onClick={() => report('low', x.id, left)}>{w.save}</Button>
        <Button size="lg" look="primary" busy={a.busy === 'finished'} onClick={() => report('finished')}>{w.finish}</Button>
      </>}
      {can && !x.sell && <Button size="lg" look="primary" busy={a.busy === 'back'} onClick={() => report('back', why?.item ?? x.id)}>{x.why ? d.me.role === 'cook' ? `${x.why} ${w.back}` : `${x.why} is back` : w.back}</Button>}
      {!x.sell && d.can.includes('demand.note') && <Button size="lg" busy={a.busy === 'asked'} onClick={() => a.run('asked', async () => { await s.act('asked', { item: x.id, outlet }); close(); notify('Added to tonight’s count') })}>A guest asked for this</Button>}
      {!can && x.sell && <p className="text-ink-2">Only the kitchen or a manager can change this.</p>}
      <Problem>{a.error}</Problem>
    </div>
  )
}

export function StockPage() {
  const { d } = useSession()
  const outs = Object.keys(d.menu)
  const [at, setAt] = useState(outs[0]), [find, setFind] = useState(''), [open, setOpen] = useState<string | null>(null)
  const outlet = outs.includes(at) ? at : outs[0], dishes = d.menu[outlet], off = dishes.filter(x => !x.sell).length
  return (
    <>
      <PageTitle title="Menu" note={off ? `${off} of ${dishes.length} dishes finished` : `All ${dishes.length} dishes available`} />
      <div className="grid max-w-2xl gap-5">
        {outs.length > 1 && <Choice label="Outlet" options={d.outlets.filter(o => outs.includes(o.id))} value={outlet} onChange={setAt} />}
        <div className="relative"><MagnifyingGlassIcon className="pointer-events-none absolute top-3.5 left-3.5 size-5 text-ink-3" /><input type="search" value={find} onChange={e => setFind(e.target.value)} placeholder="Find a dish" aria-label="Find a dish" className={cn(inputClass, 'pl-11')} /></div>
        <DishList dishes={dishes} find={find} onPick={x => setOpen(x.id)} />
      </div>
      <DishSheet x={dishes.find(x => x.id === open) ?? null} outlet={outlet} onClose={() => setOpen(null)} />
    </>
  )
}

export const stopNote = (x: Stop) => [x.mode === 'low' ? `${x.left} left` : null, x.dishes.length > 1 || x.dishes[0] !== x.name ? x.dishes.join(', ') : null, `${x.mode === 'low' ? 'counted' : 'since'} ${clock(x.at)}`].filter(Boolean).join(', ')
export function StopRow({ x }: { x: Stop }) {
  const { s, d } = useSession()
  const a = useAction()
  return (
    <div className="grid gap-2 border-t border-line px-4 py-3 first:border-0">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1"><p className="font-medium">{x.name}{d.outlets.length > 1 && d.outlet === 'all' && <span className="font-normal text-ink-2"> · {d.outlets.find(o => o.id === x.outlet)?.name}</span>}</p><p className="text-sm text-ink-2">{stopNote(x)}</p></div>
        {d.can.includes('stock.report') && <Button size="sm" busy={!!a.busy} onClick={() => a.run('b', async () => notify((await s.act('report', { action: 'back', item: x.item, outlet: x.outlet })).text))}>It’s back</Button>}
      </div>
      <Problem>{a.error}</Problem>
    </div>
  )
}
