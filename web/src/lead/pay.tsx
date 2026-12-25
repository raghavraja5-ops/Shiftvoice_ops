import { CaretRightIcon, DownloadSimpleIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { cn, dayText, plural, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Entry, LeadState, Pay } from '@/lib/types'
import { Badge, Button, Confirm, Empty, notify, PageTitle, Panel, Problem, Rupees, Section, Sheet } from '@/ui/base'
import { CallSheet } from './calls'

const csv = (d: LeadState) => {
  const rows = [['Name', 'Outlet', 'Shifts worked', 'Days missed', 'Regular pay', 'Extra shifts', 'Advances', 'Due'], ...d.pay.map(p => [p.name, p.outlet_name, p.worked, p.absent, p.base, p.extra, p.advance, p.total])]
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(c => `"${String(c).replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`).join(',')).join('\n')], { type: 'text/csv' })); a.download = `pay-${d.month.id}.csv`; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}

export function PayPage() {
  const { s, d } = useLead(), a = useAction(), [open, setOpen] = useState<string | null>(null), [ask, setAsk] = useState<string | null>(null)
  const total = d.pay.reduce((n, p) => n + p.total, 0), here = d.outlet === 'all' ? d.outlets : d.outlets.filter(o => o.id === d.outlet), p = d.pay.find(x => x.id === open) ?? null
  const num = 'px-4 py-3.5 text-right tabular-nums'
  return <>
    <PageTitle title={`${d.month.name} pay`}><Button size="sm" className="h-11" onClick={() => csv(d)}><DownloadSimpleIcon weight="bold" className="size-4" />For the accountant</Button></PageTitle>
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Panel>{here.map(o => { const done = d.month.approved[o.id], due = d.pay.filter(x => x.outlet_name === o.name && x.role === 'staff').reduce((n, x) => n + x.total, 0); return (
        <div key={o.id} className="grid gap-3 border-t border-line p-5 first:border-0 sm:flex sm:items-center lg:px-6"><div className="flex-1"><p className="font-head text-2xl font-medium tracking-tight tabular-nums">{rupees(due)}</p><p className="text-sm text-ink-2">{here.length > 1 ? `${o.name}, due` : 'Due'} so far, paid by the 7th</p></div>
          {done ? <Badge tone="good">Approved by {done.by}</Badge> : <Button look="primary" onClick={() => setAsk(o.id)}>Approve pay list</Button>}</div>) })}</Panel>
      <Panel>
        <table className="hidden w-full text-sm lg:table"><thead className="text-ink-2"><tr className="border-b border-ink"><th className="px-6 py-4 text-left font-medium">Name</th>{['Worked', 'Missed', 'Regular pay', 'Extra shifts', 'Advances', 'Due'].map(x => <th key={x} className={cn(num, 'font-medium', x === 'Due' && 'bg-stone/50 pr-6 text-ink')}>{x}</th>)}</tr></thead>
          <tbody>{d.pay.map(x => <tr key={x.id} className="press-row border-b border-line last:border-0"><td className="px-6 py-1.5"><button type="button" onClick={() => setOpen(x.id)} className="min-h-10 text-left font-medium underline-offset-4 hover:underline">{x.name}{d.outlet === 'all' && <span className="block font-normal text-ink-2">{x.outlet_name}</span>}</button></td><td className={num}>{x.worked}</td><td className={num}>{x.absent || ''}</td><td className={num}>{rupees(x.base)}</td><td className={num}>{x.extra ? rupees(x.extra) : ''}</td><td className={num}>{x.advance ? rupees(-x.advance) : ''}</td><td className={cn(num, 'bg-stone/50 pr-6 font-medium')}>{rupees(x.total)}</td></tr>)}</tbody>
          <tfoot><tr className="border-t border-ink font-medium"><td className="px-6 py-4">{plural(d.pay.length, 'person', 'people')}</td><td colSpan={5} /><td className={cn(num, 'bg-stone/50 pr-6')}>{rupees(total)}</td></tr></tfoot></table>
        <div className="lg:hidden">{d.pay.map(x => <button key={x.id} type="button" onClick={() => setOpen(x.id)} className="press-row flex min-h-16 w-full items-center gap-3 border-t border-line px-5 py-3 text-left first:border-0"><div className="min-w-0 flex-1"><p className="font-medium">{x.name}</p><p className="truncate text-sm text-ink-2">{[plural(x.worked, 'shift'), x.extra && `${rupees(x.extra)} extra`, x.advance && `${rupees(x.advance)} advance`].filter(Boolean).join(' · ')}</p></div><span className="font-medium tabular-nums">{rupees(x.total)}</span><CaretRightIcon weight="bold" className="size-4 text-ink-2" /></button>)}</div>
      </Panel>
    </div>
    <PaySheet p={p} onClose={() => setOpen(null)} />
    <Confirm open={!!ask} onClose={() => setAsk(null)} title="Approve this pay list?" note="Everyone’s hisaab is locked in at today’s numbers for the accountant." yes="Approve" busy={!!a.busy} error={a.error} onYes={() => void a.run('p', () => s.act('approve_pay', { outlet: ask })).then(ok => { if (ok) { setAsk(null); notify('Pay list approved') } })} />
  </>
}

export const entryTitle = (e: Entry) => e.kind === 'advance' ? 'Advance' : e.note
function PaySheet({ p, onClose }: { p: Pay | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [give, setGive] = useState(''), [call, setCall] = useState<string | null>(null), [last, setLast] = useState(p)
  if (p && p !== last) setLast(p)
  const x = p ?? last
  if (!x) return null
  return <>
    <Sheet open={!!p} onClose={() => { setGive(''); a.clear(); onClose() }} title={x.name} note={`${d.month.name}, ${plural(x.worked, 'shift')} worked`}>
      <div className="grid gap-7">
        <div><p className="font-serif text-4xl">{rupees(x.total)}</p><dl className="mt-4 grid gap-2">{[['Regular pay so far', x.base], ['Extra shifts', x.extra], ['Advances', -x.advance]].map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-ink-2">{k}</dt><dd className="tabular-nums">{rupees(v as number)}</dd></div>)}</dl>{x.unpaid > 0 && <p className="mt-2 text-sm text-ink-2">{plural(x.unpaid, 'missed day')} not paid.</p>}</div>
        <Section title="Entries"><Panel>{x.entries.length ? x.entries.map(e => <button key={e.id} type="button" disabled={!e.call} onClick={() => setCall(e.call)} className="press-row flex min-h-15 w-full items-center gap-3 border-t border-line px-5 py-2.5 text-left first:border-0"><div className="min-w-0 flex-1"><p className="font-medium">{entryTitle(e)}</p><p className="text-sm text-ink-2">{dayText(e.day, { day: 'numeric', month: 'short' })}{e.state === 'pending' ? ', waiting for approval' : e.state === 'refused' ? ', refused' : ''}{e.call ? ', see the call' : ''}</p></div><span className={cn('tabular-nums', e.state !== 'agreed' && 'text-ink-2')}>{e.kind === 'day_off' ? 'Day off' : rupees(e.kind === 'advance' ? -e.amount : e.amount)}</span></button>) : <Empty title="Nothing extra this month" />}</Panel></Section>
        <form className="grid gap-3" onSubmit={e => { e.preventDefault(); void a.run('g', () => s.act('advance', { person: x.id, rupees: give })).then(ok => { if (ok) { setGive(''); notify(`Advance added for ${x.name}`) } }) }}><Rupees label="Give an advance" value={give} onChange={setGive} /><Problem>{a.error}</Problem><Button type="submit" look="outline" busy={!!a.busy} disabled={!give}>Add advance</Button></form>
      </div>
    </Sheet>
    <CallSheet id={call} onClose={() => setCall(null)} />
  </>
}
