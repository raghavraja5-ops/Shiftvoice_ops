import { ArrowClockwiseIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useRinging } from '@/lib/ringing'
import { demo } from '@/lib/session'
import { Button, Choice, inputClass, Mark, Problem } from '@/ui/base'

/** The manager's screen and one staff phone, both live. The phone moves to whoever is being called. */
export function DemoPage() {
  const [d, setD] = useState(demo.get), [who, setWho] = useState('ramesh'), [at, setAt] = useState('desk'), a = useAction(), ringing = useRinging(d), was = useRef<string | null>(null)
  const start = () => a.run('new', async () => { setD(null); setWho('ramesh'); setD(await demo.start()) })
  useEffect(() => { if (!d) void start() }, []) // eslint-disable-line
  useEffect(() => { if (ringing && ringing !== was.current) setWho(ringing); was.current = ringing }, [ringing])
  const staff = d?.people.filter(p => p.role === 'staff') ?? []
  return (
    <div className="flex h-dvh flex-col bg-[#e4e6e9]">
      <header className="pt-safe"><div className="flex h-17 items-center justify-between gap-3 px-4 lg:px-6"><a href="/" className="flex h-11 items-center gap-3 font-medium"><Mark className="size-9" />ShiftVoice</a><Button size="sm" busy={!!a.busy} onClick={start}><ArrowClockwiseIcon weight="bold" className="size-4" />Start again</Button></div></header>
      <div className="px-4 pb-3 lg:hidden"><Choice label="Screen" options={[{ id: 'desk', name: 'Owner' }, { id: 'phone', name: `${staff.find(p => p.key === who)?.name ?? 'Staff'}’s phone` }]} value={at} onChange={setAt} /></div>
      <Problem className="px-6">{a.error}</Problem>
      <main className="flex min-h-0 flex-1 gap-6 lg:px-6 lg:pb-6">
        <section aria-label="Owner’s screen" className={cn('min-h-0 min-w-0 flex-1 lg:block', at === 'desk' ? 'block' : 'hidden')}>{d && <iframe key={d.people[0].token} src="/?as=meera" title="Owner’s screen" allow="microphone; autoplay; clipboard-write" className="size-full overflow-hidden bg-canvas lg:rounded-[2rem] lg:shadow-float" />}</section>
        <section aria-label="Staff phone" className={cn('min-h-0 w-full flex-col gap-3 lg:flex lg:w-[23.5rem]', at === 'phone' ? 'flex' : 'hidden')}>
          <label className="px-4 lg:px-0"><span className="sr-only">Whose phone</span><select className={inputClass} value={who} onChange={e => setWho(e.target.value)}>{staff.map(p => <option key={p.key} value={p.key}>{p.name}’s phone, {p.lang}</option>)}</select></label>
          {d && <iframe key={d.people[0].token + who} src={`/?as=${who}`} title="Staff phone" allow="microphone; autoplay" className="min-h-0 w-full flex-1 overflow-hidden bg-canvas lg:rounded-[2.5rem] lg:shadow-float" />}
        </section>
      </main>
    </div>
  )
}
