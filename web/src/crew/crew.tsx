import { CheckIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTalk } from '@/call/screen'
import { addDays, cn, dayText, hours, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import type { Shift } from '@/lib/types'
import { stationName, WORDS } from '@/lib/words'
import { AccountMenu, Bars, Offline } from '@/lead/shell'
import { Alerts } from '@/ui/alerts'
import { Badge, Button, Confirm, Mark, notify, Panel, Problem, Rupees, Section, Sheet } from '@/ui/base'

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
  return (
    <div lang={lang.slice(0, 2)} className="mx-auto min-h-dvh max-w-lg">
      <header className="pt-safe sticky top-0 z-20 bg-canvas"><div className="flex h-16 items-center justify-between px-4"><span className="flex items-center gap-3 font-medium"><Mark className="size-9" />{d.me.name}</span><AccountMenu leave={leave} label={w.lang} out={w.switch} /></div><Offline /></header>
      <main className="grid grid-cols-[minmax(0,1fr)] gap-8 px-4 pt-2 pb-[calc(8rem+env(safe-area-inset-bottom))]">
        <Alerts lang={lang} />
        {d.missed.map(m => <Panel key={m.id}><div className="grid gap-5 p-6"><div><p className="text-ink-2">{w.missed}</p><h2 className="mt-1 text-2xl">{name(m.shift)}</h2><p className="mt-1">{day(m.shift.day)}, {hours(m.shift)}</p></div><Button look="primary" size="lg" busy={a.busy === m.id} onClick={() => a.run(m.id, () => s.act('call_back', { id: m.id }))}>{w.callBack}</Button></div></Panel>)}
        {gone.map(x => <Panel key={x.id}><div className="grid gap-5 p-6"><div><p className="text-ink-2">{day(x.day)}, {name(x)}</p><h2 className="mt-1 text-xl">{x.back ? w.cantSaid : w.taken}</h2></div>{x.back && <Button look="outline" size="lg" busy={a.busy === x.id} onClick={() => a.run(x.id, () => s.act('come_back', { id: x.id }))}>{w.canNow}</Button>}</div></Panel>)}
        {cards.length ? cards.map((x, i) => <Panel key={x.id} className="relative">{!i && <div aria-hidden className="glow absolute -top-1/3 right-0 h-full w-full" />}
          <div className="relative grid gap-6 p-6"><div className="flex items-start justify-between gap-3"><div><p className="text-ink-2">{day(x.day)}</p><h1 className="mt-1 text-3xl">{name(x)}</h1><p className="mt-1 text-lg">{hours(x)}</p></div>
            {x.state === 'in' ? <Badge tone="good"><CheckIcon weight="bold" className="size-4" />{w.working}</Badge> : x.state === 'confirmed' && x.day !== d.today && <Badge tone="good"><CheckIcon weight="bold" className="size-4" />{w.said}</Badge>}</div>
            {x.state !== 'in' && <div className="grid gap-2">{x.day === d.today ? soon(x) && <Button look="primary" size="lg" busy={a.busy === 'in'} onClick={() => a.run('in', () => s.act('check_in', { id: x.id }))}>{w.checkin}</Button>
              : x.state === 'planned' && <Button look="primary" size="lg" busy={a.busy === 'yes'} onClick={() => a.run('yes', () => s.act('confirm', { id: x.id }))}>{w.coming}</Button>}<Button look="outline" size="lg" onClick={() => setAsk(x)}>{w.cant}</Button></div>}
            <Problem>{!i && !ask && !adv && a.error}</Problem></div></Panel>) : <Panel><p className="p-6 text-lg">{w.none}</p></Panel>}

        <Section title={w.hisaab}><Panel>
          <div className="p-6"><p className="font-serif text-4xl">{rupees(h.total)}</p><p className="mt-1 text-ink-2">{w.due}</p>
            <dl className="mt-5 grid gap-2.5">{[[w.regular, rupees(h.base)], [w.extra, rupees(h.extra)], [w.advance, rupees(-h.advance)], [w.days, String(h.worked)]].map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-ink-2">{k}</dt><dd className="tabular-nums">{v}</dd></div>)}</dl></div>
          {h.entries.map(e => <div key={e.id} className="flex min-h-15 items-center gap-3 border-t border-line px-6 py-3"><div className="flex-1"><p className="font-medium">{e.kind === 'advance' ? w.advance : e.kind === 'day_off' ? w.dayoff : w.covering}</p><p className="text-sm text-ink-2">{day(e.day)}</p></div>{e.state === 'pending' ? <Badge tone="wait">{rupees(e.amount)}, {w.waiting}</Badge> : e.state === 'refused' ? <Badge>{w.refused}</Badge> : e.kind === 'day_off' ? <Badge tone="give">{w.off}</Badge> : <span className="font-medium tabular-nums">{rupees(e.kind === 'advance' ? -e.amount : e.amount)}</span>}</div>)}
          {!waiting && <div className="border-t border-line p-4"><Button className="w-full" onClick={() => { a.clear(); setAdv(true) }}>{w.askAdvance}</Button></div>}
        </Panel></Section>

        <Section title={w.week}><Panel>{week.map(x => { const y = d.shifts.find(z => z.day === x && ['planned', 'confirmed', 'in'].includes(z.state)); return <div key={x} className="flex min-h-15 items-center gap-3 border-t border-line px-6 py-3 first:border-0"><p className={cn('flex-1', !y && 'text-ink-2')}>{day(x)}</p>{y ? <p className="text-right"><span className="block font-medium">{name(y)}</span><span className="block text-sm text-ink-2">{hours(y)}</span></p> : <span className="text-ink-2">{w.off}</span>}</div> })}</Panel></Section>
        {d.notes.length > 0 && <Section title={w.messages}><Panel>{d.notes.map(n => <div key={n.id} className="grid gap-1.5 border-t border-line px-6 py-4 first:border-0"><p className="text-ink-2">{n.text}</p><p className="font-medium">{n.reply ? `${n.replied_by}: ${n.reply}` : w.noReply}</p></div>)}</Panel></Section>}
      </main>
      <div className="fixed inset-x-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-20 mx-auto max-w-md"><button type="button" onClick={talk} className="press flex h-16 w-full items-center justify-center gap-3 rounded-full bg-ink text-lg font-medium text-canvas shadow-float hover:bg-ink-hover"><Bars className="size-6" />{w.talk}</button></div>
      <Confirm open={!!ask} onClose={() => { setAsk(null); a.clear() }} title={ask ? `${w.sure}: ${day(ask.day)}` : w.sure} note={w.sureNote} yes={w.yesCant} no={w.back} busy={a.busy === 'no'} error={a.error} onYes={() => void a.run('no', () => s.act('cannot', { id: ask!.id })).then(ok => ok && setAsk(null))} />
      <Sheet open={adv} onClose={() => setAdv(false)} title={w.askAdvance} footer={<><Problem>{a.error}</Problem><Button look="primary" size="lg" busy={a.busy === 'adv'} disabled={!amount} onClick={() => void a.run('adv', () => s.act('ask_advance', { rupees: amount })).then(ok => { if (ok) { setAdv(false); setAmount(''); notify(w.sent) } })}>{w.send}</Button></>}><Rupees label={w.amount} value={amount} onChange={setAmount} /></Sheet>
    </div>
  )
}
