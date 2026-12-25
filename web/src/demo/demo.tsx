import { ArrowClockwiseIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { cn } from '@/lib/format'
import { useAction } from '@/lib/live'
import { demo } from '@/lib/session'
import { Button, Choice, Problem } from '@/ui/base'
import { Mark } from '@/staff/shell'

const PHONES = [
  { id: 'customer', name: 'Customer', does: 'Order Mutton Biryani, then choose again when it finishes' },
  { id: 'cook', name: 'Cook', does: 'Hold the button and say “Mutton khatam”' },
  { id: 'owner', name: 'Owner', does: 'Watch the sales kept go up' },
]
/** Three live phones side by side. On a small screen, one at a time. */
export function DemoPage() {
  const [d, setD] = useState(demo.get), [at, setAt] = useState('customer')
  const a = useAction()
  const start = () => a.run('new', async () => { setD(null); setD(await demo.start()) })
  useEffect(() => { if (!d) void start() }, []) // eslint-disable-line
  const src: Record<string, string> = d ? { customer: `/menu/${d.public}`, cook: '/?as=cook', owner: '/?as=owner' } : {}
  return (
    <div className="flex h-dvh flex-col">
      <header className="pt-safe"><div className="flex h-15 items-center justify-between gap-3 px-4 lg:px-8"><a href="/" className="flex h-11 items-center gap-2.5 font-semibold"><Mark className="size-7" />ShiftVoice</a><Button size="sm" busy={!!a.busy} onClick={start}><ArrowClockwiseIcon weight="bold" className="size-4" />Start again</Button></div></header>
      <div className="px-4 pb-3 lg:hidden"><Choice label="Phone" options={PHONES} value={at} onChange={setAt} /></div>
      <Problem className="px-4">{a.error}</Problem>
      <main className="flex min-h-0 flex-1 justify-center gap-8 lg:px-8 lg:pb-8">
        {PHONES.map((p, i) => (
          <section key={p.id} aria-label={p.name} className={cn('min-h-0 flex-1 flex-col lg:flex lg:max-w-[24.5rem]', at === p.id ? 'flex' : 'hidden')}>
            <div className="hidden h-18 shrink-0 gap-2.5 px-2 lg:flex"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-fill-strong text-xs font-semibold tabular-nums">{i + 1}</span><div><h1 className="font-semibold">{p.name}</h1><p className="text-sm text-ink-2">{p.does}</p></div></div>
            <div className="min-h-0 flex-1 lg:rounded-[2.25rem] lg:bg-surface lg:p-2 lg:shadow-float">{d && <iframe key={d.public} src={src[p.id]} title={`${p.name}’s phone`} allow="microphone; autoplay; clipboard-write; web-share" className="size-full lg:rounded-[1.75rem]" />}</div>
          </section>
        ))}
      </main>
    </div>
  )
}
