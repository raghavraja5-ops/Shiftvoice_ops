import { CheckIcon, CopyIcon, PlusIcon } from '@phosphor-icons/react'
import { useEffect, useId, useState } from 'react'
import { Link } from 'wouter'
import { cn, fromClock, plural, rupees, stamp, toClock } from '@/lib/format'
import { useAction } from '@/lib/live'
import { FRAME, signIn, useLead } from '@/lib/session'
import { useTalk } from '@/call/screen'
import type { Lang, Person, Role } from '@/lib/types'
import { Avatar, Button, Choice, Confirm, Facts, Field, inputClass, notify, PageTitle, Panel, Problem, Row, Rupees, Section, Select, Sheet, Switch, Tag, Toggle, Voice } from '@/ui/base'

interface Invite { id: string; link: string; name: string; qr: string }
type View = 'people' | 'access' | 'activity'
export function TeamPage() {
  const { d } = useLead(), [view, setView] = useState<View>('people'), [add, setAdd] = useState(false), [open, setOpen] = useState<string | null>(null), [fresh, setFresh] = useState<string | null>(null)
  // Someone added by voice: their sign-in code comes up as soon as the call ends.
  useEffect(() => { const id = (history.state as { added?: string } | null)?.added; if (id && d.people.some(p => p.id === id)) { history.replaceState(null, ''); setFresh(id); setOpen(id) } }, [d.rev]) // eslint-disable-line
  return <>
    <PageTitle title="Team"><Button size="sm" className="lg:hidden" nativeButton={false} render={<Link href="/limits" />}>Limits</Button><Button look="primary" size="sm" onClick={() => setAdd(true)} icon={<PlusIcon weight="bold" className="size-4" />}>Add person</Button></PageTitle>
    <Choice label="View" className="mb-6 max-w-lg" value={view} onChange={v => setView(v as View)} options={[{ id: 'people', name: 'People' }, { id: 'access', name: 'Who can do what' }, { id: 'activity', name: 'Activity' }]} />
    {view === 'people' && <Panel>{d.people.map(p => <Row key={p.id} onClick={() => setOpen(p.id)} lead={<Avatar name={p.name} />} title={p.name} sub={p.title}><span className="hidden w-40 text-sm text-ink-2 lg:block">{p.outlet_name}</span><span className="w-16 text-right text-sm text-ink-2">{p.lang}</span></Row>)}</Panel>}
    {view === 'access' && <Access />}
    {view === 'activity' && <Panel>{d.log.map(x => <Row key={x.id} title={<span className={cn('font-normal', !x.ok && 'text-bad')}>{x.what}</span>} sub={x.who}><span className="shrink-0 text-sm text-ink-2">{stamp(x.at)}</span></Row>)}</Panel>}
    <AddPerson open={add} onClose={() => setAdd(false)} /><PersonSheet p={d.people.find(x => x.id === open) ?? null} fresh={fresh === open} onClose={() => setOpen(null)} />
  </>
}

function Access() {
  const { d } = useLead(), rs = Object.keys(d.roles) as Role[]
  return <Panel><table className="w-full text-sm"><thead className="bg-soft text-ink-2"><tr><th className="px-5 py-3 text-left font-medium">Action</th>{rs.map(r => <th key={r} className="px-2 py-3 font-medium">{d.roles[r]}</th>)}</tr></thead>
    <tbody>{d.matrix.map(m => <tr key={m.id} className="border-t border-line"><td className="px-5 py-3">{m.what}</td>{rs.map(r => <td key={r} className="px-2 text-center">{m.roles.includes(r) ? <CheckIcon weight="bold" className="mx-auto size-4" aria-label="Yes" /> : <span className="sr-only">No</span>}</td>)}</tr>)}</tbody></table>
    <p className="border-t border-line px-5 py-4 text-sm text-ink-2">Managers see only their own outlet. Staff see only their own shifts and pay. The same rules apply by voice.</p></Panel>
}

function SignIn({ x }: { x: Invite }) {
  const { d } = useLead(), on = d.people.find(p => p.id === x.id)?.joined
  const copy = () => { signIn(x.id); void navigator.clipboard.writeText(x.link).then(() => notify('Link copied'), () => { if (!FRAME) notify('Can’t copy here. Scan the code instead.') }) }
  return (
  <div className="grid justify-items-start gap-4"><img src={x.qr} width={224} height={224} alt={`QR code that signs in ${x.name}`} className="size-56 rounded-2xl border border-line p-3" />{on ? <Tag tone="good">{x.name} is signed in</Tag> : <p className="text-ink-2">Scan with {x.name}’s phone, or send the link. It works once, for a day.{FRAME && ` Copying it also opens ${x.name} on the iPhone here.`}</p>}
    <Button onClick={copy} icon={<CopyIcon className="size-5" />}>Copy link</Button></div>
  )
}

function PersonSheet({ p, fresh, onClose }: { p: Person | null; fresh: boolean; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [link, setLink] = useState<Invite | null>(null), [ask, setAsk] = useState(false), [last, setLast] = useState(p)
  const code = (x: Person) => a.run('l', async () => setLink(await s.post<Invite>('team', { link: x.id })))
  useEffect(() => { if (p) { setLast(p); setLink(null); a.clear(); if (fresh) void code(p) } }, [p?.id]) // eslint-disable-line
  const x = p ?? last
  if (!x) return null
  return <><Sheet open={!!p} onClose={onClose} title={fresh ? `${x.name} is added` : x.name} note={`${x.title}, ${x.outlet_name}`} footer={fresh ? <Button onClick={onClose}>Done</Button> : x.can ? <Button look="danger" onClick={() => setAsk(true)}>Remove {x.name}</Button> : undefined}>
    <div className="grid gap-6">{!fresh && <Facts rows={([['Sign-in name', x.sign_in ?? ''], ['Stations', x.skills.map(k => d.stations[k].name).join(', ')], ['Language', x.lang]] as [string, string][]).filter(r => r[1])} />}
      {x.can && (link ? <SignIn x={link} /> : <Button busy={!!a.busy} onClick={() => void code(x)}>{x.joined ? 'New sign-in link' : 'Sign in on their phone'}</Button>)}<Problem>{a.error}</Problem></div></Sheet>
    <Confirm open={ask} onClose={() => setAsk(false)} title={`Remove ${x.name}?`} note="They’ll be signed out everywhere. Their pay record stays." yes="Remove" busy={a.busy === 'r'} error={a.error} onYes={() => void a.run('r', () => s.post('team', { remove: x.id })).then(ok => { if (ok) { setAsk(false); onClose() } })} /></>
}

function AddPerson({ open, onClose }: { open: boolean; onClose: () => void }) {
  const talk = useTalk(), { s, d } = useLead(), a = useAction(), [name, setName] = useState(''), [role, setRole] = useState<Role>('staff'), [outlet, setOutlet] = useState(d.outlets[0].id), [lang, setLang] = useState<Lang>('ta-IN'), [pay, setPay] = useState(''), [skills, setSkills] = useState<string[]>([]), [done, setDone] = useState<Invite | null>(null)
  useEffect(() => { if (open) { setName(''); setPay(''); setSkills([]); setDone(null); setRole('staff'); setLang(d.me.lang); a.clear() } }, [open]) // eslint-disable-line
  return <Sheet open={open} onClose={onClose} title={done ? `${done.name} is added` : 'Add a person'} footer={done ? <Button onClick={onClose}>Done</Button> : <><Problem>{a.error}</Problem><Button look="primary" busy={!!a.busy} disabled={!name.trim() || role !== 'owner' && !pay || role === 'staff' && !skills.length} onClick={() => a.run('add', async () => setDone(await s.post<Invite>('team', { name, role, outlet, lang, pay: pay || 0, skills: skills.filter(k => k in d.hours[outlet]) })))}>Add</Button></>}>
    {done ? <SignIn x={done} /> : <div className="grid gap-5"><Button size="call" onClick={() => { onClose(); talk('person') }} icon={<Voice className="-ml-2" />}>Add by talking</Button><Field label="Name"><input className={inputClass} value={name} onChange={e => setName(e.target.value)} maxLength={40} autoComplete="off" /></Field>
      {d.may_add.length > 1 && <Field label="Role"><Select value={role} onChange={e => setRole(e.target.value as Role)}>{d.may_add.map(r => <option key={r} value={r}>{d.roles[r]}</option>)}</Select></Field>}
      {d.outlets.length > 1 && role !== 'owner' && <Field label="Outlet"><Select value={outlet} onChange={e => setOutlet(e.target.value)}>{d.outlets.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></Field>}
      {role === 'staff' && <fieldset className="grid gap-2"><legend className="mb-2 text-sm font-medium">Stations they know</legend><div className="flex flex-wrap gap-2">{Object.entries(d.stations).filter(([k]) => k in d.hours[outlet]).map(([k, v]) => { const on = skills.includes(k); return <Toggle key={k} on={on} onClick={() => setSkills(on ? skills.filter(x => x !== k) : [...skills, k])}>{v.name}</Toggle> })}</div></fieldset>}
      <Field label="Language they speak"><Select value={lang} onChange={e => setLang(e.target.value as Lang)}>{(Object.keys(d.langs) as Lang[]).map(l => <option key={l} value={l}>{d.langs[l]}</option>)}</Select></Field>
      {role !== 'owner' && <Rupees label="Monthly pay" value={pay} onChange={setPay} />}</div>}
  </Sheet>
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
function Pick({ title, value, options, unit, can, onPick }: { title: string; value: number; options: number[]; unit: (n: number) => string; can: boolean; onPick: (n: number) => void }) {
  const id = useId(), all = [...new Set([...options, value])].sort((x, y) => x - y)
  return <div className="flex min-h-16 items-center gap-4 border-t border-line px-5 py-2 first:border-t-0"><label htmlFor={id} className="flex-1 font-medium">{title}</label>{can ? <Select id={id} className="w-32" value={value} onChange={e => onPick(Number(e.target.value))}>{all.map(n => <option key={n} value={n}>{unit(n)}</option>)}</Select> : <span>{unit(value)}</span>}</div>
}

interface Station { outlet: string; station: string }
/** A station's hours from now on. Coming shifts move with it. */
function StationSheet({ at, onClose }: { at: Station | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [last, setLast] = useState(at), [from, setFrom] = useState(''), [to, setTo] = useState(''), [need, setNeed] = useState(0)
  useEffect(() => { if (at) { const h = d.hours[at.outlet][at.station]; setLast(at); setFrom(toClock(h.start)); setTo(toClock(h.end)); setNeed(h.need); a.clear() } }, [at]) // eslint-disable-line
  const x = at ?? last
  if (!x) return null
  const h = d.hours[x.outlet][x.station], same = from === toClock(h.start) && to === toClock(h.end) && need === h.need
  const save = async () => { if (await a.run('st', async () => { const r = await s.act('limit', { key: 'stations', value: { ...x, start: fromClock(from), end: fromClock(to, true), need } }); if (r.means) notify(r.means) })) onClose() }
  return <Sheet open={!!at} onClose={onClose} title={d.stations[x.station].name} note={d.outlets.find(o => o.id === x.outlet)?.name} footer={<><Problem>{a.error}</Problem><Button look="primary" busy={!!a.busy} disabled={same || !from || !to} onClick={() => void save()}>Save</Button></>}>
    <div className="grid gap-5"><div className="grid grid-cols-2 gap-3"><Field label="Starts"><input type="time" className={inputClass} value={from} onChange={e => setFrom(e.target.value)} /></Field><Field label="Ends"><input type="time" className={inputClass} value={to} onChange={e => setTo(e.target.value)} /></Field></div>
      <Field label="Fewest people a day"><Select value={need} onChange={e => setNeed(Number(e.target.value))}>{[0, 1, 2, 3, 4, 5, 6].map(n => <option key={n} value={n}>{n}</option>)}</Select></Field></div></Sheet>
}

export function LimitsPage() {
  const talk = useTalk(), { s, d } = useLead(), a = useAction(), can = d.can.includes('rules.change'), l = d.limits, [max, setMax] = useState(String(l.max_extra)), [at, setAt] = useState<Station | null>(null)
  useEffect(() => setMax(String(l.max_extra)), [l.max_extra])
  const set = (key: string, value: unknown) => void a.run(key, async () => { const r = await s.act('limit', { key, value }); if (r.means) notify(r.means) })
  return <div className="max-w-3xl">
    <PageTitle title="Limits"><Button size="sm" onClick={() => talk('limits')} icon={<Voice className="-ml-1 bar-2" />}>{can ? 'Change by talking' : `Ask ${d.owner ?? 'the owner'} for a change`}</Button></PageTitle>
    <div className="grid gap-10">
      {!can && d.asks.length > 0 && <Section title={`Waiting for ${d.owner ?? 'the owner'}`}><Panel>{d.asks.map(x => <Row key={x.id} title={<span className="block first-letter:uppercase">{x.text}</span>} sub={stamp(x.at)} />)}</Panel></Section>}
      <Section title="When finding cover"><Panel>
        <form className="flex items-end gap-2 p-5" onSubmit={e => { e.preventDefault(); set('max_extra', max) }}>{can ? <><div className="flex-1"><Rupees label="Most extra pay for one shift" value={max} onChange={setMax} /></div><Button type="submit" look="primary" busy={a.busy === 'max_extra'} disabled={!max || Number(max) === l.max_extra}>Save</Button></> : <div className="flex flex-1 justify-between gap-4"><span className="font-medium">Most extra pay for one shift</span><span>{rupees(l.max_extra)}</span></div>}</form>
        <Pick title="Rest between two shifts" value={l.min_rest} options={[8, 9, 10, 11, 12, 14]} unit={n => `${n} hours`} can={can} onPick={n => set('min_rest', n)} />
        <Pick title="Extra shifts per person in 30 days" value={l.max_covers} options={[1, 2, 3, 4, 5, 6, 8]} unit={String} can={can} onPick={n => set('max_covers', n)} />
        <div className="grid gap-3 border-t border-line p-5"><p className="font-medium">Days nobody gets off in exchange</p><div className="grid grid-cols-7 gap-1 sm:max-w-md">{DAYS.map((n, i) => { const on = l.no_off.includes(i); return <Toggle key={n} on={on} disabled={!can || !!a.busy} className="px-0" onClick={() => set('no_off', on ? l.no_off.filter(x => x !== i) : [...l.no_off, i])}>{n}</Toggle> })}</div></div>
        <Switch label="Start calling as soon as someone can’t come" disabled={!can} checked={l.auto} onChange={e => set('auto', e.target.checked)} />
        <Switch label="No calls from 10 pm to 7 am, unless the shift starts early" disabled={!can} checked={l.quiet} onChange={e => set('quiet', e.target.checked)} />
      </Panel></Section>
      <Section title="Every day"><Panel><Pick title="Check tomorrow’s team at" value={l.check_at} options={[16, 17, 18, 19, 20, 21]} unit={n => `${n - 12} pm`} can={can} onPick={n => set('check_at', n)} /><Pick title="Paid absences per month" value={l.paid_leaves} options={[0, 1, 2, 3, 4]} unit={String} can={can} onPick={n => set('paid_leaves', n)} /></Panel></Section>
      {d.outlets.filter(o => d.outlet === 'all' || o.id === d.outlet).map(o => <Section key={o.id} title={`Stations at ${o.name}`}><Panel>{Object.entries(d.hours[o.id]).map(([k, h]) => <Row key={k} onClick={can ? () => setAt({ outlet: o.id, station: k }) : undefined} title={d.stations[k].name} sub={h.need ? `At least ${plural(h.need, 'person', 'people')} a day` : 'Can run without anyone'}><span className="text-right text-sm">{h.time}</span></Row>)}</Panel></Section>)}
    </div>
    <Problem className="mt-4">{a.error}</Problem>{!can && <p className="mt-4 text-sm text-ink-2">Only the owner can change these.</p>}
    <StationSheet at={at} onClose={() => setAt(null)} />
  </div>
}
