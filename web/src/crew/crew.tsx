import { CheckIcon } from '@phosphor-icons/react'
import { useState, type ReactNode } from 'react'
import { useTalk } from '@/call/screen'
import { addDays, cn, dayText, hours, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import type { Shift } from '@/lib/types'
import { stationName, WORDS } from '@/lib/words'
import { AccountMenu, Offline } from '@/lead/shell'
import { Alerts } from '@/ui/alerts'
import { Button, Confirm, Facts, Mark, notify, Panel, Problem, Row, Rupees, Section, Sheet, Tag, tint, Voice } from '@/ui/base'

/** One shift, as a flat block in its station's colour. */
const Block = ({ shift, over, title, under, tag, big, children }: { shift: { station: string }; over: string; title: string; under: string; tag?: string; big?: boolean; children: ReactNode }) => (
  <section className={cn('grid gap-5 rounded-2xl p-5', tint(shift.station))}>
    <div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-sm">{over}</p><h2 className={big ? 'text-3xl' : 'text-2xl'}>{title}</h2><p className={big ? 'text-xl' : undefined}>{under}</p></div>{tag && <Tag tone="ink"><CheckIcon weight="bold" className="size-3.5" />{tag}</Tag>}</div>
    <div className="grid gap-2 empty:hidden">{children}</div>
  </section>
)

export function CrewPage({ leave }: { leave: () => void }) {
  const { s, d } = useCrew(), lang = d.me.lang, w = WORDS[lang], talk = useTalk(), a = useAction()
  const [ask, setAsk] = useState<Shift | null>(null), [adv, setAdv] = useState(false), [amount, setAmount] = useState('')
  const on = d.shifts.filter(x => ['planned', 'confirmed', 'in'].includes(x.state)), h = d.hisaab
  // Tomorrow's shift comes first until they've said they're coming.
  const unsure = on.find(x => x.day === d.tomorrow && x.state === 'planned'), cards = unsure ? [unsure, ...on.filter(x => x.day === d.today)] : on.slice(0, 1)
  const mins = Math.floor((d.now + 19800) % 86400 / 60), soon = (x: Shift) => mins >= x.start - 90
  const name = (x: Shift) => stationName(lang, x.station, x.name)
  const day = (x: string) => x === d.today ? w.today : x === d.tomorrow ? w.tomorrow : dayText(x, { weekday: 'long', day: 'numeric', month: 'short' }, lang)
  const week = Array.from({ length: 7 }, (_, i) => addDays(d.today, i + 1))
  const gone = d.shifts.filter(x => x.state === 'absent' && x.back !== undefined && x.day <= d.tomorrow && !on.some(y => y.day === x.day))
  const waiting = h.entries.some(e => e.kind === 'advance' && e.state === 'pending')
  const cannot = async () => { if (await a.run('no', () => s.act('cannot', { id: ask!.id }))) setAsk(null) }
  const advance = async () => { if (await a.run('adv', () => s.act('ask_advance', { rupees: amount }))) { setAdv(false); setAmount(''); notify(w.sent) } }
  return (
    <div lang={lang.slice(0, 2)} className="mx-auto min-h-dvh max-w-lg">
      <header className="pt-safe sticky top-0 z-20 border-b border-line bg-canvas"><div className="flex h-16 items-center justify-between gap-4 px-4"><span className="flex min-w-0 items-center gap-3 font-medium"><Mark /><span className="truncate">{d.me.name}</span></span><AccountMenu leave={leave} label={w.lang} out={w.switch} /></div><Offline /></header>
      <main className="grid grid-cols-[minmax(0,1fr)] gap-10 px-4 pt-6 pb-[calc(8rem+var(--bottom))]">
        <div className="grid gap-3 empty:hidden">
          <Alerts lang={lang} />
          {d.missed.map(m => <Block key={m.id} shift={m.shift} over={w.missed} title={name(m.shift)} under={`${day(m.shift.day)}, ${hours(m.shift)}`}><Button look="primary" busy={a.busy === m.id} onClick={() => a.run(m.id, () => s.act('call_back', { id: m.id }))}>{w.callBack}</Button></Block>)}
          {gone.map(x => <Panel key={x.id} className="grid gap-4 p-5"><div><p className="text-sm text-ink-2">{day(x.day)}, {name(x)}</p><h2 className="text-xl">{x.back ? w.cantSaid : w.taken}</h2></div>{x.back && <Button busy={a.busy === x.id} onClick={() => a.run(x.id, () => s.act('come_back', { id: x.id }))}>{w.canNow}</Button>}</Panel>)}
          {cards.length ? cards.map((x, i) => <Block key={x.id} shift={x} over={day(x.day)} title={name(x)} under={hours(x)} big
            tag={x.state === 'in' ? w.working : x.state === 'confirmed' && x.day !== d.today ? w.said : undefined}>
            {x.state !== 'in' && <>{x.day === d.today ? soon(x) && <Button look="primary" busy={a.busy === 'in'} onClick={() => a.run('in', () => s.act('check_in', { id: x.id }))}>{w.checkin}</Button>
              : x.state === 'planned' && <Button look="primary" busy={a.busy === 'yes'} onClick={() => a.run('yes', () => s.act('confirm', { id: x.id }))}>{w.coming}</Button>}<Button look="white" onClick={() => setAsk(x)}>{w.cant}</Button></>}
            <Problem>{!i && !ask && !adv && a.error}</Problem></Block>) : <Panel><p className="p-5">{w.none}</p></Panel>}
        </div>

        <Section title={w.kitchen}><Button className="w-full" onClick={() => talk('kitchen')} icon={<Voice className="-ml-2 size-7" />}>{w.finished}</Button></Section>

        <Section title={w.hisaab}><Panel>
          <div className="grid gap-5 p-5"><div><p className="figure text-4xl">{rupees(h.total)}</p><p className="mt-1 text-sm text-ink-2">{w.due}</p></div><Facts rows={[[w.regular, rupees(h.base)], [w.extra, rupees(h.extra)], [w.advance, rupees(-h.advance)], [w.days, h.worked]]} />
            {!waiting && <Button onClick={() => { a.clear(); setAdv(true) }}>{w.askAdvance}</Button>}</div>
          {h.entries.map(e => <Row key={e.id} className="first:border-t" title={e.kind === 'advance' ? w.advance : e.kind === 'day_off' ? w.dayoff : w.covering} sub={day(e.day)}>{e.state === 'pending' ? <Tag tone="wait">{rupees(e.amount)}, {w.waiting}</Tag> : e.state === 'refused' ? <Tag>{w.refused}</Tag> : <span className="font-medium">{e.kind === 'day_off' ? w.off : rupees(e.kind === 'advance' ? -e.amount : e.amount)}</span>}</Row>)}
        </Panel></Section>

        <Section title={w.week}><Panel>{week.map(x => { const y = d.shifts.find(z => z.day === x && ['planned', 'confirmed', 'in'].includes(z.state)); return <Row key={x} title={<span className={cn(!y && 'font-normal text-ink-2')}>{day(x)}</span>} sub={y && hours(y)}>{y ? <span className={cn('rounded-lg px-3 py-1 text-sm font-medium', tint(y.station))}>{name(y)}</span> : <span className="text-sm text-ink-2">{w.off}</span>}</Row> })}</Panel></Section>
        {d.notes.length > 0 && <Section title={w.messages}><Panel>{d.notes.map(n => <div key={n.id} className="grid gap-1 border-t border-line px-5 py-4 first:border-t-0"><p className="text-ink-2">{n.text}</p><p className="font-medium">{n.reply ? `${n.replied_by}: ${n.reply}` : w.noReply}</p></div>)}</Panel></Section>}
      </main>
      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-canvas pb-safe"><div className="mx-auto max-w-lg px-4 pt-3"><Button look="primary" size="call" className="w-full" onClick={() => talk()} icon={<Voice className="-ml-2" />}>{w.talk}</Button></div></div>
      <Confirm open={!!ask} onClose={() => { setAsk(null); a.clear() }} title={ask ? `${w.sure}: ${day(ask.day)}` : w.sure} note={w.sureNote} yes={w.yesCant} no={w.back} busy={a.busy === 'no'} error={a.error} onYes={() => void cannot()} />
      <Sheet open={adv} onClose={() => setAdv(false)} title={w.askAdvance} footer={<><Problem>{a.error}</Problem><Button look="primary" busy={a.busy === 'adv'} disabled={!amount} onClick={() => void advance()}>{w.send}</Button></>}><Rupees label={w.amount} value={amount} onChange={setAmount} /></Sheet>
    </div>
  )
}
