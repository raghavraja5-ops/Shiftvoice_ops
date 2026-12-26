import { useState } from 'react'
import { dayText, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import { WORDS } from '@/lib/words'
import { Button, Facts, notify, Panel, Problem, Row, Rupees, Sheet, Tag } from '@/ui/base'

/** What they've earned this month, what it's made of, and asking for an advance. */
export function CrewPayPage() {
  const { s, d } = useCrew(), lang = d.me.lang, w = WORDS[lang], a = useAction(), [adv, setAdv] = useState(false), [amount, setAmount] = useState(''), h = d.hisaab
  const waiting = h.entries.some(e => e.kind === 'advance' && e.state === 'pending')
  const day = (x: string) => x === d.today ? w.today : x === d.tomorrow ? w.tomorrow : dayText(x, { weekday: 'long', day: 'numeric', month: 'short' }, lang)
  const send = async () => { if (await a.run('adv', () => s.act('ask_advance', { rupees: amount }))) { setAdv(false); setAmount(''); notify(w.sent) } }
  return <>
    <Panel><div className="grid gap-5 p-5"><div><p className="figure text-4xl">{rupees(h.total)}</p><p className="mt-1 text-sm text-ink-2">{w.due}</p></div><Facts rows={[[w.regular, rupees(h.base)], [w.extra, rupees(h.extra)], [w.advance, rupees(-h.advance)], [w.days, h.worked]]} />
      {!waiting && <Button onClick={() => { a.clear(); setAdv(true) }}>{w.askAdvance}</Button>}</div>
      {h.entries.map(e => <Row key={e.id} className="first:border-t" title={e.kind === 'advance' ? w.advance : e.kind === 'day_off' ? w.dayoff : w.covering} sub={day(e.day)}>{e.state === 'pending' ? <Tag tone="wait">{rupees(e.amount)}, {w.waiting}</Tag> : e.state === 'refused' ? <Tag>{w.refused}</Tag> : <span className="font-medium">{e.kind === 'day_off' ? w.off : rupees(e.kind === 'advance' ? -e.amount : e.amount)}</span>}</Row>)}
    </Panel>
    <Sheet open={adv} onClose={() => setAdv(false)} title={w.askAdvance} footer={<><Problem>{a.error}</Problem><Button look="primary" busy={a.busy === 'adv'} disabled={!amount} onClick={() => void send()}>{w.send}</Button></>}><Rupees label={w.amount} value={amount} onChange={setAmount} /></Sheet>
  </>
}
