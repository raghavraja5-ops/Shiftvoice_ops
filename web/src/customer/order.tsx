import { CheckCircleIcon, XCircleIcon } from '@phosphor-icons/react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'wouter'
import { api } from '@/lib/api'
import { cn, plural, rupees } from '@/lib/format'
import { LiveStore, useAction, useLive } from '@/lib/live'
import type { Tracked } from '@/lib/types'
import { difference, Picks, type Pick } from '@/staff/orders'
import { Button, Confirm, Empty, Loading, Panel, Problem, Veg } from '@/ui/base'

export function OrderPage({ track }: { track: string }) {
  const store = useMemo(() => new LiveStore<Tracked>(() => `order/${encodeURIComponent(track)}`), [track])
  const { data: o, gone, error } = useLive(store)
  const a = useAction()
  const [pick, setPick] = useState<string | null>(null), [cancel, setCancel] = useState(false)
  const open = !!o?.open, badName = o?.bad?.name
  useEffect(() => { document.title = open ? `${badName} just finished` : 'Your order'; if (open) navigator.vibrate?.([120, 80, 120]); setPick(null) }, [open, badName])
  if (gone) return <Empty title="This order link has expired">Ask the restaurant for help.</Empty>
  if (!o) return <div className="mx-auto max-w-xl px-4 pt-6">{error ? <Empty title="Can’t open your order" action={<Button onClick={() => void store.load(true)}>Try again</Button>}>{error}</Empty> : <Loading rows={3} />}</div>

  const act = (how: string, to?: string) => a.run(how, async () => { try { await api(`order/${encodeURIComponent(track)}`, { how, to }) } finally { await store.load(true) } setCancel(false); setPick(null) })
  const swap = o.swaps?.find(x => x.id === pick)
  const options: Pick[] = !o.open ? [] : [...o.swaps!.map(x => ({ id: x.id, name: <span className="flex items-center gap-2.5"><Veg veg={x.veg} />{x.name}</span>, detail: difference(x.diff) })), ...(o.keep ? [{ id: 'drop', name: `Remove ${o.bad!.name}`, detail: `−${rupees(o.bad!.price * o.bad!.n)}` }] : [])]
  const total = swap ? o.total + swap.diff : pick === 'drop' ? o.total - o.bad!.price * o.bad!.n : o.total
  const dead = o.state === 'cancelled'
  return (
    <div className={cn('mx-auto min-h-dvh max-w-xl', open && 'pb-[calc(12rem+env(safe-area-inset-bottom))]')}>
      <header className="pt-safe"><div className="flex h-15 items-center justify-between px-5"><p className="font-semibold">{o.restaurant}</p><p className="text-sm text-ink-2">{o.code}</p></div></header>
      <main className="grid gap-6 px-4 pt-3 pb-8">
        <div aria-live="polite">
          {o.open ? (
            <div key={o.bad!.id} className="enter grid gap-4"><div className="px-1"><h1 className="text-2xl font-semibold">{o.bad!.name} just finished</h1><p className="mt-1 text-ink-2">{options.length ? `Sorry, ${o.guest}. What would you like instead${o.bad!.n > 1 ? ` of your ${plural(o.bad!.n, 'plate')}` : ''}?` : `Sorry, ${o.guest}. We have nothing similar right now.`}</p></div>
              {options.length > 0 && <Picks options={options} value={pick} onChange={setPick} label="What would you like instead?" />}</div>
          ) : (
            <div key={o.state + o.resolved} className="enter flex items-start gap-3 px-1">{dead ? <XCircleIcon weight="fill" className="mt-0.5 size-8 shrink-0 text-ink-3" /> : <CheckCircleIcon weight="fill" className="mt-0.5 size-8 shrink-0 text-brand-ink" />}
              <div><h1 className="text-2xl font-semibold">{dead ? 'Your order is cancelled' : o.resolved ? `Thanks, ${o.guest}. All sorted.` : `Thanks, ${o.guest}. We have your order.`}</h1><p className="mt-1 text-ink-2">{dead ? 'You won’t be charged.' : o.resolved ? `${o.resolved}. The restaurant has your change.` : 'If anything runs out, you can choose something else here.'}</p></div></div>
          )}
        </div>
        <section className="grid gap-2.5"><h2 className="px-1 text-sm font-semibold text-ink-2">Your order</h2>
          <Panel className={cn(dead && 'opacity-60')}>{o.lines.map(l => <div key={l.id} className="flex min-h-13 items-center gap-3 border-t border-line px-4 py-2 first:border-0"><Veg veg={l.veg} /><p className={cn('min-w-0 flex-1 font-medium', l.bad && 'text-bad')}>{l.n} × {l.name}{l.bad && <span className="font-normal"> · finished</span>}</p><span className={cn('text-ink-2 tabular-nums', (l.bad || dead) && 'line-through')}>{rupees(l.price * l.n)}</span></div>)}
            <div className="flex min-h-13 items-center justify-between border-t border-line px-4 font-semibold"><span>Total</span><span className="tabular-nums">{rupees(dead ? 0 : o.total)}</span></div></Panel>
          <p className="px-1 text-sm text-ink-3">{o.table ? `${o.code}, ${o.outlet_name}. Pay at the table.` : `From ${o.outlet_name}. Pay when it arrives.`}</p></section>
        {!o.open && <Button className="justify-self-start" render={<Link href={`/menu/${o.r}`} />} nativeButton={false}>{dead ? 'Order something else' : 'See the menu'}</Button>}
      </main>
      {o.open && <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface px-4 pt-3 pb-safe"><div className="mx-auto grid max-w-[34rem] gap-1.5"><Problem>{!cancel && a.error}</Problem>
        {options.length > 0 && <Button look="primary" size="lg" disabled={!pick} busy={a.busy === 'swap' || a.busy === 'drop'} onClick={() => pick === 'drop' ? act('drop') : act('swap', pick!)}>{pick ? `Confirm · ${rupees(total)}` : 'Choose one to continue'}</Button>}
        <Button look="danger" onClick={() => setCancel(true)}>Cancel my order</Button></div></div>}
      <Confirm open={cancel && open} onClose={() => { setCancel(false); a.clear() }} title="Cancel your whole order?" note={`Everything in it will be cancelled, worth ${rupees(o.total)}.`} yes="Cancel order" no="Keep my order" onYes={() => act('cancel')} busy={a.busy === 'cancel'} error={a.error} />
    </div>
  )
}
