import { CheckIcon, CopyIcon, PlusIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { Link } from 'wouter'
import { cn, stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Lang, Person, Role } from '@/lib/types'
import { Avatar, Button, Choice, Confirm, Field, inputClass, notify, PageTitle, Panel, Problem, Rupees, Section, Sheet } from '@/ui/base'

interface Invite { link: string; name: string; qr: string }
type View = 'people' | 'access' | 'activity'
export function TeamPage() {
  const { d } = useLead(), [view, setView] = useState<View>('people'), [add, setAdd] = useState(false), [open, setOpen] = useState<string | null>(null)
  return <>
    <PageTitle title="Team"><Link href="/limits" className="press inline-flex h-11 items-center rounded-xl bg-well px-3.5 text-sm font-medium lg:hidden">Limits</Link><Button look="primary" size="sm" className="h-11" onClick={() => setAdd(true)}><PlusIcon weight="bold" className="size-4" />Add person</Button></PageTitle>
    <Choice label="View" className="mb-5 max-w-md" value={view} onChange={v => setView(v as View)} options={[{ id: 'people', name: 'People' }, { id: 'access', name: 'Who can do what' }, { id: 'activity', name: 'Activity' }]} />
    {view === 'people' && <Panel>{d.people.map(p => <button key={p.id} type="button" onClick={() => setOpen(p.id)} className="press-row flex min-h-16 w-full items-center gap-3.5 border-t border-line px-5 py-2.5 text-left first:border-0 lg:px-6"><Avatar name={p.name} /><div className="min-w-0 flex-1 lg:grid lg:grid-cols-3 lg:items-center"><p className="font-medium">{p.name}</p><p className="truncate text-sm text-ink-2 lg:text-base">{p.role === 'staff' ? p.skills.map(k => d.stations[k].name).join(', ') : p.role_name}</p><p className="hidden text-ink-2 lg:block">{p.outlet_name}</p></div><span className="w-16 text-right text-sm text-ink-2">{p.lang}</span></button>)}</Panel>}
    {view === 'access' && <Access />}
    {view === 'activity' && <Panel>{d.log.map(x => <div key={x.id} className="flex gap-4 border-t border-line px-5 py-3.5 first:border-0 lg:px-6"><div className="min-w-0 flex-1"><p className={cn(!x.ok && 'font-medium text-bad')}>{x.what}</p><p className="text-sm text-ink-2">{x.who}</p></div><span className="shrink-0 text-sm text-ink-2 tabular-nums">{stamp(x.at)}</span></div>)}</Panel>}
    <AddPerson open={add} onClose={() => setAdd(false)} /><PersonSheet p={d.people.find(x => x.id === open) ?? null} onClose={() => setOpen(null)} />
  </>
}

function Access() {
  const { d } = useLead(), rs = Object.keys(d.roles) as Role[]
  return <Panel><table className="w-full text-sm"><thead><tr className="border-b border-ink"><th className="px-5 py-4 text-left font-medium lg:px-6">Action</th>{rs.map(r => <th key={r} className="px-2 py-4 font-medium">{d.roles[r]}</th>)}</tr></thead>
    <tbody>{d.matrix.map(m => <tr key={m.id} className="border-b border-line last:border-0"><td className="px-5 py-3 lg:px-6">{m.what}</td>{rs.map(r => <td key={r} className="px-2 text-center">{m.roles.includes(r) ? <CheckIcon weight="bold" className="mx-auto size-4" aria-label="Yes" /> : <span className="sr-only">No</span>}</td>)}</tr>)}</tbody></table>
    <p className="border-t border-line px-5 py-4 text-sm text-ink-2 lg:px-6">Managers see only their own outlet. Staff see only their own shifts and pay. The same rules apply by voice.</p></Panel>
}

const SignIn = ({ x }: { x: Invite }) => (
  <div className="grid justify-items-center gap-4 text-center"><img src={x.qr} alt={`QR code that signs in ${x.name}`} className="size-56 rounded-3xl bg-white p-3 shadow-card" /><p className="text-ink-2">Scan with {x.name}’s phone. It works once, for a day.</p>
    <Button onClick={() => void navigator.clipboard.writeText(x.link).then(() => notify('Link copied'), () => notify('Can’t copy here. Scan the code instead.'))}><CopyIcon className="size-5" />Copy link</Button></div>
)

function PersonSheet({ p, onClose }: { p: Person | null; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [link, setLink] = useState<Invite | null>(null), [ask, setAsk] = useState(false), [last, setLast] = useState(p)
  useEffect(() => { if (p) { setLast(p); setLink(null); a.clear() } }, [p?.id]) // eslint-disable-line
  const x = p ?? last
  if (!x) return null
  return <><Sheet open={!!p} onClose={onClose} title={x.name} note={`${x.role_name}, ${x.outlet_name}`} footer={x.can ? <Button look="danger" onClick={() => setAsk(true)}>Remove {x.name}</Button> : undefined}>
    <div className="grid gap-6"><dl className="grid gap-3">{[['Stations', x.skills.map(k => d.stations[k].name).join(', ')], ['Language', x.lang]].filter(r => r[1]).map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-ink-2">{k}</dt><dd className="text-right">{v}</dd></div>)}</dl>
      {x.can && (link ? <SignIn x={link} /> : <Button look="outline" busy={!!a.busy} onClick={() => a.run('l', async () => setLink(await s.post<Invite>('team', { link: x.id })))}>Sign in on their phone</Button>)}<Problem>{a.error}</Problem></div></Sheet>
    <Confirm open={ask} onClose={() => setAsk(false)} title={`Remove ${x.name}?`} note="They’ll be signed out everywhere. Their pay record stays." yes="Remove" busy={a.busy === 'r'} error={a.error} onYes={() => void a.run('r', () => s.post('team', { remove: x.id })).then(ok => { if (ok) { setAsk(false); onClose() } })} /></>
}

function AddPerson({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [name, setName] = useState(''), [role, setRole] = useState<Role>('staff'), [outlet, setOutlet] = useState(d.outlets[0].id), [lang, setLang] = useState<Lang>('hi-IN'), [pay, setPay] = useState(''), [skills, setSkills] = useState<string[]>([]), [done, setDone] = useState<Invite | null>(null)
  useEffect(() => { if (open) { setName(''); setPay(''); setSkills([]); setDone(null); setRole('staff'); a.clear() } }, [open]) // eslint-disable-line
  return <Sheet open={open} onClose={onClose} title={done ? `${done.name} is added` : 'Add a person'} footer={done ? <Button size="lg" onClick={onClose}>Done</Button> : <><Problem>{a.error}</Problem><Button look="primary" size="lg" busy={!!a.busy} disabled={!name.trim() || role === 'staff' && !skills.length} onClick={() => a.run('add', async () => setDone(await s.post<Invite>('team', { name, role, outlet, lang, pay: pay || 0, skills })))}>Add</Button></>}>
    {done ? <SignIn x={done} /> : <div className="grid gap-5"><Field label="Name"><input className={inputClass} value={name} onChange={e => setName(e.target.value)} maxLength={40} autoComplete="off" /></Field>
      {d.may_add.length > 1 && <Field label="Role"><select className={inputClass} value={role} onChange={e => setRole(e.target.value as Role)}>{d.may_add.map(r => <option key={r} value={r}>{d.roles[r]}</option>)}</select></Field>}
      {d.outlets.length > 1 && role !== 'owner' && <Field label="Outlet"><select className={inputClass} value={outlet} onChange={e => setOutlet(e.target.value)}>{d.outlets.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></Field>}
      {role === 'staff' && <fieldset className="grid gap-2"><legend className="mb-1.5 text-sm font-medium">Stations they know</legend><div className="flex flex-wrap gap-2">{Object.entries(d.stations).map(([k, v]) => { const on = skills.includes(k); return <button key={k} type="button" aria-pressed={on} onClick={() => setSkills(on ? skills.filter(x => x !== k) : [...skills, k])} className={cn('press h-11 rounded-full px-4 text-sm font-medium', on ? 'bg-ink text-canvas' : 'bg-well')}>{v.name}</button> })}</div></fieldset>}
      <Field label="Language they speak"><select className={inputClass} value={lang} onChange={e => setLang(e.target.value as Lang)}>{(Object.keys(d.langs) as Lang[]).map(l => <option key={l} value={l}>{d.langs[l]}</option>)}</select></Field>
      {role !== 'owner' && <Rupees label="Monthly pay" value={pay} onChange={setPay} />}</div>}
  </Sheet>
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export function LimitsPage() {
  const { s, d } = useLead(), a = useAction(), can = d.can.includes('rules.change'), l = d.limits, [max, setMax] = useState(String(l.max_extra))
  useEffect(() => setMax(String(l.max_extra)), [l.max_extra])
  const set = (key: string, value: unknown) => a.run(key, () => s.act('limit', { key, value }))
  const Pick = ({ k, title, options, unit }: { k: keyof typeof l; title: string; options: number[]; unit: (n: number) => string }) => (
    <div className="flex min-h-17 items-center gap-4 border-t border-line px-5 py-3 lg:px-6"><label htmlFor={k} className="flex-1 font-medium">{title}</label>{can ? <select id={k} className={cn(inputClass, 'w-auto')} value={l[k] as number} onChange={e => void set(k, Number(e.target.value))}>{[...new Set([...options, l[k] as number])].sort((x, y) => x - y).map(n => <option key={n} value={n}>{unit(n)}</option>)}</select> : <span className="tabular-nums">{unit(l[k] as number)}</span>}</div>)
  return <div className="max-w-3xl">
    <PageTitle title="Limits" />
    <Section title="When finding cover"><Panel>
      <form className="grid gap-3 px-5 py-4 sm:flex sm:items-end lg:px-6" onSubmit={e => { e.preventDefault(); void set('max_extra', max) }}>{can ? <><div className="flex-1"><Rupees label="Most extra pay for one shift" value={max} onChange={setMax} /></div><Button type="submit" look="primary" busy={a.busy === 'max_extra'} disabled={!max || Number(max) === l.max_extra}>Save</Button></> : <div className="flex flex-1 justify-between"><span className="font-medium">Most extra pay for one shift</span><span>₹{l.max_extra.toLocaleString('en-IN')}</span></div>}</form>
      <Pick k="min_rest" title="Rest between two shifts" options={[8, 9, 10, 11, 12, 14]} unit={n => `${n} hours`} />
      <Pick k="max_covers" title="Extra shifts per person in 30 days" options={[1, 2, 3, 4, 5, 6, 8]} unit={String} />
      <div className="grid gap-3 border-t border-line px-5 py-4 lg:px-6"><p className="font-medium">Days nobody gets off in exchange</p><div className="grid grid-cols-7 gap-1.5 sm:flex">{DAYS.map((n, i) => { const on = l.no_off.includes(i); return <button key={n} type="button" disabled={!can || !!a.busy} aria-pressed={on} onClick={() => void set('no_off', on ? l.no_off.filter(x => x !== i) : [...l.no_off, i])} className={cn('press h-11 rounded-xl text-sm font-medium sm:w-14', on ? 'bg-ink text-canvas' : 'bg-well')}>{n}</button> })}</div></div>
      <label className="flex min-h-17 items-center gap-4 border-t border-line px-5 py-3 lg:px-6"><span className="flex-1 font-medium">Start calling as soon as someone can’t come</span><input type="checkbox" role="switch" disabled={!can} checked={l.auto} onChange={e => void set('auto', e.target.checked)} className="relative h-7 w-12 shrink-0 cursor-pointer appearance-none rounded-full bg-well-2 transition-colors before:absolute before:top-1 before:left-1 before:size-5 before:rounded-full before:bg-surface before:shadow-card before:transition-transform checked:bg-ink checked:before:translate-x-5 disabled:opacity-60" /></label>
      <label className="flex min-h-17 items-center gap-4 border-t border-line px-5 py-3 lg:px-6"><span className="flex-1 font-medium">No calls from 10 pm to 7 am, unless the shift starts early</span><input type="checkbox" role="switch" disabled={!can} checked={l.quiet} onChange={e => void set('quiet', e.target.checked)} className="relative h-7 w-12 shrink-0 cursor-pointer appearance-none rounded-full bg-well-2 transition-colors before:absolute before:top-1 before:left-1 before:size-5 before:rounded-full before:bg-surface before:shadow-card before:transition-transform checked:bg-ink checked:before:translate-x-5 disabled:opacity-60" /></label>
    </Panel></Section>
    <Section title="Every day" className="mt-8"><Panel className="[&>div:first-child]:border-t-0"><Pick k="check_at" title="Check tomorrow’s team at" options={[16, 17, 18, 19, 20, 21]} unit={n => `${n - 12} pm`} /><Pick k="paid_leaves" title="Paid absences per month" options={[0, 1, 2, 3, 4]} unit={String} /></Panel></Section>
    <Problem className="mt-4 px-1">{a.error}</Problem>{!can && <p className="mt-4 px-1 text-sm text-ink-2">Only the owner can change these.</p>}
  </div>
}
