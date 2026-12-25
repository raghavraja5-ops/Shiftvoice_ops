import { CaretRightIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { Link } from 'wouter'
import { useAction } from '@/lib/live'
import { demo } from '@/lib/session'
import type { DemoPerson } from '@/lib/types'
import { Avatar, Button, Mark, Panel, Problem, Section } from '@/ui/base'

export function StartPage({ enter, note }: { enter: (p: DemoPerson) => void; note: string | null }) {
  const [d, setD] = useState(demo.get), a = useAction(), start = () => a.run('demo', async () => setD(await demo.start()))
  if (!d) return (
    <main className="relative mx-auto grid min-h-dvh max-w-md content-center gap-10 px-6"><div aria-hidden className="glow absolute inset-x-0 top-0 h-1/2" />
      <div className="relative grid gap-6"><Mark className="size-14" /><h1 className="text-[2.75rem] leading-[1.08]">Every shift covered, every rupee remembered</h1><p className="text-lg text-ink-2">When someone can’t come, ShiftVoice calls the team, agrees the terms and updates the roster.</p></div>
      <div className="relative grid gap-3"><Problem>{note ?? a.error}</Problem><Button look="primary" size="lg" busy={!!a.busy} onClick={start}>Open the sample restaurant</Button><Button look="outline" size="lg" render={<Link href="/demo" />} nativeButton={false}>Manager and phone side by side</Button></div>
    </main>
  )
  const groups: [string, DemoPerson[]][] = [['Owner and managers', d.people.filter(p => p.role !== 'staff').reverse()], ...[...new Set(d.people.filter(p => p.role === 'staff').map(p => p.outlet))].map(o => [`${o} team`, d.people.filter(p => p.role === 'staff' && p.outlet === o)] as [string, DemoPerson[]])]
  return (
    <main className="mx-auto grid max-w-md gap-7 px-4 pt-[calc(2rem+env(safe-area-inset-top))] pb-[calc(2rem+env(safe-area-inset-bottom))]">
      <div className="flex items-center gap-4 px-1"><Mark className="size-11" /><h1 className="text-2xl">Who are you today?</h1></div>
      <Problem>{note ?? a.error}</Problem>
      {groups.map(([t, ps]) => <Section key={t} title={t}><Panel>{ps.map(p => <button key={p.key} type="button" onClick={() => enter(p)} className="press-row flex min-h-16 w-full items-center gap-3.5 border-t border-line px-5 py-2.5 text-left first:border-0"><Avatar name={p.name} /><span className="min-w-0 flex-1"><span className="block font-medium">{p.name}</span><span className="block text-sm text-ink-2">{p.role === 'staff' ? p.lang : `${p.role_name}, ${p.outlet}`}</span></span><CaretRightIcon weight="bold" className="size-4 text-ink-2" /></button>)}</Panel></Section>)}
      <div className="grid gap-2"><Button look="outline" render={<Link href="/demo" />} nativeButton={false}>Manager and phone side by side</Button><Button look="plain" busy={!!a.busy} onClick={start}>Start again with a fresh restaurant</Button></div>
    </main>
  )
}
