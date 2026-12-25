import { CheckIcon, PhoneIcon, PhoneSlashIcon, XIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { clock, cn, mmss, plural, rupees } from '@/lib/format'
import { useAction, useNow } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Asked, Cover, Line, Person } from '@/lib/types'
import { Button, Panel, Problem, Row, Rupees, Sheet, Tag, tint, type Tone } from '@/ui/base'

const STATE: Record<Asked['state'], [string, Tone]> = { waiting: ['Next', 'quiet'], ringing: ['Ringing', 'wait'], talking: ['On the call', 'wait'], yes: ['Said yes', 'good'], no: ['Said no', 'quiet'], no_answer: ['No answer', 'quiet'], later: ['Call later', 'wait'], skipped: ['Can’t be asked', 'quiet'] }

export function Transcript({ lines, className }: { lines: Line[]; className?: string }) {
  return (
    <div className={cn('grid gap-4', className)}>{lines.map((l, i) => (
      <div key={i} className={cn('enter max-w-[90%]', l.who === 'them' && 'justify-self-end text-right')}>
        <p className={cn('inline-block rounded-2xl px-4 py-3 text-left', l.who === 'bot' ? 'bg-well' : 'bg-ink text-canvas')} lang={l.lang}><span className="sr-only">{l.who === 'bot' ? 'Caller: ' : 'Them: '}</span>{l.text}</p>
        {l.en && <p className="mt-1 px-1 text-sm text-ink-2">{l.en}</p>}
      </div>))}
    </div>
  )
}

export const dealText = (c: Cover) => !c.deal ? '' : c.deal.kind === 'extra' ? `${rupees(c.deal.rupees)} extra` : `${c.deal.label} off`

/** An empty shift being filled: who's been asked, what they said, and the call as it happens. */
export function CoverCard({ c }: { c: Cover }) {
  const now = useNow(c.state === 'calling'), [open, setOpen] = useState<'raise' | 'assign' | null>(null)
  const { s } = useLead(), a = useAction(), box = useRef<HTMLDivElement>(null)
  const lines = c.call?.log ?? [], fresh = c.state === 'manager' && c.people.length > 0 && c.people.every(p => p.state === 'waiting' || p.state === 'skipped') && c.people.some(p => p.state === 'waiting')
  const left = c.people.some(p => p.state !== 'skipped' && !p.firm)
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight, behavior: 'smooth' }) }, [lines.length])
  return (
    <Panel>
      <div className={cn('flex flex-wrap items-start justify-between gap-x-4 gap-y-3 p-5', tint(c.shift.station))}>
        <div className="min-w-0"><h3 className="text-xl">{c.shift.name}, {c.shift.label}</h3><p>{c.shift.time}{c.shift.was && `. ${c.shift.was} can’t come.`}</p></div>
        <Tag tone="ink" className="min-w-22 justify-center">{fresh ? 'Not called yet' : c.state === 'manager' ? 'Nobody agreed' : c.asleep ? 'Calls start at 7 am' : `Calling ${mmss(now - c.at)}`}</Tag>
      </div>
      <div>{c.people.map(p => { const [t, tone]: [string, Tone] = p.state === 'no_answer' && c.state === 'calling' && (p.tries ?? 0) < 2 ? ['Trying again soon', 'wait'] : fresh && p.state === 'waiting' ? ['Can be asked', 'quiet'] : STATE[p.state]; return (
        <Row key={p.id} title={p.name} sub={(p.said || p.why) && <span className="block truncate">{p.said || p.why}</span>} lead={p.state === 'yes' ? <CheckIcon weight="bold" className="size-5" /> : p.state === 'no' ? <XIcon weight="bold" className="size-5 text-ink-2" /> : p.state === 'no_answer' || p.state === 'skipped' ? <PhoneSlashIcon className="size-5 text-ink-2" /> : <PhoneIcon weight={p.state === 'waiting' ? 'regular' : 'fill'} className={cn('size-5', p.state === 'waiting' && 'text-ink-2')} />}><Tag tone={tone}>{t}</Tag></Row>) })}
        {!c.people.length && <p className="p-5 text-ink-2">Nobody else knows this station.</p>}
      </div>
      {lines.length > 0 && <div ref={box} className="max-h-72 overflow-y-auto border-t border-line p-5"><Transcript lines={lines} /></div>}
      {c.state === 'manager' && <div className="grid gap-2 border-t border-line p-5 sm:flex">
        {fresh ? <Button look="primary" busy={a.busy === 'call'} onClick={() => a.run('call', () => s.act('cover', { id: c.shift.id }))}>Call for cover</Button> : left && <Button look="primary" onClick={() => setOpen('raise')}>Offer more</Button>}<Button look={fresh || left ? 'soft' : 'primary'} onClick={() => setOpen('assign')}>Pick someone</Button>
        <Button look="plain" busy={a.busy === 'short'} onClick={() => a.run('short', () => s.act('decide', { id: c.id, how: 'short' }))}>Run short</Button><Problem className="self-center">{a.error}</Problem></div>}
      <Raise open={open === 'raise'} onClose={() => setOpen(null)} c={c} /><Assign open={open === 'assign'} onClose={() => setOpen(null)} shift={c.shift} />
    </Panel>
  )
}

function Raise({ open, onClose, c }: { open: boolean; onClose: () => void; c: Cover }) {
  const { s } = useLead(), a = useAction(), [v, setV] = useState(String(c.cap + 300))
  return <Sheet open={open} onClose={onClose} title="Offer more" note={`The limit is ${rupees(c.cap)}. This applies to this shift only. ${c.people.filter(p => p.state !== 'skipped' && !p.firm).map(p => p.name).join(' and ')} will be called again.`}
    footer={<><Problem>{a.error}</Problem><Button look="primary" busy={!!a.busy} disabled={!v} onClick={async () => { if (await a.run('r', () => s.act('decide', { id: c.id, how: 'raise', rupees: v }))) onClose() }}>Call again</Button></>}>
    <Rupees label="Most extra pay for this shift" value={v} onChange={setV} /></Sheet>
}

/** The manager chooses one person. They're phoned and asked, unless they've already said yes face to face. */
export function Assign({ open, onClose, shift }: { open: boolean; onClose: () => void; shift: Cover['shift'] }) {
  const { s, d } = useLead(), a = useAction(), [who, setWho] = useState<Person | null>(null), [pay, setPay] = useState('')
  useEffect(() => { if (open) { setWho(null); a.clear() } }, [open]) // eslint-disable-line
  const busy = new Set(d.shifts.filter(x => x.day === shift.day && x.person && ['planned', 'confirmed', 'in', 'done'].includes(x.state)).map(x => x.person))
  const team = d.people.filter(p => p.role === 'staff' && p.outlet === shift.outlet).sort((x, y) => Number(busy.has(x.id)) - Number(busy.has(y.id)) || Number(y.skills.includes(shift.station)) - Number(x.skills.includes(shift.station)))
  const least = (p: Person) => 2 * Math.round((d.pay.find(x => x.id === p.id)?.monthly ?? 0) / 30)
  const go = async (agreed: boolean) => { if (await a.run(agreed ? 'yes' : 'call', () => s.act('assign', { id: shift.id, person: who!.id, rupees: pay, agreed }))) onClose() }
  return <Sheet open={open} onClose={onClose} title={who ? who.name : 'Pick someone'} note={`${shift.name}, ${shift.label}, ${shift.time}`}
    footer={who && <><Problem>{a.error}</Problem><Button look="primary" busy={a.busy === 'call'} disabled={!pay} onClick={() => void go(false)}>Call {who.name}</Button><Button busy={a.busy === 'yes'} disabled={!pay} onClick={() => void go(true)}>They already agreed</Button><Button look="plain" onClick={() => { a.clear(); setWho(null) }}>Pick someone else</Button></>}>
    {who ? <div className="grid gap-3"><Rupees label="Extra pay for this shift" value={pay} onChange={setPay} /><p className="text-sm text-ink-2">Double a normal day is {rupees(least(who))}.</p></div> :
      <Panel>{team.map(p => <Row key={p.id} title={p.name} sub={busy.has(p.id) ? 'Already working' : p.skills.includes(shift.station) ? 'Knows this station' : p.skills.map(k => d.stations[k].name).join(', ')} disabled={busy.has(p.id)} onClick={() => { a.clear(); setPay(String(least(p))); setWho(p) }} />)}</Panel>}
  </Sheet>
}

export const CoveredRow = ({ c, onOpen }: { c: Cover; onOpen?: () => void }) => (
  <Row onClick={onOpen} title={`${c.by} took ${c.shift.name.toLowerCase()}, ${c.shift.label}`}
    sub={<>{c.shift.was && `For ${c.shift.was}. `}Filled in {plural(Math.max(1, Math.round((c.done_at! - c.at) / 60)), 'minute')}, {clock(c.done_at!)}<span className="mt-1 block font-medium text-ink sm:hidden">{dealText(c)}</span></>}>
    <span className="shrink-0 text-sm font-medium max-sm:hidden">{dealText(c)}</span></Row>
)
