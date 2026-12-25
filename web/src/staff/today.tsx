import { InfoIcon, PhoneIcon, ShareNetworkIcon } from '@phosphor-icons/react'
import { useState, type ReactNode } from 'react'
import { clock, cn, list, plural, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { Booking, CheckCard, DraftCard, Money, OrderCard, RanOut, Tonight } from '@/lib/types'
import { Badge, Button, Empty, IconButton, notify, Panel, Problem, Section, Sheet } from '@/ui/base'
import { OrderList, OrderRow, TaskRow } from './orders'
import { PageTitle } from './shell'
import { StopRow } from './stock'

export function TodayPage() {
  const { d } = useSession()
  const boss = d.me.role === 'manager' || d.me.role === 'owner'
  const all = d.orders ?? [], open = all.filter(o => o.open), rest = all.filter(o => !o.open)
  const tasks = d.todo.filter(t => t.kind === 'task'), drafts = d.todo.filter(t => t.kind === 'draft'), checks = d.todo.filter(t => t.kind === 'check')
  const mine = d.me.role === 'owner' ? open.filter(o => o.level >= 2) : open
  const date = new Date(d.now * 1000).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Kolkata' })
  const nothing = !mine.length && !tasks.length && !drafts.length && !checks.length
  return (
    <>
      <PageTitle title="Today" note={date}>{d.slip !== undefined && <Share text={d.slip} />}</PageTitle>
      <div className="grid items-start gap-7 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-8">
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-7">
          {d.tonight && <Numbers nights={d.tonight} lead={d.me.role === 'manager' ? 'risk' : 'kept'} />}
          {mine.length > 0 && <Section title={boss ? 'Orders at risk' : 'Orders to change'} aside={!boss && <Total orders={mine} />}><Panel>{mine.map(o => <OrderRow key={o.id} o={o} />)}</Panel></Section>}
          {tasks.length > 0 && <Section title={boss ? 'Still on sale' : 'Swiggy and Zomato'}><Panel>{tasks.map(t => <TaskRow key={t.id} t={t} />)}</Panel></Section>}
          {checks.length > 0 && <Section title="Questions"><Panel>{checks.map(c => <CheckRow key={c.id} c={c} />)}</Panel></Section>}
          {drafts.length > 0 && <Section title="Supplier orders to approve"><Panel>{drafts.map(x => <DraftRow key={x.id} x={x} />)}</Panel></Section>}
          {!d.tonight && nothing && <Panel><Empty title="Nothing to do right now">Orders that need a change will show up here.</Empty></Panel>}
          {d.me.role === 'owner' && <RanOutList nights={d.tonight!} />}
          {d.me.role !== 'manager' && rest.length > 0 && <Section title="Orders"><Panel><OrderList orders={rest} /></Panel></Section>}
        </div>
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-7">
          {d.stops.length > 0 && <Section title="Finished or low"><Panel>{d.stops.map(x => <StopRow key={x.id} x={x} />)}</Panel></Section>}
          {d.bookings && (d.bookings.length > 0 || d.me.role !== 'owner') && <Section title="Bookings"><Panel>{d.bookings.length ? d.bookings.map(b => <BookingRow key={b.id} b={b} />) : <p className="p-4 text-sm text-ink-2">No bookings yet.</p>}</Panel></Section>}
          {d.me.role === 'manager' && rest.length > 0 && <Section title="Orders"><Panel><OrderList orders={rest} /></Panel></Section>}
          {d.sent && d.sent.length > 0 && <Section title="Sent to suppliers"><Panel>{d.sent.map(x => <DraftRow key={x.id} x={x} />)}</Panel></Section>}
        </div>
      </div>
    </>
  )
}

const Total = ({ orders }: { orders: OrderCard[] }) => { const n = orders.reduce((a, o) => a + (o.total ?? 0), 0); return n > 0 && <span className="text-sm font-semibold tabular-nums">{rupees(n)}</span> }

const sum = (nights: Money[]) => nights.reduce((a, n) => ({ kept: a.kept + n.kept, kept_n: a.kept_n + n.kept_n, lost: a.lost + n.lost, lost_n: a.lost_n + n.lost_n, risk: a.risk + n.risk, risk_n: a.risk_n + n.risk_n }), { kept: 0, kept_n: 0, lost: 0, lost_n: 0, risk: 0, risk_n: 0 })

/** Owners lead with what was kept. Managers lead with what can still be lost, while there is any. */
function Numbers({ nights, lead }: { nights: Tonight[]; lead: 'kept' | 'risk' }) {
  const [how, setHow] = useState(false)
  const m = sum(nights), asked = nights.reduce((a, n) => a + n.asked, 0), ran = nights.some(n => n.ran_out.length)
  const risk = lead === 'risk' && m.risk_n > 0
  return (
    <Panel className="p-5">
      <div className="flex items-start justify-between gap-3">
        <div><h2 className="text-sm font-semibold text-ink-2">{risk ? 'Sales at risk now' : 'Sales kept tonight'}</h2><p className={cn('mt-1 text-3xl font-semibold tabular-nums', risk && 'text-warn')}>{rupees(risk ? m.risk : m.kept)}</p>
          <p className="mt-1 text-sm text-ink-2">{risk ? `${plural(m.risk_n, 'customer')} waiting for another dish` : !ran ? 'Nothing has run out tonight.' : m.kept_n ? `${plural(m.kept_n, 'customer')} stayed after a dish ran out` : m.risk_n ? 'Waiting for customers to choose' : 'No orders were affected'}</p></div>
        <IconButton label="How this is counted" className="-mt-2 -mr-2" onClick={() => setHow(true)}><InfoIcon className="size-5.5" /></IconButton>
      </div>
      {m.kept + m.lost > 0 && <Split kept={m.kept} lost={m.lost} />}
      <dl className="mt-5 flex flex-wrap gap-x-8 gap-y-3 border-t border-line pt-4">
        {risk && <Figure label="Kept" value={rupees(m.kept)} />}
        <Figure label="Lost" value={rupees(m.lost)} tone={m.lost ? 'text-bad' : ''} />
        {!risk && m.risk_n > 0 && <Figure label="At risk" value={rupees(m.risk)} tone="text-warn" />}
        <Figure label="Missed" value={plural(asked, 'request')} />
      </dl>
      <Sheet open={how} onClose={() => setHow(false)} title="How this is counted">
        <dl className="grid gap-4 pb-1 text-ink-2 [&_dt]:font-semibold [&_dt]:text-ink">
          <div><dt>Kept</dt><dd>The final bill of every order that lost a dish but stayed. This is sales, not profit.</dd></div>
          <div><dt>Lost</dt><dd>Cancelled orders, plus the difference when a customer chose something cheaper.</dd></div>
          <div><dt>At risk</dt><dd>Orders still waiting for the customer to choose.</dd></div>
          <div><dt>Missed</dt><dd>Requests for a dish after it ran out. One person asking twice for the same dish counts once.</dd></div>
        </dl>
      </Sheet>
    </Panel>
  )
}
const Figure = ({ label, value, tone }: { label: string; value: ReactNode; tone?: string }) => <div className="min-w-0"><dt className="text-sm text-ink-2">{label}</dt><dd className={cn('text-xl font-semibold tabular-nums', tone)}>{value}</dd></div>

/** Kept against lost, as one bar. The two amounts are always written beside it. */
const Split = ({ kept, lost }: { kept: number; lost: number }) => (
  <div role="img" aria-label={`${rupees(kept)} kept, ${rupees(lost)} lost`} className="mt-4 flex h-2 gap-0.5">
    {kept > 0 && <span className="min-w-1 rounded-full bg-brand" style={{ flexGrow: kept }} />}{lost > 0 && <span className="min-w-1 rounded-full bg-bad-solid" style={{ flexGrow: lost }} />}
  </div>
)

function RanOutList({ nights }: { nights: Tonight[] }) {
  const rows = nights.flatMap(n => n.ran_out.map(r => ({ ...r, where: nights.length > 1 ? n.name : null }))).sort((a, b) => b.at - a.at)
  if (!rows.length) return null
  return <Section title="What ran out"><Panel>{rows.map(r => <RanOutRow key={r.item + r.where} r={r} where={r.where} />)}</Panel></Section>
}
function RanOutRow({ r, where }: { r: RanOut; where: string | null }) {
  return (
    <div className="grid gap-3 border-t border-line p-4 first:border-0">
      <div className="flex items-start justify-between gap-3"><div><p className="font-semibold">{r.item}</p><p className="text-sm text-ink-2">{[where, r.back ? `${clock(r.at)} to ${clock(r.back)}` : `Since ${clock(r.at)}`].filter(Boolean).join(' · ')}</p></div>{r.back ? <Badge tone="good">Back</Badge> : <Badge tone="bad">Finished</Badge>}</div>
      <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <div className="flex gap-1.5"><dt className="text-ink-2">Kept</dt><dd className="font-semibold tabular-nums">{rupees(r.kept)}</dd></div>
        <div className="flex gap-1.5"><dt className="text-ink-2">Lost</dt><dd className="font-semibold tabular-nums">{rupees(r.lost)}</dd></div>
        {r.risk_n > 0 && <div className="flex gap-1.5"><dt className="text-ink-2">At risk</dt><dd className="font-semibold tabular-nums">{rupees(r.risk)}</dd></div>}
      </dl>
      {r.asked > 0 && <p className="text-sm">{list(r.asked_for.map(x => `${plural(x.n, 'request')} for ${x.name}`))} after it ran out.</p>}
    </div>
  )
}

function CheckRow({ c }: { c: CheckCard }) {
  const { s } = useSession()
  const a = useAction()
  const go = (finished: boolean) => a.run(String(finished), () => s.act('check', { id: c.id, finished }))
  return <div className="grid gap-3 border-t border-line p-4 first:border-0"><div><p className="font-semibold">Is {c.name} finished?</p>{c.by && <p className="text-sm text-ink-2">{c.by} is asking</p>}</div><div className="flex gap-2"><Button size="sm" look="primary" busy={a.busy === 'true'} onClick={() => go(true)}>Yes, finished</Button><Button size="sm" busy={a.busy === 'false'} onClick={() => go(false)}>No, we have it</Button></div><Problem>{a.error}</Problem></div>
}

const wa = (text: string) => `https://wa.me/?text=${encodeURIComponent(text)}`
function DraftRow({ x }: { x: DraftCard }) {
  const { s, d } = useSession()
  const a = useAction(), sent = x.state === 'approved'
  return (
    <div className="grid gap-3 border-t border-line p-4 first:border-0">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0"><p className="font-semibold">{x.supplier}</p><p className="text-sm text-ink-2">{x.lines.map(l => `${l.name}, ${l.qty}`).join(' · ')}</p>{d.outlet === 'all' && <p className="text-sm text-ink-2">{d.outlets.find(o => o.id === x.outlet)?.name}</p>}</div>
        <span className="font-semibold tabular-nums">{rupees(x.total)}</span>
      </div>
      {x.over && !sent && <p className="text-sm text-ink-2">Above the {rupees(x.limit)} limit, so the owner approves this one.</p>}
      {sent ? <Button size="sm" className="justify-self-start" render={<a href={wa(x.text)} target="_blank" rel="noreferrer" />} nativeButton={false}>Send on WhatsApp</Button>
        : <div className="flex gap-2"><Button size="sm" look="primary" busy={a.busy === 'approve'} onClick={() => a.run('approve', async () => { await s.act('draft', { id: x.id, how: 'approve' }); notify(`${x.supplier} order approved`) })}>Approve</Button><Button size="sm" look="plain" busy={a.busy === 'drop'} onClick={() => a.run('drop', () => s.act('draft', { id: x.id, how: 'drop' }))}>Don’t order</Button></div>}
      <Problem>{a.error}</Problem>
    </div>
  )
}

function BookingRow({ b }: { b: Booking }) {
  const { s } = useSession()
  const a = useAction()
  return (
    <div className="grid gap-2 border-t border-line px-4 py-3 first:border-0">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1"><p className="font-medium">{b.name}, {plural(b.party, 'guest')}</p><p className="text-sm text-ink-2">{b.call ? `Call back on ${b.phone}` : [b.when, b.table && `Table ${b.table}`].filter(Boolean).join(' · ')}</p></div>
        {b.call ? <><IconButton label={`Call ${b.name}`} render={<a href={`tel:${b.phone}`} />} nativeButton={false}><PhoneIcon weight="fill" className="size-5" /></IconButton><Button size="sm" busy={!!a.busy} onClick={() => a.run('c', () => s.act('called', { id: b.id }))}>Done</Button></> : null}
      </div>
      <Problem>{a.error}</Problem>
    </div>
  )
}

function Share({ text }: { text: string }) {
  const share = async () => {
    const plain = text.replaceAll('*', '')
    if (navigator.share) { try { await navigator.share({ text: plain }); return } catch (e) { if ((e as Error).name === 'AbortError') return } }
    open(wa(text), '_blank', 'noreferrer')
  }
  return <Button size="sm" onClick={() => void share()}><ShareNetworkIcon weight="bold" className="size-4" />Share</Button>
}
