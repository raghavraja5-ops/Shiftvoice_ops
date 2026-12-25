import { CaretLeftIcon, CaretRightIcon, PlusIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { addDays, cn, dayText, hours, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Asked, Shift } from '@/lib/types'
import { Badge, Button, Confirm, Empty, Field, IconButton, inputClass, Panel, PageTitle, Problem, Sheet } from '@/ui/base'
import { Assign } from './cover'

const COLOUR: Record<string, string> = { tandoor: 'bg-sky', curry: 'bg-sky', dosa: 'bg-sky', prep: 'bg-sky', counter: 'bg-lilac', service: 'bg-mint', cleaning: 'bg-honey' }
const WORD: Partial<Record<Shift['state'], string>> = { planned: 'Not confirmed', confirmed: 'Confirmed', in: 'Checked in', done: 'Worked', absent: 'Didn’t come', open: 'Empty', short: 'Left empty' }
const word = (x: Shift, today: string) => x.state === 'absent' && x.day >= today ? 'Can’t come' : WORD[x.state]
const gone = (x: Shift) => x.state === 'absent' || x.state === 'off'

const Chip = ({ x, onOpen }: { x: Shift; onOpen: () => void }) => (
  <button type="button" onClick={onOpen} aria-label={`${x.name}, ${x.label}, ${WORD[x.state]}`} className={cn('press grid w-full gap-0.5 rounded-xl px-2 py-2 text-left text-xs', !x.person ? 'bg-ink text-canvas' : COLOUR[x.station], x.state === 'absent' && 'bg-transparent text-ink-2 line-through ring-1 ring-line', x.was && x.person && 'ring-2 ring-ink')}>
    <span className="truncate font-medium">{x.name}</span><span className="truncate opacity-75">{hours(x)}</span></button>
)

export function SchedulePage() {
  const { s, d } = useLead(), [open, setOpen] = useState<string | null>(null), [add, setAdd] = useState<{ person?: string; day?: string } | null>(null), [day, setDay] = useState(d.tomorrow)
  const staff = d.people.filter(p => p.role === 'staff'), at = (p: string | null, x: string) => d.shifts.filter(y => y.person === p && y.day === x)
  const move = (n: number) => { const f = addDays(d.week[0], n); void s.week(f).then(() => setDay(f)) }
  useEffect(() => { if (!d.week.includes(day)) setDay(d.week[0]) }, [d.week]) // eslint-disable-line
  const count = (x: string) => { const r = d.shifts.filter(y => y.day === x && !gone(y)); return [r.filter(y => y.person).length, r.length] }
  const picked = d.shifts.find(x => x.id === open) ?? null
  const range = `${dayText(d.week[0], { day: 'numeric', month: 'short' })} to ${dayText(d.week[6], { day: 'numeric', month: 'short' })}`
  return <>
    <PageTitle title="Schedule">
      <div className="flex items-center rounded-2xl bg-well"><IconButton label="Week before" onClick={() => move(-7)}><CaretLeftIcon weight="bold" className="size-4" /></IconButton><span className="min-w-34 text-center text-sm font-medium tabular-nums">{range}</span><IconButton label="Week after" onClick={() => move(7)}><CaretRightIcon weight="bold" className="size-4" /></IconButton></div>
      {d.week[0] !== d.today && <Button size="sm" className="h-11" onClick={() => void s.week('').then(() => setDay(d.today))}>Today</Button>}
      <Button look="primary" size="sm" className="h-11" onClick={() => setAdd({ day })}><PlusIcon weight="bold" className="size-4" />Add shift</Button>
    </PageTitle>

    <div className="hidden overflow-x-auto lg:block">
      <table className="w-full min-w-[53rem] table-fixed border-separate border-spacing-0 text-sm">
        <thead><tr><th className="w-32 border-b border-ink py-3 text-left font-medium">Team</th>{d.week.map(x => <th key={x} className={cn('border-b border-l border-line border-b-ink px-2 py-3 text-left font-medium', x === d.today && 'bg-stone')}>{x === d.today ? 'Today' : dayText(x, { weekday: 'short', day: 'numeric' })}</th>)}</tr></thead>
        <tbody>
          {d.shifts.some(x => !x.person) && <tr><th className="border-b border-line py-2 pr-3 text-left font-medium">Empty shifts</th>{d.week.map(x => <td key={x} className={cn('border-b border-l border-line p-1.5 align-top', x === d.today && 'bg-stone/60')}><div className="grid gap-1.5">{at(null, x).map(y => <Chip key={y.id} x={y} onOpen={() => setOpen(y.id)} />)}</div></td>)}</tr>}
          {staff.map(p => <tr key={p.id} className="group"><th className="border-b border-line py-2 pr-3 text-left font-normal"><span className="block truncate font-medium">{p.name}</span>{d.outlet === 'all' && <span className="block truncate text-xs text-ink-2">{p.outlet_name}</span>}</th>
            {d.week.map(x => { const r = at(p.id, x); return <td key={x} className={cn('border-b border-l border-line p-1.5 align-top', x === d.today && 'bg-stone/60')}>{r.length ? <div className="grid gap-1.5">{r.map(y => <Chip key={y.id} x={y} onOpen={() => setOpen(y.id)} />)}</div> : x >= d.today && <button type="button" aria-label={`Add a shift for ${p.name}, ${dayText(x, { weekday: 'long' })}`} onClick={() => setAdd({ person: p.id, day: x })} className="press grid h-12 w-full place-items-center rounded-xl text-ink-2 opacity-0 hover:bg-well focus-visible:opacity-100 group-hover:opacity-100"><PlusIcon className="size-4" /></button>}</td> })}</tr>)}
        </tbody>
        <tfoot><tr><th className="py-3 text-left font-medium">Covered</th>{d.week.map(x => { const [n, t] = count(x); return <td key={x} className={cn('border-l border-line px-2 py-3 font-medium tabular-nums', x === d.today && 'bg-stone')}>{n}<span className="font-normal text-ink-2"> of {t}</span></td> })}</tr></tfoot>
      </table>
    </div>

    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:hidden">
      <div role="group" aria-label="Day" className="grid grid-cols-7 gap-1">{d.week.map(x => { const [n, t] = count(x); return <button key={x} type="button" aria-pressed={x === day} onClick={() => setDay(x)} className={cn('press grid justify-items-center gap-0.5 rounded-2xl py-2.5 text-xs text-ink-2', x === day ? 'bg-ink text-canvas' : 'bg-well')}><span>{dayText(x, { weekday: 'short' })}</span><span className={cn('text-lg font-medium', x !== day && 'text-ink')}>{dayText(x, { day: 'numeric' })}</span><span className={cn('size-1.5 rounded-full', n < t ? x === day ? 'bg-canvas' : 'bg-ink' : 'bg-transparent')} /></button> })}</div>
      <Panel>{d.shifts.filter(x => x.day === day).sort((a, b) => Number(!!a.person) - Number(!!b.person) || a.start - b.start).map(x => <button key={x.id} type="button" onClick={() => setOpen(x.id)} className="press-row flex min-h-16 w-full items-center gap-3.5 border-t border-line px-5 py-3 text-left first:border-0">
        <span aria-hidden className={cn('h-10 w-1.5 rounded-full', x.person ? COLOUR[x.station] : 'bg-ink')} /><div className="min-w-0 flex-1"><p className={cn('font-medium', gone(x) && 'text-ink-2 line-through')}>{d.people.find(p => p.id === x.person)?.name ?? 'Nobody yet'}</p><p className="text-sm text-ink-2">{x.name} · {hours(x)}</p></div>{x.state !== 'confirmed' && <Badge tone={x.person ? 'quiet' : 'ink'}>{word(x, d.today)}</Badge>}</button>)}
        {!d.shifts.some(x => x.day === day) && <Empty title="No shifts this day" />}</Panel>
    </div>
    <ShiftSheet x={picked} onClose={() => setOpen(null)} /><AddShift at={add} onClose={() => setAdd(null)} />
  </>
}

function ShiftSheet({ x, onClose }: { x: Shift | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [who, setWho] = useState<{ yes: Asked[]; no: Asked[] } | null>(null), [ask, setAsk] = useState<'absent' | 'remove' | null>(null), [pick, setPick] = useState(false), [last, setLast] = useState(x)
  useEffect(() => { if (x) setLast(x); a.clear(); setWho(null); if (x && !x.person && x.day >= d.today) s.get<{ yes: Asked[]; no: Asked[] }>(`who/${x.id}`).then(setWho, () => {}) }, [x?.id]) // eslint-disable-line
  const y = x ?? last
  if (!y) return null
  const p = d.people.find(q => q.id === y.person), calling = d.covers.some(c => c.shift.id === y.id && c.state === 'calling'), ahead = y.day >= d.today
  const can = ahead && (y.state === 'planned' || y.state === 'confirmed' || y.state === 'in')
  const act = async (key: string, kind: string, body: object) => { if (await a.run(key, () => s.act(kind, body))) { setAsk(null); onClose() } }
  return <>
    <Sheet open={!!x} onClose={onClose} title={p?.name ?? 'Nobody yet'} note={`${y.name}, ${dayText(y.day, { weekday: 'long', day: 'numeric', month: 'short' })}, ${hours(y)}`}
      footer={!p && ahead ? <><Problem>{a.error}</Problem><Button look="primary" size="lg" busy={a.busy === 'cover'} disabled={calling || who?.yes.length === 0} onClick={() => void act('cover', 'cover', { id: y.id })}>{calling ? 'Calling now' : 'Call for cover'}</Button><Button look="outline" size="lg" onClick={() => setPick(true)}>Pick someone</Button></> : can ? <><Problem>{a.error}</Problem><Button look="outline" size="lg" onClick={() => setAsk('absent')}>{y.state === 'in' ? 'Didn’t turn up' : 'Can’t come'}</Button>{y.state !== 'in' && <Button look="danger" size="lg" onClick={() => setAsk('remove')}>Remove shift</Button>}</> : undefined}>
      <div className="grid gap-5"><div className="flex flex-wrap gap-2"><Badge tone={!p ? 'ink' : y.state === 'planned' || y.state === 'absent' ? 'quiet' : 'good'}>{word(y, d.today)}</Badge>{y.was && <Badge>In place of {y.was}</Badge>}</div>
        {who && <Panel>{who.yes.map((q, i) => <div key={q.id} className="flex min-h-15 items-center gap-3 border-t border-line px-5 py-2 first:border-0"><span className="w-5 text-ink-2 tabular-nums">{i + 1}</span><div className="flex-1"><p className="font-medium">{q.name}</p><p className="text-sm text-ink-2">{q.extra ? `${q.extra} extra lately` : 'No extra shifts lately'}</p></div><span className="text-sm tabular-nums">from {rupees(q.cost!)}</span></div>)}
          {who.no.map(q => <div key={q.id} className="flex min-h-15 items-center gap-3 border-t border-line px-5 py-2 text-ink-2 first:border-0"><span className="w-5" /><div className="flex-1"><p>{q.name}</p><p className="text-sm">{q.why}</p></div></div>)}{!who.yes.length && !who.no.length && <Empty title="Nobody else knows this station" />}</Panel>}</div>
    </Sheet>
    <Confirm open={ask === 'absent'} onClose={() => setAsk(null)} title={`${p?.name} isn’t coming?`} note={d.limits.auto ? 'Calling for cover starts right away.' : 'The shift will show as empty.'} yes="Yes, find cover" busy={!!a.busy} error={a.error} onYes={() => void act('absent', 'cannot', { id: y.id })} />
    <Confirm open={ask === 'remove'} onClose={() => setAsk(null)} title="Remove this shift?" note={`${p?.name} won’t be on the schedule for it.`} yes="Remove" busy={!!a.busy} error={a.error} onYes={() => void act('remove', 'shift', { id: y.id, remove: true })} />
    <Assign open={pick} onClose={() => { setPick(false); onClose() }} shift={y} />
  </>
}

function AddShift({ at, onClose }: { at: { person?: string; day?: string } | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), staff = d.people.filter(p => p.role === 'staff')
  const [who, setWho] = useState(''), [day, setDay] = useState(''), [st, setSt] = useState('')
  useEffect(() => { if (at) { a.clear(); setWho(at.person ?? staff[0].id); setDay(at.day && at.day >= d.today ? at.day : d.tomorrow); setSt('') } }, [at]) // eslint-disable-line
  const p = staff.find(x => x.id === who), known = p?.skills ?? [], station = known.includes(st) ? st : known[0]
  return <Sheet open={!!at} onClose={onClose} title="Add a shift" footer={<><Problem>{a.error}</Problem><Button look="primary" size="lg" busy={!!a.busy} disabled={!station} onClick={async () => { if (await a.run('add', () => s.act('shift', { person: who, day, station }))) onClose() }}>Add shift</Button></>}>
    <div className="grid gap-4"><Field label="Who"><select className={inputClass} value={who} onChange={e => setWho(e.target.value)}>{staff.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
      <Field label="Day"><input type="date" className={inputClass} min={d.today} value={day} onChange={e => setDay(e.target.value)} /></Field>
      <Field label="Station"><select className={inputClass} value={station ?? ''} onChange={e => setSt(e.target.value)}>{known.map(k => <option key={k} value={k}>{d.stations[k].name}, {d.stations[k].time}</option>)}</select></Field></div></Sheet>
}
