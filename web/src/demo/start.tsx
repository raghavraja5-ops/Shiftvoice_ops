import { useState } from 'react'
import { useLocation } from 'wouter'
import { ALONE } from '@/lib/base'
import { useAction } from '@/lib/live'
import { demo, PLACES } from '@/lib/session'
import type { DemoPerson, Place } from '@/lib/types'
import { Avatar, Button, Choice, Mark, Panel, Problem, Row, Section } from '@/ui/base'

const ABOUT: Record<Place, string> = { erode: 'A Tamil mess with two outlets. Everyone speaks Tamil.', dhaba: 'A North Indian dhaba with two outlets. The team speaks Hindi, Tamil, Telugu and Kannada.' }

export function StartPage({ enter, note }: { enter: (p: DemoPerson) => void; note: string | null }) {
  const [place, setPlace] = useState(demo.at), [d, setD] = useState(demo.get), a = useAction(), [, go] = useLocation()
  const pick = (p: Place) => { setPlace(p); demo.open(p); setD(demo.get(p)) }, start = () => a.run('new', async () => setD(await demo.start(place)))
  const staff = d?.people.filter(p => p.role === 'staff') ?? []
  const groups: [string, DemoPerson[]][] = d ? [['Owner and managers', d.people.filter(p => p.role !== 'staff').reverse()], ...[...new Set(staff.map(p => p.outlet))].map((o): [string, DemoPerson[]] => [`${o} team`, staff.filter(p => p.outlet === o)])] : []
  return (
    <main className="mx-auto grid max-w-6xl gap-10 px-4 pt-[calc(1.5rem+var(--top))] pb-[calc(2rem+var(--bottom))] lg:px-10 lg:pt-12">
      <div className="flex items-center justify-between gap-4"><p className="flex items-center gap-3 font-medium"><Mark />ShiftVoice OS</p><span className="flex flex-wrap justify-end gap-2">{!ALONE && <Button size="sm" look="plain" nativeButton={false} render={<a href="/console" />}>Back to Full ShiftVoice OS</Button>}<Button size="sm" onClick={() => go('/intro')}>How it works</Button></span></div>
      <Problem>{note ?? a.error}</Problem>
      <div className="grid max-w-xl gap-6"><h1 className="text-2xl lg:text-3xl">Try a sample restaurant</h1>
        <p className="text-ink-2">ShiftVoice OS runs the same shift desk for sample outlets Erode Mess, Delhi Dhaba, and Spice Courtyard. All three are fictional.</p>
        <div className="grid gap-3"><Choice label="Restaurant" options={PLACES} value={place} onChange={v => pick(v as Place)} /><p className="text-ink-2">{ABOUT[place]}</p></div>
        <p className="text-sm text-ink-2"><a className="underline" href="/console">Open the Spice Courtyard ops board</a></p>
        <div className="grid gap-2 sm:flex"><Button look="primary" onClick={() => go('/demo')}>Open {PLACES.find(x => x.id === place)!.name}</Button>{!d && <Button busy={!!a.busy} onClick={start}>Use it as one person</Button>}</div></div>
      {d && <Section title="Or use it as one person" aside={<Button size="sm" look="plain" busy={!!a.busy} onClick={start}>Start again</Button>}>
        <div className="grid items-start gap-8 lg:grid-cols-3 lg:gap-6">{groups.map(([t, ps]) => <div key={t} className="grid gap-3"><h3 className="text-sm text-ink-2">{t}</h3><Panel>{ps.map(p => <Row key={p.key} onClick={() => enter(p)} lead={<Avatar name={p.name} />} title={p.name} sub={p.role === 'staff' ? `${p.title}, ${p.lang}` : `${p.role_name}, ${p.outlet}`} />)}</Panel></div>)}</div>
      </Section>}
    </main>
  )
}
