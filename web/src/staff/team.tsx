import { CheckIcon, CopyIcon, UserPlusIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { clock, cn, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { Lang, Member, Role } from '@/lib/types'
import { Button, Choice, Confirm, inputClass, notify, Panel, Problem, Section, Sheet, Stepper } from '@/ui/base'
import { PageTitle } from './shell'

type View = 'people' | 'rules' | 'access' | 'activity'
export function TeamPage() {
  const { d } = useSession()
  const [view, setView] = useState<View>('people'), [add, setAdd] = useState(false)
  return (
    <>
      <PageTitle title="Team">{view === 'people' && <Button size="sm" look="primary" onClick={() => setAdd(true)}><UserPlusIcon weight="bold" className="size-4" />Add person</Button>}</PageTitle>
      <div className="grid max-w-2xl grid-cols-[minmax(0,1fr)] gap-6">
        <Choice label="View" value={view} onChange={v => setView(v as View)} options={[{ id: 'people', name: 'People' }, ...(d.rules ? [{ id: 'rules', name: 'Rules' }] : []), { id: 'access', name: 'Access' }, ...(d.log ? [{ id: 'activity', name: 'Activity' }] : [])]} />
        {view === 'people' && <Panel>{d.team!.map(m => <Person key={m.id} m={m} />)}</Panel>}
        {view === 'rules' && <Rules />}
        {view === 'access' && <Access />}
        {view === 'activity' && <Panel>{d.log!.map(x => <div key={x.id} className="flex gap-3 border-t border-line px-4 py-3 first:border-0"><div className="min-w-0 flex-1"><p className={cn('text-sm font-medium', !x.ok && 'text-bad')}>{!x.ok && 'Blocked: '}{x.what}</p><p className="text-sm text-ink-2">{[x.who, d.outlets.length > 1 && x.outlet].filter(Boolean).join(' · ')}</p></div><span className="text-sm text-ink-3 tabular-nums">{clock(x.at)}</span></div>)}</Panel>}
      </div>
      <Invite open={add} onClose={() => setAdd(false)} />
    </>
  )
}

function Person({ m }: { m: Member }) {
  const { s } = useSession()
  const a = useAction(), [ask, setAsk] = useState(false)
  return (
    <div className="flex min-h-16 items-center gap-3 border-t border-line px-4 py-2 first:border-0">
      <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-fill text-sm font-semibold">{m.name[0]}</span>
      <div className="min-w-0 flex-1"><p className="font-medium">{m.name}</p><p className="text-sm text-ink-2">{m.role_name} · {m.outlet}</p></div>
      {m.can && <Button size="sm" look="danger" onClick={() => setAsk(true)}>Remove</Button>}
      <Confirm open={ask} onClose={() => setAsk(false)} title={`Remove ${m.name}?`} note="They’ll be signed out straight away on every phone." yes="Remove" no="Keep" busy={!!a.busy} error={a.error} onYes={() => a.run('r', async () => { await s.post('team', { remove: m.id }); notify(`${m.name} removed`) })} />
    </div>
  )
}

function Rules() {
  const { s, d } = useSession()
  const r = d.rules!, can = d.can.includes('rules.change'), a = useAction()
  const set = (rule: string, value: number) => a.run(rule, () => s.act('set_rule', { rule, value }))
  const Row = ({ rule, title, note, value, min, max, suffix, step = 1 }: { rule: string; title: string; note: string; value: number; min: number; max: number; suffix?: string; step?: number }) => (
    <div className="grid gap-3 border-t border-line p-4 first:border-0 sm:flex sm:items-center"><div className="flex-1"><p className="font-medium">{title}</p><p className="text-sm text-ink-2">{note}</p></div>
      <div className="justify-self-start">{can && step === 1 ? <Stepper label={title} value={value} min={min} max={max} suffix={suffix} onChange={v => void set(rule, v)} /> : can ? <Limit value={value} save={v => set(rule, v)} /> : <span className="font-semibold tabular-nums">{step > 1 ? rupees(value) : `${value}${suffix ? ` ${suffix}` : ''}`}</span>}</div></div>
  )
  return (
    <>
      <Problem>{a.error}</Problem>
      <Panel>
        <Row rule="low_off" title="Keep the last plates for tables" note="Delivery stops when this many are left." value={r.low_off} min={0} max={20} />
        <Row rule="remind_min" title="Remind the counter" note="When a finished dish is still on Swiggy or Zomato." value={r.remind_min} min={1} max={30} suffix="min" />
        <Row rule="alert_min" title="Tell the manager" note="When nobody has taken it off, or a customer is still waiting." value={r.alert_min} min={1} max={60} suffix="min" />
        <Row rule="spend_limit" title="Manager’s supplier limit" note="Bigger orders go to the owner." value={r.spend_limit} min={0} max={500000} step={1000} />
      </Panel>
      {d.swaps && <Section title="Offer instead"><Panel>{d.swaps.map(x => <div key={x.dish} className="flex min-h-13 flex-wrap items-center gap-x-2 border-t border-line px-4 py-2 first:border-0"><span className="text-ink-2">{x.dish}</span><span aria-label="is replaced by" className="text-ink-3">→</span><span className="font-medium">{x.to}</span></div>)}</Panel></Section>}
    </>
  )
}
function Limit({ value, save }: { value: number; save: (n: number) => Promise<boolean> }) {
  const [text, setText] = useState(String(value)), n = Number(text), changed = n !== value && text !== ''
  return <form className="flex items-center gap-2" onSubmit={e => { e.preventDefault(); void save(n) }}><span className="relative"><span className="absolute top-2.5 left-3 text-ink-2">₹</span><input inputMode="numeric" aria-label="Limit in rupees" value={text} onChange={e => setText(e.target.value.replace(/\D/g, '').slice(0, 6))} className={cn(inputClass, 'h-11 w-28 pl-7 tabular-nums')} /></span>{changed && <Button type="submit" look="primary">Save</Button>}</form>
}

function Access() {
  const { d } = useSession()
  const roles = Object.entries(d.roles!) as [Role, string][], [role, setRole] = useState<Role>('cook')
  const rows = d.matrix!
  return (
    <>
      <Choice label="Role" options={roles.map(([id, name]) => ({ id, name }))} value={role} onChange={v => setRole(v as Role)} />
      {[{ title: 'Can', on: true }, { title: 'Can’t', on: false }].map(g => { const xs = rows.filter(x => x.roles.includes(role) === g.on); return xs.length > 0 && <Section key={g.title} title={g.title}><Panel>{xs.map(x => <div key={x.what} className={cn('flex min-h-12 items-center gap-3 border-t border-line px-4 py-2 first:border-0', !g.on && 'text-ink-2')}>{g.on && <CheckIcon weight="bold" className="size-4 shrink-0 text-brand-ink" />}{x.what}</div>)}</Panel></Section> })}
    </>
  )
}

function Invite({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { s, d } = useSession()
  const a = useAction()
  const [name, setName] = useState(''), [role, setRole] = useState<Role>('cook'), [outlet, setOutlet] = useState(d.me.outlet ?? d.outlets[0].id), [lang, setLang] = useState<Lang>('hi-IN')
  const [made, setMade] = useState<{ link: string; name: string; qr: string } | null>(null)
  const close = () => { onClose(); a.clear(); setTimeout(() => { setMade(null); setName('') }, 300) }
  const field = 'grid gap-2 text-sm font-semibold'
  if (made) return (
    <Sheet open={open} onClose={close} title={`Invite ${made.name}`} note="Scan this on their phone. It works once, for 24 hours."
      footer={<Button size="lg" look="primary" onClick={() => navigator.clipboard.writeText(made.link).then(() => notify('Link copied'), () => notify('Could not copy the link'))}><CopyIcon weight="bold" className="size-5" />Copy link</Button>}>
      <img src={made.qr} alt={`QR code to invite ${made.name}`} className="mx-auto my-2 w-56 rounded-2xl bg-white p-2" />
    </Sheet>
  )
  return (
    <Sheet open={open} onClose={close} title="Add a person"
      footer={<><Problem>{a.error}</Problem><Button size="lg" look="primary" disabled={!name.trim()} busy={!!a.busy} onClick={() => a.run('add', async () => setMade(await s.post('team', { name, role, outlet, lang })))}>Create invite</Button></>}>
      <div className="grid gap-5 pt-1">
        <label className={field}>Name<input value={name} onChange={e => setName(e.target.value)} maxLength={40} autoComplete="off" className={cn(inputClass, 'font-normal')} /></label>
        <div className={field}>Role<Choice columns label="Role" options={d.may_add!.map(id => ({ id, name: d.roles![id] }))} value={role} onChange={v => setRole(v as Role)} /></div>
        {d.outlets.length > 1 && role !== 'owner' && <div className={field}>Outlet<Choice label="Outlet" options={d.outlets} value={outlet} onChange={setOutlet} /></div>}
        <div className={field}>Language<Choice columns label="Language" options={Object.entries(d.langs).map(([id, name]) => ({ id, name }))} value={lang} onChange={v => setLang(v as Lang)} /></div>
      </div>
    </Sheet>
  )
}
