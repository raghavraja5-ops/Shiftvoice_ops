import { Radio } from '@base-ui/react/radio'
import { RadioGroup } from '@base-ui/react/radio-group'
import { DeviceMobileIcon } from '@phosphor-icons/react'
import { useState, type ReactNode } from 'react'
import { clock, cn, rupees, waited } from '@/lib/format'
import { useAction, useNow } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { OrderCard, TaskCard } from '@/lib/types'
import { Badge, Button, Confirm, notify, Problem, Sheet } from '@/ui/base'

export interface Pick { id: string; name: ReactNode; detail?: string }
/** One answer from a short list. Used by customers for their own order and by staff on their behalf. */
export function Picks({ options, value, onChange, label }: { options: Pick[]; value: string | null; onChange: (v: string) => void; label: string }) {
  return (
    <RadioGroup value={value} onValueChange={v => onChange(v as string)} aria-label={label} className="grid gap-2">
      {options.map(o => (
        <label key={o.id} className="press flex min-h-14 items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3 hover:bg-fill has-data-checked:border-brand-ink has-data-checked:bg-brand-soft">
          <span className="min-w-0 flex-1 font-medium">{o.name}</span>
          {o.detail && <span className="text-sm text-ink-2 tabular-nums">{o.detail}</span>}
          <Radio.Root value={o.id} className="grid size-5.5 shrink-0 place-items-center rounded-full border-2 border-line-strong data-checked:border-brand-ink data-checked:bg-brand-ink"><Radio.Indicator className="size-2 rounded-full bg-surface" /></Radio.Root>
        </label>
      ))}
    </RadioGroup>
  )
}
export const difference = (n?: number) => n === undefined ? undefined : n === 0 ? 'Same price' : `${n > 0 ? '+' : '−'}${rupees(Math.abs(n))}`

export const Lines = ({ lines }: { lines: OrderCard['lines'] }) => (
  <p className="text-sm text-ink-2">{lines.map((l, i) => <span key={l.name}>{i > 0 && ', '}<span className={cn(l.bad && 'font-semibold text-bad')}>{l.n} × {l.name}</span></span>)}</p>
)

/** Names the outlet, but only when several are on screen together. */
function Where({ outlet }: { outlet: string }) {
  const { d } = useSession()
  return d.outlet === 'all' && <>, {d.outlets.find(o => o.id === outlet)?.name}</>
}

function Waiting({ since }: { since: number }) {
  const s = useNow() - since
  return <Badge tone={s >= 120 ? 'bad' : 'warn'}>{waited(s)}</Badge>
}

export function OrderRow({ o }: { o: OrderCard }) {
  const { d } = useSession()
  const [open, setOpen] = useState(false)
  const boss = d.me.role === 'manager' || d.me.role === 'owner'
  return (
    <div className="grid gap-3 border-t border-line p-4 first:border-0">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1"><p className="font-semibold">{o.guest}<span className="font-normal text-ink-2"> · {o.code}<Where outlet={o.outlet} /></span></p><Lines lines={o.lines} /></div>
        <div className="grid justify-items-end gap-1.5">{o.total !== undefined && <span className="font-semibold tabular-nums">{rupees(o.total)}</span>}{o.open ? <Waiting since={o.since!} /> : o.state === 'cancelled' ? <Badge>Cancelled</Badge> : null}</div>
      </div>
      {o.open ? (
        <div className="flex items-center justify-between gap-3">
          <p className="flex items-center gap-1.5 text-sm text-ink-2">{o.self ? <><DeviceMobileIcon className="size-4.5 shrink-0" />Customer is choosing</> : boss && !o.level ? 'With the counter' : `Ask ${o.guest} what they’d like`}</p>
          {o.can && <Button size="sm" look={o.self || (boss && !o.level) ? 'soft' : 'primary'} onClick={() => setOpen(true)}>Change order</Button>}
        </div>
      ) : o.resolved && <p className="text-sm text-ink-2">{o.resolved}{o.by && `, by ${o.by}`}</p>}
      <FixOrder o={o} open={open && o.open} onClose={() => setOpen(false)} />
    </div>
  )
}

function FixOrder({ o, open, onClose }: { o: OrderCard; open: boolean; onClose: () => void }) {
  const { s } = useSession()
  const a = useAction()
  const [pick, setPick] = useState<string | null>(null)
  const [cancel, setCancel] = useState(false)
  const options: Pick[] = [...(o.swaps ?? []).map(x => ({ id: x.id, name: x.name, detail: difference(x.diff) })), ...(o.keep ? [{ id: 'drop', name: `Remove ${o.bad}`, detail: 'Keep the rest' }] : [])]
  const chosen = options.find(x => x.id === pick)
  const go = (how: string, to?: string) => a.run(how, async () => { await s.act('order', { id: o.id, how, to }); setCancel(false); setPick(null); onClose(); notify(how === 'cancel' ? `${o.code} cancelled` : `${o.code} updated`) })
  return (
    <>
      <Sheet open={open} onClose={() => { a.clear(); onClose() }} title={`${o.bad} is finished`} note={`${o.guest}, ${o.code}`}
        footer={<><Problem>{!cancel && a.error}</Problem>
          {options.length > 0 && <Button look="primary" size="lg" disabled={!chosen} busy={a.busy === 'swap' || a.busy === 'drop'} onClick={() => pick === 'drop' ? go('drop') : go('swap', pick!)}>{chosen ? pick === 'drop' ? `Remove ${o.bad}` : `Change to ${o.swaps!.find(x => x.id === pick)?.name}` : 'Choose one'}</Button>}
          <Button look="danger" onClick={() => setCancel(true)}>Cancel this order</Button></>}>
        {options.length ? <Picks options={options} value={pick} onChange={setPick} label="Replacement" /> : <p className="text-ink-2">Nothing similar is available right now.</p>}
      </Sheet>
      <Confirm open={cancel} onClose={() => setCancel(false)} title={`Cancel ${o.code}?`} note={`${o.guest}’s whole order will be cancelled${o.total ? `, worth ${rupees(o.total)}` : ''}.`} yes="Cancel order" no="Keep it" onYes={() => go('cancel')} busy={a.busy === 'cancel'} error={a.error} />
    </>
  )
}

export function TaskRow({ t }: { t: TaskCard }) {
  const { s } = useSession()
  const a = useAction(), age = useNow() - t.at
  return (
    <div className="grid gap-2 border-t border-line p-4 first:border-0">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1"><p className="font-semibold">{t.want ? `Put back on ${t.app}` : `Take off ${t.app}`}</p><p className="text-sm text-ink-2">{t.dishes.join(', ')}</p></div>
        <Badge tone={t.want ? 'quiet' : age > t.remind ? 'bad' : 'warn'}>{waited(age)}</Badge>
        <Button size="sm" look="primary" busy={!!a.busy} onClick={() => a.run('t', () => s.act('task', { id: t.id }))}>Done</Button>
      </div>
      <Problem>{a.error}</Problem>
    </div>
  )
}

export function OrderList({ orders }: { orders: OrderCard[] }) {
  return orders.map(o => (
    <div key={o.id} className="flex items-start gap-3 border-t border-line px-4 py-3 first:border-0">
      <div className="min-w-0 flex-1"><p className="font-medium">{o.guest}<span className="font-normal text-ink-2"> · {o.code}<Where outlet={o.outlet} /></span></p><Lines lines={o.lines} />{o.resolved && <p className="mt-0.5 text-sm font-medium text-brand-ink">{o.resolved}{o.by && `, by ${o.by}`}</p>}</div>
      <div className="text-right text-sm tabular-nums">{o.total !== undefined && <p className={cn('font-medium', o.state === 'cancelled' && 'text-ink-3 line-through')}>{rupees(o.total)}</p>}<p className="text-ink-3">{o.state === 'cooking' ? 'Cooking' : clock(o.at)}</p></div>
    </div>
  ))
}
