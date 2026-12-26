import { useState, type ReactNode } from 'react'
import { Link } from 'wouter'
import { useTalk } from '@/call/screen'
import { cn, hour, plural, stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Flow, Reached } from '@/lib/types'
import { Button, Choice, inputClass, notify, PageTitle, Panel, Problem, Section, Select, Tag, Toggled, Voice, type Tone } from '@/ui/base'
import { CallSheet } from './calls'

const TIMES = Array.from({ length: 37 }, (_, i) => 300 + i * 30)
const tone = (p: Reached): Tone => p.state === 'yes' ? 'good' : ['ringing', 'live', 'queued'].includes(p.state) ? 'wait' : 'quiet'

export function WorkflowsPage() {
  const { d } = useLead(), [call, setCall] = useState<string | null>(null), f = d.flows
  return <>
    <PageTitle title="Workflows" />
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-10 xl:grid-cols-[minmax(0,1fr)_22rem] xl:gap-12">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-10 xl:col-start-2 xl:row-start-1"><Tell /></div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-10 xl:col-start-1 xl:row-span-2 xl:row-start-1">
        <Section title="Every day"><Panel>
          {f.regular.map(x => <Regular key={x.id} x={x} open={setCall} />)}
          <Check /></Panel></Section>
        <Section title="When something happens" aside={<Button size="sm" look="plain" className="-mr-4" nativeButton={false} render={<Link href="/limits" />}>Limits</Button>}><Panel>
          <Line title="Cover an empty shift" when={f.auto ? 'As soon as someone can’t come' : 'When you press Find cover'} about="Calls people who know the station and have had enough rest, one at a time, and agrees the extra pay within the limit." />
          <Line title="Ask someone who’s late" when="5 minutes after their shift starts" about="Asks if they’re on the way. If they aren’t, or nobody picks up, it starts looking for cover." />
        </Panel></Section>
      </div>
      {f.tells.length > 0 && <div className="xl:col-start-2 xl:row-start-2"><Section title="Messages sent"><Panel>{f.tells.map(x => <Told key={x.id} x={x} open={setCall} />)}</Panel></Section></div>}
    </div>
    <CallSheet id={call} onClose={() => setCall(null)} />
  </>
}

const Line = ({ title, when, about, children, off }: { title: string; when: ReactNode; about: string; children?: ReactNode; off?: boolean }) => (
  <div className="grid gap-3 border-t border-line px-5 py-5 first:border-t-0"><div><p className={cn('font-medium', off && 'text-ink-2')}>{title}</p><p className="text-sm text-ink-2">{when}</p></div><p className="max-w-[60ch]">{about}</p>{children}</div>
)

function Regular({ x, open }: { x: Flow; open: (call: string) => void }) {
  const { s, d } = useLead(), a = useAction(), can = d.can.includes('flows.change')
  const set = (body: object) => void a.run('set', () => s.act('flow', { id: x.id, ...body }))
  const run = () => a.run('run', async () => { const r = await s.act('run_flow', { id: x.id }); notify(`Calling ${r.names?.join(' and ')}`) })
  const last = x.last.flatMap(l => l.people.map(p => ({ ...p, at: l.at, outlet: l.outlet })))
  return <Line title={x.name} off={!x.on} when={!x.on ? 'Off' : can ? `Every day, to ${x.to}` : `Every day at ${x.time}, to ${x.to}`} about={x.about}>
    {last.map(p => <button key={p.call} type="button" disabled={p.state !== 'yes'} onClick={() => open(p.call)} className="press-row -mx-2 flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 rounded-xl px-2 py-2 text-left text-sm"><span className="font-medium">{p.name}{p.outlet && last.length > 1 && `, ${p.outlet}`}</span><span className="text-ink-2">{stamp(p.at)}</span><Tag tone={tone(p)} className="ml-auto">{p.text}</Tag></button>)}
    <div className="flex flex-wrap items-center gap-2">{x.run && <Button size="sm" busy={a.busy === 'run'} onClick={() => void run()}>Call now</Button>}
      {can && <><label className="ml-auto"><span className="sr-only">Time of the {x.name.toLowerCase()}</span><Select className="w-32 [&_select]:h-10 [&_select]:text-sm" value={x.at} disabled={!x.on} onChange={e => set({ at: Number(e.target.value) })}>{[...new Set([...TIMES, x.at])].sort((m, n) => m - n).map(m => <option key={m} value={m}>{hour(m)}</option>)}</Select></label><Toggled label={x.name} checked={x.on} onChange={e => set({ on: e.target.checked })} /></>}</div>
    <Problem>{a.error}</Problem>
  </Line>
}

function Check() {
  const { s, d } = useLead(), a = useAction(), t = d.days[d.tomorrow], left = t.covered - t.confirmed
  const go = () => a.run('c', async () => { const r = await s.act('check_team'); notify(r.n ? `Calling ${plural(r.n, 'person', 'people')}` : 'Everyone has confirmed') })
  return <Line title="Check tomorrow’s team" when={`Every day at ${d.flows.check.time}, to everyone who hasn’t confirmed`} about="Asks each person if they’re coming tomorrow. Anyone who can’t is replaced the same evening.">
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2"><Button size="sm" busy={!!a.busy} disabled={!left} onClick={() => void go()}>Call now</Button><span className="text-sm text-ink-2">{left ? `${left} not confirmed yet` : 'Everyone has confirmed'}</span></div><Problem>{a.error}</Problem></Line>
}

/** One message, said to everyone by phone in their own language. */
function Tell() {
  const { s, d } = useLead(), a = useAction(), talk = useTalk(), [text, setText] = useState(''), [to, setTo] = useState(d.outlet)
  const outs = d.me.role === 'owner' && d.outlets.length > 1, n = to === 'all' ? Object.values(d.flows.size).reduce((x, y) => x + y, 0) : d.flows.size[to] ?? Object.values(d.flows.size)[0]
  const send = () => a.run('t', async () => { const r = await s.act('tell', { text, to }); setText(''); notify(`Calling ${plural(r.n ?? 0, 'person', 'people')}`) })
  return <Section title="Tell the team"><Panel><form className="grid gap-4 p-5" onSubmit={e => { e.preventDefault(); void send() }}>
    <p className="text-sm text-ink-2">Everyone gets a call with your message in their own language, and it shows in their app.</p>
    {outs && <Choice label="Who to tell" value={to} onChange={setTo} options={[{ id: 'all', name: 'Everyone' }, ...d.outlets]} className="[&>button]:px-2" />}
    <textarea className={cn(inputClass, 'h-28 resize-none py-3')} value={text} onChange={e => setText(e.target.value)} maxLength={300} aria-label="Message" placeholder="Big order tomorrow. Please come at 9 instead of 10." />
    <Problem>{a.error}</Problem>
    <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2"><Button type="submit" look="primary" busy={!!a.busy} disabled={text.trim().length < 4 || !n}>Call {plural(n, 'person', 'people')}</Button><Button onClick={() => talk('tell')} icon={<Voice className="-ml-2 size-7" />}>Say it</Button></div>
  </form></Panel></Section>
}

function Told({ x, open }: { x: { text: string; en: string | null; by: string | null; at: number; outlet: string | null; people: Reached[] }; open: (call: string) => void }) {
  const [all, setAll] = useState(false), yes = x.people.filter(p => p.state === 'yes').length
  return <div className="grid gap-3 border-t border-line px-5 py-4 first:border-t-0"><div><p>{x.text}</p>{x.en && x.en !== x.text && <p className="text-sm text-ink-2">{x.en}</p>}<p className="mt-1 text-sm text-ink-2">{[x.by, x.outlet, stamp(x.at)].filter(Boolean).join(', ')}</p></div>
    <button type="button" aria-expanded={all} onClick={() => setAll(!all)} className="press-row -mx-2 flex min-h-11 items-center justify-between gap-3 rounded-xl px-2 text-left text-sm font-medium"><span>{yes} of {x.people.length} got it</span><span className="text-ink-2">{all ? 'Hide' : 'Show'}</span></button>
    {all && <ul className="grid gap-1">{x.people.map(p => <li key={p.id}><button type="button" disabled={p.said === 'Read it' || p.state !== 'yes'} onClick={() => open(p.call)} className="press-row -mx-2 flex min-h-11 w-[calc(100%+1rem)] items-center justify-between gap-3 rounded-xl px-2 text-left text-sm"><span>{p.name}</span><Tag tone={tone(p)}>{p.text}</Tag></button></li>)}</ul>}</div>
}
