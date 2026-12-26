import { DownloadSimpleIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { cn, dayText, plural, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Entry, LeadState, Pay } from '@/lib/types'
import { Button, Confirm, Empty, Facts, notify, PageTitle, Panel, Problem, Row, Rupees, Section, Sheet, Tag } from '@/ui/base'
import { CallSheet } from './calls'

const csv = (d: LeadState) => {
  const rows = [['Name', 'Outlet', 'Shifts worked', 'Days missed', 'Regular pay', 'Extra shifts', 'Advances', 'Due'], ...d.pay.map(p => [p.name, p.outlet_name, p.worked, p.absent, p.base, p.extra, p.advance, p.total])]
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(c => `"${String(c).replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`).join(',')).join('\n')], { type: 'text/csv' })); a.download = `pay-${d.month.id}.csv`; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}

const head = 'px-4 py-3 text-right font-medium', num = 'px-4 py-3 text-right'
export function PayPage() {
  const { s, d } = useLead(), a = useAction(), [open, setOpen] = useState<string | null>(null), [ask, setAsk] = useState<string | null>(null)
  const total = d.pay.reduce((n, p) => n + p.total, 0), here = d.outlet === 'all' ? d.outlets : d.outlets.filter(o => o.id === d.outlet), p = d.pay.find(x => x.id === open) ?? null
  const approve = async () => { if (await a.run('p', () => s.act('approve_pay', { outlet: ask }))) { setAsk(null); notify('Pay list approved') } }
  return <>
    <PageTitle title={`${d.month.name} pay`}><div className="flex flex-wrap gap-2"><Button size="sm" onClick={() => csv(d)} icon={<DownloadSimpleIcon weight="bold" className="size-4" />}>Export Payroll CSV</Button><Button size="sm" onClick={() => { window.location.href = '/shift-cover/?dictate=1' }}>Dictate Shift Handover</Button></div></PageTitle>
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Panel>{here.map(o => { const done = d.month.approved[o.id], due = d.pay.filter(x => x.outlet_name === o.name && x.role === 'staff').reduce((n, x) => n + x.total, 0); return (
        <div key={o.id} className="flex flex-wrap items-center justify-between gap-4 border-t border-line p-5 first:border-t-0"><div><p className="figure text-3xl">{rupees(due)}</p><p className="mt-1 text-sm text-ink-2">{here.length > 1 ? `${o.name}, due` : 'Due'} so far, paid by the 7th</p></div>
          {done ? <Tag tone="good">Approved by {done.by}</Tag> : <Button look="primary" onClick={() => setAsk(o.id)}>Approve pay list</Button>}</div>) })}</Panel>
      <Panel className="hidden lg:block">
        <table className="w-full text-sm"><thead className="bg-soft text-ink-2"><tr><th className="px-5 py-3 text-left font-medium">Name</th><th className={head}>Worked</th><th className={head}>Missed</th><th className={head}>Regular pay</th><th className={head}>Extra shifts</th><th className={head}>Advances</th><th className={cn(head, 'pr-5')}>Due</th></tr></thead>
          <tbody>{d.pay.map(x => <tr key={x.id} className="press-row border-t border-line"><td className="px-5 py-2"><button type="button" onClick={() => setOpen(x.id)} className="min-h-10 text-left font-medium underline-offset-4 hover:underline">{x.name}{d.outlet === 'all' && <span className="block font-normal text-ink-2">{x.outlet_name}</span>}</button></td><td className={num}>{x.worked}</td><td className={num}>{x.absent || ''}</td><td className={num}>{rupees(x.base)}</td><td className={num}>{x.extra ? rupees(x.extra) : ''}</td><td className={num}>{x.advance ? rupees(-x.advance) : ''}</td><td className={cn(num, 'pr-5 font-medium')}>{rupees(x.total)}</td></tr>)}</tbody>
          <tfoot><tr className="border-t border-line bg-soft font-medium"><td className="px-5 py-3">{plural(d.pay.length, 'person', 'people')}</td><td colSpan={5} /><td className={cn(num, 'pr-5')}>{rupees(total)}</td></tr></tfoot></table>
      </Panel>
      <Panel className="lg:hidden">{d.pay.map(x => <Row key={x.id} onClick={() => setOpen(x.id)} title={x.name} sub={[plural(x.worked, 'shift'), x.extra && `${rupees(x.extra)} extra`, x.advance && `${rupees(x.advance)} advance`].filter(Boolean).join(', ')}><span className="font-medium">{rupees(x.total)}</span></Row>)}</Panel>
    </div>
    <PaySheet p={p} onClose={() => setOpen(null)} />
    <Confirm look="primary" open={!!ask} onClose={() => setAsk(null)} title="Approve this pay list?" note="Everyone’s hisaab is locked in at today’s numbers for payroll." yes="Approve" busy={!!a.busy} error={a.error} onYes={() => void approve()} />
  </>
}

const entryTitle = (e: Entry) => e.kind === 'advance' ? 'Advance' : e.note
function PaySheet({ p, onClose }: { p: Pay | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [give, setGive] = useState(''), [call, setCall] = useState<string | null>(null), [last, setLast] = useState(p)
  if (p && p !== last) setLast(p)
  const x = p ?? last
  if (!x) return null
  const advance = async () => { if (await a.run('g', () => s.act('advance', { person: x.id, rupees: give }))) { setGive(''); notify(`Advance added for ${x.name}`) } }
  return <>
    <Sheet open={!!p} onClose={() => { setGive(''); a.clear(); onClose() }} title={x.name} note={`${d.month.name}, ${plural(x.worked, 'shift')} worked`}>
      <div className="grid gap-8">
        <div className="grid gap-4"><p className="figure text-4xl">{rupees(x.total)}</p><Facts rows={[['Regular pay so far', rupees(x.base)], ['Extra shifts', rupees(x.extra)], ['Advances', rupees(-x.advance)]]} />{x.unpaid > 0 && <p className="text-sm text-ink-2">{plural(x.unpaid, 'missed day')} not paid.</p>}</div>
        <Section title="Entries"><Panel>{x.entries.length ? x.entries.map(e => <Row key={e.id} onClick={e.call ? () => setCall(e.call) : undefined} title={entryTitle(e)} sub={`${dayText(e.day, { day: 'numeric', month: 'short' })}${e.state === 'pending' ? ', waiting for approval' : e.state === 'refused' ? ', refused' : ''}${e.call ? ', see the call' : ''}`}><span className={cn(e.state !== 'agreed' && 'text-ink-2')}>{e.kind === 'day_off' ? 'Day off' : rupees(e.kind === 'advance' ? -e.amount : e.amount)}</span></Row>) : <Empty title="Nothing extra this month" />}</Panel></Section>
        <form className="grid gap-3" onSubmit={e => { e.preventDefault(); void advance() }}><Rupees label="Give an advance" value={give} onChange={setGive} /><Problem>{a.error}</Problem><Button type="submit" busy={!!a.busy} disabled={!give}>Add advance</Button></form>
      </div>
    </Sheet>
    <CallSheet id={call} onClose={() => setCall(null)} />
  </>
}
