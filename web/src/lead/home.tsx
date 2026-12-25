import { ArrowRightIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { Link } from 'wouter'
import { cn, plural, rupees, stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { LeadState } from '@/lib/types'
import { Badge, Button, Empty, inputClass, notify, Panel, Problem, Section } from '@/ui/base'
import { Alerts } from '@/ui/alerts'
import { CoverCard, CoveredRow } from './cover'
import { CallSheet } from './calls'

export function HomePage() {
  const { s, d } = useLead(), a = useAction(), [call, setCall] = useState<string | null>(null)
  const t = d.days[d.tomorrow], gap = t.total - t.covered, open = d.covers.filter(c => c.state !== 'covered'), done = d.covers.filter(c => c.state === 'covered').slice(0, 5)
  const unsure = t.covered - t.confirmed
  const sum = d.stats.reduce((x, y) => ({ covered: x.covered + y.covered, empty: x.empty + y.empty, extra: x.extra + y.extra, days: x.days + y.days, calls: x.calls + y.calls }), { covered: 0, empty: 0, extra: 0, days: 0, calls: 0 })
  const check = () => a.run('check', async () => { const r = await s.act('check_team'); notify(r.n ? `Calling ${plural(r.n, 'person', 'people')}` : 'Everyone has confirmed') })
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:gap-10">
      <Alerts lang="en-IN" />
      <Panel className="relative">
        <div aria-hidden className={cn('glow absolute -top-1/2 right-0 h-[200%] w-2/3 transition-opacity duration-700', gap > 0 && 'opacity-0')} />
        <div className="relative grid gap-6 p-6 lg:flex lg:items-end lg:justify-between lg:p-8">
          <div className="grid gap-2"><h1 className="text-lg tracking-normal">Tomorrow</h1>
            <p className="flex items-baseline gap-3"><span className="font-serif text-4xl lg:text-[5.5rem]">{t.covered}</span><span className="text-xl text-ink-2">of {t.total} shifts covered</span></p></div>
          <div className="flex flex-wrap items-center gap-2">
            {gap > 0 && <Badge tone="ink">{plural(gap, 'shift')} empty</Badge>}{unsure > 0 && <Badge tone="wait">{unsure} not confirmed</Badge>}{!gap && !unsure && <Badge tone="good">Everyone confirmed</Badge>}
            {unsure > 0 && <Button look="primary" onClick={check} busy={a.busy === 'check'}>Check who’s coming</Button>}
          </div>
        </div>
        <Problem className="px-6 pb-4">{a.error}</Problem>
      </Panel>

      {open.length > 0 && <Section title="Finding cover">{open.map(c => <CoverCard key={c.id} c={c} />)}</Section>}
      {(d.unreached.length > 0 || d.advances.length > 0 || d.notes.length > 0) && <Section title="Waiting for you"><Panel>
        {d.unreached.map(x => <Unreached key={x.id} x={x} />)}{d.advances.map(x => <Advance key={x.id} x={x} />)}{d.notes.map(x => <Question key={x.id} x={x} />)}</Panel></Section>}

      <Section title="Last 30 days">
        <Panel className="grid grid-cols-2 lg:grid-cols-4">{[['Missing shifts covered', sum.covered], ['Shifts left empty', sum.empty], ['Extra pay', rupees(sum.extra)], ['Days off given', sum.days]].map(([k, v], i) =>
          <div key={k} className={cn('grid gap-1 border-line p-5 lg:border-t-0 lg:border-l lg:p-6 lg:first:border-l-0', i > 1 && 'border-t', i % 2 && 'border-l')}><p className="font-head text-2xl font-medium tracking-tight tabular-nums">{v}</p><p className="text-sm text-ink-2">{k}</p></div>)}
          {d.stats.length > 1 && <table className="col-span-full w-full border-t border-line text-sm"><thead className="text-left text-ink-2"><tr><th className="px-5 py-3 font-medium lg:px-6">Outlet</th><th className="py-3 text-right font-medium">Covered</th><th className="py-3 text-right font-medium">Empty</th><th className="px-5 py-3 text-right font-medium lg:px-6">Extra pay</th></tr></thead>
            <tbody>{d.stats.map(x => <tr key={x.outlet} className="border-t border-line"><td className="px-5 py-3 font-medium lg:px-6">{x.outlet}</td><td className="text-right tabular-nums">{x.covered}</td><td className="text-right tabular-nums">{x.empty}</td><td className="px-5 text-right tabular-nums lg:px-6">{rupees(x.extra)}</td></tr>)}</tbody></table>}
        </Panel>
      </Section>
      <Section title="Recently covered" aside={<Link href="/calls" className="press inline-flex h-10 items-center gap-1.5 rounded-xl px-3 text-sm font-medium hover:bg-well">All calls<ArrowRightIcon weight="bold" className="size-4" /></Link>}>
        <Panel>{done.length ? done.map(c => { const k = d.calls.find(x => x.cover === c.id && x.outcome === 'yes'); return <CoveredRow key={c.id} c={c} onOpen={k && (() => setCall(k.id))} /> }) : <Empty title="No cover needed yet" />}</Panel></Section>
      <CallSheet id={call} onClose={() => setCall(null)} />
    </div>
  )
}

function Unreached({ x }: { x: LeadState['unreached'][number] }) {
  const { s } = useLead(), a = useAction()
  const go = (kind: string, body: object = {}) => a.run(kind, () => s.act(kind, { id: x.id, ...body }))
  return <div className="grid gap-3 border-t border-line px-5 py-4 first:border-0 sm:flex sm:items-center lg:px-6"><div className="flex-1"><p className="font-medium">{x.name_of} hasn’t said if they’re coming</p><p className="text-sm text-ink-2">{x.name}, {x.label}, {x.time}. Called twice.</p><Problem>{a.error}</Problem></div>
    <div className="flex flex-wrap gap-2"><Button size="sm" look="primary" busy={a.busy === 'cannot'} onClick={() => go('cannot', { reason: 'Couldn’t be reached' })}>Find cover</Button><Button size="sm" busy={a.busy === 'check_one'} onClick={() => go('check_one')}>Call again</Button><Button size="sm" busy={a.busy === 'confirm'} onClick={() => go('confirm')}>They’re coming</Button></div></div>
}
function Advance({ x }: { x: LeadState['advances'][number] }) {
  const { s } = useLead(), a = useAction()
  const go = (yes: boolean) => a.run(String(yes), () => s.act('settle', { id: x.id, yes }))
  return <div className="grid gap-3 border-t border-line px-5 py-4 first:border-0 sm:flex sm:items-center lg:px-6"><div className="flex-1"><p className="font-medium">{x.person} wants a {rupees(x.amount)} advance</p><p className="text-sm text-ink-2">{stamp(x.at)}</p><Problem>{a.error}</Problem></div>
    <div className="flex gap-2"><Button size="sm" look="primary" busy={a.busy === 'true'} onClick={() => go(true)}>Approve</Button><Button size="sm" busy={a.busy === 'false'} onClick={() => go(false)}>Refuse</Button></div></div>
}
function Question({ x }: { x: LeadState['notes'][number] }) {
  const { s } = useLead(), a = useAction(), [t, setT] = useState('')
  return <form className="grid gap-3 border-t border-line px-5 py-4 first:border-0 lg:px-6" onSubmit={e => { e.preventDefault(); if (t.trim()) void a.run('r', () => s.act('reply', { id: x.id, text: t })) }}>
    <div><p className="font-medium">{x.person}</p><p>{x.text}</p><p className="text-sm text-ink-2">{stamp(x.at)}</p></div>
    <div className="flex gap-2"><input className={cn(inputClass, 'min-w-0')} value={t} onChange={e => setT(e.target.value)} placeholder="Reply" aria-label={`Reply to ${x.person}`} maxLength={200} /><Button look="primary" type="submit" busy={!!a.busy} disabled={!t.trim()}>Send</Button></div><Problem>{a.error}</Problem></form>
}
