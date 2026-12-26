import { ArrowRightIcon } from '@phosphor-icons/react'
import { useState, type ReactNode } from 'react'
import { Link } from 'wouter'
import { cn, plural, rupees, stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { LeadState } from '@/lib/types'
import { Alerts } from '@/ui/alerts'
import { Button, Empty, Facts, inputClass, notify, Panel, Problem, Row, Section, Tag } from '@/ui/base'
import { CallSheet } from './calls'
import { KitchenRows } from './kitchen'
import { CoverCard, CoveredRow } from './cover'

/** Tomorrow at a glance: one square per shift. Solid has confirmed, outlined hasn't yet, dashed is empty. */
function Squares() {
  const { d } = useLead(), t = d.days[d.tomorrow]
  const known = d.shifts.filter(x => x.day === d.tomorrow && x.state !== 'absent' && x.state !== 'off')
  const rank = (x: typeof known[number]) => !x.person ? 2 : x.state === 'planned' ? 1 : 0
  const all = known.length === t.total ? [...known].sort((a, b) => rank(a) - rank(b)).map(x => ({ id: x.id, at: rank(x), who: d.people.find(p => p.id === x.person)?.name ?? 'Nobody yet', what: x.name }))
    : Array.from({ length: t.total }, (_, i) => ({ id: `n${i}`, at: i < t.confirmed ? 0 : i < t.covered ? 1 : 2, who: '', what: '' }))
  return <div aria-hidden className="grid gap-1" style={{ gridTemplateColumns: `repeat(${t.total > 10 ? Math.ceil(t.total / 2) : t.total}, minmax(0, 2.5rem))` }}>{all.map(x => <span key={x.id} title={x.who && `${x.who}, ${x.what}`} className={cn('grid aspect-square place-items-center rounded-lg border text-sm font-medium', x.at === 0 ? 'border-ink bg-ink text-canvas' : x.at === 1 ? 'border-ink' : 'border-dashed border-ink/50 text-ink-2')}>{x.at === 2 ? '' : x.who[0]}</span>)}</div>
}

export function HomePage() {
  const { s, d } = useLead(), a = useAction(), [call, setCall] = useState<string | null>(null)
  const t = d.days[d.tomorrow], gap = t.total - t.covered, open = d.covers.filter(c => c.state !== 'covered'), done = d.covers.filter(c => c.state === 'covered').slice(0, 5)
  const asks = d.me.role === 'owner' ? d.asks : [], unsure = t.covered - t.confirmed, many = d.stats.length > 1
  const sum = d.stats.reduce((x, y) => ({ covered: x.covered + y.covered, empty: x.empty + y.empty, extra: x.extra + y.extra, days: x.days + y.days }), { covered: 0, empty: 0, extra: 0, days: 0 })
  const check = () => a.run('check', async () => { const r = await s.act('check_team'); notify(r.n ? `Calling ${plural(r.n, 'person', 'people')}` : 'Everyone has confirmed') })
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:gap-12">
      <Alerts lang="en-IN" />
      <section className="grid gap-6 lg:grid-cols-[1fr_auto] lg:items-end lg:gap-x-12">
        <div className="grid gap-3"><h1 className="text-xl">Tomorrow</h1>
          <p className="flex flex-wrap items-baseline gap-x-4"><span className="figure text-4xl lg:-ml-1 lg:text-5xl">{t.covered}</span><span className="text-xl text-ink-2">of {t.total} shifts covered</span></p></div>
        <div className="grid gap-4 lg:w-[26rem] lg:[&>div]:justify-end"><Squares />
          <div className="flex flex-wrap items-center gap-2 lg:justify-end">{gap > 0 && <Tag tone="bad">{gap} empty</Tag>}{unsure > 0 && <Tag tone="wait">{unsure} not confirmed</Tag>}{!gap && !unsure && <Tag tone="good">Everyone confirmed</Tag>}
            {unsure > 0 && <Button size="sm" look="primary" onClick={check} busy={a.busy === 'check'}>Check who’s coming</Button>}</div><Problem>{a.error}</Problem></div>
      </section>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-10 xl:grid-cols-[minmax(0,1fr)_20rem] xl:gap-12">
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-10">
          {open.length > 0 && <Section title="Finding cover">{open.map(c => <CoverCard key={c.id} c={c} />)}</Section>}
          {(d.unreached.length > 0 || asks.length > 0 || d.advances.length > 0 || d.notes.length > 0) && <Section title="Waiting for you"><Panel>
            {asks.map(x => <LimitAsk key={x.id} x={x} />)}{d.unreached.map(x => <Unreached key={x.id} x={x} />)}{d.advances.map(x => <Advance key={x.id} x={x} />)}{d.notes.map(x => <Question key={x.id} x={x} />)}</Panel></Section>}
          <Section title="Recently covered" aside={<Button size="sm" look="plain" className="-mr-4" nativeButton={false} render={<Link href="/calls" />}>All calls<ArrowRightIcon weight="bold" className="size-4" /></Button>}>
            <Panel>{done.length ? done.map(c => { const k = d.calls.find(x => x.cover === c.id && x.outcome === 'yes'); return <CoveredRow key={c.id} c={c} onOpen={k && (() => setCall(k.id))} /> }) : <Empty title="No cover needed yet" />}</Panel></Section>
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-10"><Section title="Kitchen today"><KitchenRows /></Section>
        <Section title="Last 30 days">
          <Panel><div className="border-b border-line p-5"><p className="figure text-3xl">{sum.covered}</p><p className="mt-1 text-sm text-ink-2">missing shifts covered</p></div>
            <div className="p-5"><Facts rows={[['Left empty', sum.empty], ['Extra pay', rupees(sum.extra)], ['Days off given', sum.days]]} /></div>
            {many && d.stats.map(x => <Row key={x.outlet} className="first:border-t" title={x.outlet} sub={`${x.covered} covered, ${x.empty} empty`}><span>{rupees(x.extra)}</span></Row>)}</Panel>
        </Section></div>
      </div>
      <CallSheet id={call} onClose={() => setCall(null)} />
    </div>
  )
}

function Unreached({ x }: { x: LeadState['unreached'][number] }) {
  const { s } = useLead(), a = useAction()
  const go = (kind: string, body: object = {}) => a.run(kind, () => s.act(kind, { id: x.id, ...body }))
  return <Ask title={`${x.name_of} hasn’t said if they’re coming`} sub={`${x.name}, ${x.label}, ${x.time}. Called twice.`} error={a.error}>
    <Button size="sm" look="primary" busy={a.busy === 'cannot'} onClick={() => go('cannot', { reason: 'Couldn’t be reached' })}>Find cover</Button><Button size="sm" busy={a.busy === 'check_one'} onClick={() => go('check_one')}>Call again</Button><Button size="sm" busy={a.busy === 'confirm'} onClick={() => go('confirm')}>They’re coming</Button></Ask>
}
function LimitAsk({ x }: { x: LeadState['asks'][number] }) {
  const { s } = useLead(), a = useAction()
  const go = (yes: boolean) => a.run(String(yes), () => s.act('settle_ask', { id: x.id, yes }))
  return <Ask title={`${x.person} asks for ${x.text}`} sub={x.means || stamp(x.at)} error={a.error}>
    <Button size="sm" look="primary" busy={a.busy === 'true'} onClick={() => go(true)}>Agree</Button><Button size="sm" busy={a.busy === 'false'} onClick={() => go(false)}>Refuse</Button></Ask>
}
function Advance({ x }: { x: LeadState['advances'][number] }) {
  const { s } = useLead(), a = useAction()
  const go = (yes: boolean) => a.run(String(yes), () => s.act('settle', { id: x.id, yes }))
  return <Ask title={`${x.person} wants a ${rupees(x.amount)} advance`} sub={stamp(x.at)} error={a.error}>
    <Button size="sm" look="primary" busy={a.busy === 'true'} onClick={() => go(true)}>Approve</Button><Button size="sm" busy={a.busy === 'false'} onClick={() => go(false)}>Refuse</Button></Ask>
}
const Ask = ({ title, sub, error, children }: { title: string; sub: string; error: string | null; children: ReactNode }) => (
  <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line px-5 py-4 first:border-t-0"><div className="min-w-0 flex-1 basis-60"><p className="font-medium">{title}</p><p className="text-sm text-ink-2">{sub}</p><Problem>{error}</Problem></div><div className="flex flex-wrap gap-2">{children}</div></div>
)
function Question({ x }: { x: LeadState['notes'][number] }) {
  const { s } = useLead(), a = useAction(), [t, setT] = useState('')
  return <form className="grid gap-3 border-t border-line px-5 py-4 first:border-t-0" onSubmit={e => { e.preventDefault(); if (t.trim()) void a.run('r', () => s.act('reply', { id: x.id, text: t })) }}>
    <div><p className="font-medium">{x.person}</p><p>{x.text}</p><p className="text-sm text-ink-2">{stamp(x.at)}</p></div>
    <div className="flex gap-2"><input className={inputClass} value={t} onChange={e => setT(e.target.value)} placeholder="Reply" aria-label={`Reply to ${x.person}`} maxLength={200} /><Button look="primary" type="submit" busy={!!a.busy} disabled={!t.trim()}>Send</Button></div><Problem>{a.error}</Problem></form>
}
