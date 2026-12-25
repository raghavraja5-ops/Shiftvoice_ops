import { CaretRightIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { Link } from 'wouter'
import { useAction } from '@/lib/live'
import { demo } from '@/lib/session'
import type { DemoPerson } from '@/lib/types'
import { Button, Panel, Problem, Section } from '@/ui/base'
import { Mark } from './shell'

const DOES: Record<string, string> = { cook: 'Says what finished', counter: 'Swiggy, Zomato and delivery orders', waiter: 'Tables and guests', manager: 'Orders at risk and suppliers', owner: 'Sales kept and lost' }
const row = 'press-row flex min-h-16 w-full items-center gap-3 border-t border-line px-4 py-2 text-left first:border-0 hover:bg-fill'

export function StartPage({ enter, note }: { enter: (p: DemoPerson) => void; note: string | null }) {
  const [d, setD] = useState(demo.get), a = useAction()
  if (!d) return (
    <main className="pt-safe pb-safe mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-10 px-5">
      <div className="grid gap-5"><Mark className="size-12" /><div className="grid gap-3"><h1 className="text-3xl font-semibold">Keep the order when a dish runs out</h1><p className="text-lg text-ink-2">The cook says it once. Waiters, delivery and the customer know in seconds, and the owner sees what it cost.</p></div></div>
      <div className="grid gap-2.5"><Problem>{note ?? a.error}</Problem>
        <Button look="primary" size="lg" busy={!!a.busy} onClick={() => a.run('demo', async () => setD(await demo.start()))}>Open the sample restaurant</Button>
        <Button size="lg" render={<Link href="/demo" />} nativeButton={false}>See three phones together</Button></div>
    </main>
  )
  const outlets = [...new Set(d.people.map(p => p.outlet))]
  return (
    <main className="mx-auto grid max-w-md gap-7 px-4 pt-[calc(2rem+env(safe-area-inset-top))] pb-[calc(2rem+env(safe-area-inset-bottom))]">
      <div className="flex items-center gap-3 px-1"><Mark className="size-9" /><div><h1 className="text-xl font-semibold">Who’s using this phone?</h1><p className="text-sm text-ink-2">Sample restaurant</p></div></div>
      <Problem>{note ?? a.error}</Problem>
      <Section title="Customer"><Panel>
        <Link href={`/menu/${d.public}`} className={row}><span className="min-w-0 flex-1"><span className="block font-medium">Online menu</span><span className="block text-sm text-ink-2">Order something new</span></span><CaretRightIcon weight="bold" className="size-4 text-ink-3" /></Link>
        <Link href={`/order/${d.order}`} className={row}><span className="min-w-0 flex-1"><span className="block font-medium">Sana</span><span className="block text-sm text-ink-2">Has ordered at table R4</span></span><CaretRightIcon weight="bold" className="size-4 text-ink-3" /></Link>
      </Panel></Section>
      {outlets.map(o => <Section key={o} title={o}><Panel>{d.people.filter(p => p.outlet === o).map(p => <button key={p.key} type="button" onClick={() => enter(p)} className={row}><span className="min-w-0 flex-1"><span className="block font-medium">{p.name}, {p.role_name.toLowerCase()}</span><span className="block text-sm text-ink-2">{DOES[p.role]}</span></span><CaretRightIcon weight="bold" className="size-4 text-ink-3" /></button>)}</Panel></Section>)}
      <div className="grid gap-2"><Button render={<Link href="/demo" />} nativeButton={false}>See three phones together</Button><Button look="plain" busy={!!a.busy} onClick={() => a.run('demo', async () => setD(await demo.start()))}>Start with a fresh restaurant</Button></div>
    </main>
  )
}
