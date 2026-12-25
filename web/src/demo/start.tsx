import { useState } from 'react'
import { Link } from 'wouter'
import { useAction } from '@/lib/live'
import { demo } from '@/lib/session'
import type { DemoPerson } from '@/lib/types'
import { Avatar, Button, Mark, Panel, Problem, Row, Section, Voice } from '@/ui/base'

export function StartPage({ enter, note }: { enter: (p: DemoPerson) => void; note: string | null }) {
  const [d, setD] = useState(demo.get), a = useAction(), start = () => a.run('demo', async () => setD(await demo.start()))
  if (!d) return (
    <main className="grid min-h-dvh grid-rows-[minmax(12rem,34dvh)_1fr] lg:grid-cols-2 lg:grid-rows-1">
      <div aria-hidden className="grid place-items-center overflow-hidden bg-ink lg:order-2"><Voice className="voice-ring bar-16 size-auto lg:bar-36 [&>i:nth-child(1)]:bg-counter [&>i:nth-child(2)]:bg-kitchen [&>i:nth-child(3)]:bg-service [&>i:nth-child(4)]:bg-cleaning" /></div>
      <div className="flex flex-col justify-between gap-10 px-5 pt-8 pb-[calc(1.25rem+env(safe-area-inset-bottom))] sm:px-10 lg:p-12">
        <p className="text-xl font-medium">ShiftVoice</p>
        <div className="grid max-w-xl gap-8"><div className="grid gap-4"><h1 className="text-3xl lg:text-4xl">Every shift covered, every rupee remembered</h1><p className="max-w-[44ch] text-ink-2 lg:text-xl">When someone can’t come, ShiftVoice calls the team, agrees the terms and updates the roster.</p></div>
          <div className="grid gap-2 sm:flex"><Button look="primary" busy={!!a.busy} onClick={start}>Open the sample restaurant</Button><Button render={<Link href="/demo" />} nativeButton={false}>Manager and phone side by side</Button></div><Problem>{note ?? a.error}</Problem></div>
      </div>
    </main>
  )
  const staff = d.people.filter(p => p.role === 'staff')
  const groups: [string, DemoPerson[]][] = [['Owner and managers', d.people.filter(p => p.role !== 'staff').reverse()], ...[...new Set(staff.map(p => p.outlet))].map((o): [string, DemoPerson[]] => [`${o} team`, staff.filter(p => p.outlet === o)])]
  return (
    <main className="mx-auto grid max-w-6xl gap-10 px-4 pt-[calc(1.5rem+env(safe-area-inset-top))] pb-[calc(2rem+env(safe-area-inset-bottom))] lg:px-10 lg:pt-12">
      <div className="grid gap-6"><Mark /><h1 className="text-3xl">Who are you today?</h1></div>
      <Problem>{note ?? a.error}</Problem>
      <div className="grid items-start gap-10 lg:grid-cols-3 lg:gap-6">{groups.map(([t, ps]) => <Section key={t} title={t}><Panel>{ps.map(p => <Row key={p.key} onClick={() => enter(p)} lead={<Avatar name={p.name} />} title={p.name} sub={p.role === 'staff' ? p.lang : `${p.role_name}, ${p.outlet}`} />)}</Panel></Section>)}</div>
      <div className="grid gap-2 sm:flex"><Button render={<Link href="/demo" />} nativeButton={false}>Manager and phone side by side</Button><Button look="plain" busy={!!a.busy} onClick={start}>Start again with a fresh restaurant</Button></div>
    </main>
  )
}
