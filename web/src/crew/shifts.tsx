import { CheckIcon } from '@phosphor-icons/react'
import { useState, type ReactNode } from 'react'
import { useTalk } from '@/call/screen'
import { addDays, cn, dayText, hours } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import type { Shift } from '@/lib/types'
import { stationName, WORDS } from '@/lib/words'
import { Alerts } from '@/ui/alerts'
import { Button, Confirm, Panel, Problem, Row, Section, Tag, tint, Voice } from '@/ui/base'
import { Brief, News } from './messages'

/** One shift, as a flat block in its station's colour. */
const Block = ({ shift, over, title, under, tag, big, children }: { shift: { station: string }; over: string; title: string; under: string; tag?: string; big?: boolean; children: ReactNode }) => (
  <section className={cn('grid grid-cols-[minmax(0,1fr)] gap-5 rounded-2xl p-5', tint(shift.station))}>
    <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2"><div className="min-w-0"><p className="text-sm">{over}</p><h2 className={big ? 'text-3xl' : 'text-2xl'}>{title}</h2><p className={big ? 'text-xl' : undefined}>{under}</p></div>{tag && <Tag tone="ink"><CheckIcon weight="bold" className="size-3.5" />{tag}</Tag>}</div>
    <div className="grid grid-cols-[minmax(0,1fr)] gap-2 empty:hidden [&>button]:h-auto [&>button]:min-h-12 [&>button]:py-2 [&>button]:whitespace-normal">{children}</div>
  </section>
)

/** The next shift and what they can do about it, then the week. */
export function ShiftsPage() {
  const { s, d } = useCrew(), lang = d.me.lang, w = WORDS[lang], talk = useTalk(), a = useAction(), [ask, setAsk] = useState<Shift | null>(null)
  const on = d.shifts.filter(x => ['planned', 'confirmed', 'in'].includes(x.state))
  // Tomorrow's shift comes first until they've said they're coming.
  const unsure = on.find(x => x.day === d.tomorrow && x.state === 'planned'), cards = unsure ? [unsure, ...on.filter(x => x.day === d.today)] : on.slice(0, 1)
  const mins = Math.floor((d.now + 19800) % 86400 / 60), soon = (x: Shift) => mins >= x.start - 90
  const name = (x: Shift) => stationName(lang, x.station, x.name)
  const day = (x: string) => x === d.today ? w.today : x === d.tomorrow ? w.tomorrow : dayText(x, { weekday: 'long', day: 'numeric', month: 'short' }, lang)
  const week = Array.from({ length: 7 }, (_, i) => addDays(d.today, i + 1))
  const gone = d.shifts.filter(x => x.state === 'absent' && x.back !== undefined && x.day <= d.tomorrow && !on.some(y => y.day === x.day))
  const cannot = async () => { if (await a.run('no', () => s.act('cannot', { id: ask!.id }))) setAsk(null) }
  return (
    <>
        <div className="grid grid-cols-[minmax(0,1fr)] gap-3 empty:hidden">
          <Alerts lang={lang} />
          {d.news.filter(n => !n.seen).map(n => <News key={n.id} n={n} />)}
          {d.missed.map(m => <Block key={m.id} shift={m.shift} over={w.missed} title={name(m.shift)} under={`${day(m.shift.day)}, ${hours(m.shift)}`}><Button look="primary" busy={a.busy === m.id} onClick={() => a.run(m.id, () => s.act('call_back', { id: m.id }))}>{w.callBack}</Button></Block>)}
          {gone.map(x => <Panel key={x.id} className="grid gap-4 p-5"><div><p className="text-sm text-ink-2">{day(x.day)}, {name(x)}</p><h2 className="text-xl">{x.back ? w.cantSaid : w.taken}</h2></div>{x.back && <Button busy={a.busy === x.id} onClick={() => a.run(x.id, () => s.act('come_back', { id: x.id }))}>{w.canNow}</Button>}</Panel>)}
          {cards.length ? cards.map((x, i) => <Block key={x.id} shift={x} over={day(x.day)} title={name(x)} under={hours(x)} big
            tag={x.state === 'in' ? w.working : x.state === 'confirmed' && x.day !== d.today ? w.said : undefined}>
            {x.state !== 'in' && <>{x.day === d.today ? soon(x) && <Button look="primary" busy={a.busy === 'in'} onClick={() => a.run('in', () => s.act('check_in', { id: x.id }))}>{w.checkin}</Button>
              : x.state === 'planned' && <Button look="primary" busy={a.busy === 'yes'} onClick={() => a.run('yes', () => s.act('confirm', { id: x.id }))}>{w.coming}</Button>}<Button look="white" onClick={() => setAsk(x)}>{w.cant}</Button></>}
            <Problem>{!i && !ask && a.error}</Problem></Block>) : <Panel><p className="p-5">{w.none}</p></Panel>}
        </div>

        {d.briefs.some(b => !b.seen) && <Section title={w.learn}><Brief b={d.briefs.find(b => !b.seen)!} /></Section>}

        <Section title={w.kitchen}><Button className="w-full" onClick={() => talk('kitchen')} icon={<Voice className="-ml-2 size-7" />}>{w.finished}</Button></Section>

        <Section title={w.week}><Panel>{week.map(x => { const y = d.shifts.find(z => z.day === x && ['planned', 'confirmed', 'in'].includes(z.state)); return <Row key={x} title={<span className={cn(!y && 'font-normal text-ink-2')}>{day(x)}</span>} sub={y && hours(y)}>{y ? <span className={cn('rounded-lg px-3 py-1 text-sm font-medium', tint(y.station))}>{name(y)}</span> : <span className="text-sm text-ink-2">{w.off}</span>}</Row> })}</Panel></Section>
      <Confirm open={!!ask} onClose={() => { setAsk(null); a.clear() }} title={ask ? `${w.sure}: ${day(ask.day)}` : w.sure} note={w.sureNote} yes={w.yesCant} no={w.back} busy={a.busy === 'no'} error={a.error} onYes={() => void cannot()} />
    </>
  )
}
