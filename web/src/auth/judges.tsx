import { ArrowRightIcon, CheckIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'wouter'
import { api, message, saved } from '@/lib/api'
import { useAction } from '@/lib/live'
import { demo } from '@/lib/session'
import type { Place, Role } from '@/lib/types'
import { Avatar, Button, Choice, Loading, Mark, Panel, Problem, Row, Section } from '@/ui/base'
import { auth, type Welcome } from './auth'

interface Sample { id: string; name: string; qr: string; people: { role: Role; name: string; sign_in: string; does: string }[] }
interface Samples { pin: string | null; open: boolean; places: Sample[] }
const ROLE: Record<Role, string> = { owner: 'Owner', manager: 'Manager', staff: 'Staff' }

/** The sign-ins of the two sample restaurants, and one way through them. */
export function JudgesPage() {
  const [d, setD] = useState<Samples | null>(null), [err, setErr] = useState<string | null>(null), [at, setAt] = useState('erode'), [, go] = useLocation()
  useEffect(() => { document.title = 'Sample sign-ins · ShiftVoice'; 
    const key = saved.get<string>('sv.judge')
    api<Samples>('judges' + (key ? `?key=${encodeURIComponent(key)}` : '')).then(d => { setD(d); if (key && !d!.open) { saved.set('sv.judge', null); setErr('This link no longer works. Sign in with the PIN.') } }, e => setErr(message(e)))
  }, [])
  const a = useAction()
  const x = d?.places.find(p => p.id === at), of = (r: Role) => x!.people.find(p => p.role === r)!, cook = x && of('staff'), next = x && x.people.filter(p => p.role === 'staff')[1]
  const [seen, setSeen] = useState<number[]>(() => saved.get<number[]>('sv.tour') ?? [])
  const step = (n: number, f: () => void) => { const all = [...new Set([...seen, n])]; saved.set('sv.tour', all); setSeen(all); f() }
  const open = (p: Sample['people'][number], page = '', state = {}) => {
    if (d!.open) { void a.run(p.sign_in + page, async () => { const w = (await api<Welcome>('judge', { key: saved.get<string>('sv.judge'), name: p.sign_in }))!; auth.enter(w); go(`/${w.role}${page}`, { state }) }); return }
    auth.leave(p.role); go(`/${p.role}${page}`, { state: { ...state, name: p.sign_in, pin: d!.pin ?? undefined } })
  }
  return (
    <main className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)] gap-8 px-5 pt-[calc(1.5rem+var(--top))] pb-[calc(3rem+var(--bottom))] lg:px-10">
      <div className="flex min-h-12 items-center justify-between gap-4"><Link href="/" className="press flex items-center gap-3 rounded-xl font-medium"><Mark />ShiftVoice</Link><Button size="sm" nativeButton={false} render={<Link href="/intro" />}>How it works</Button></div>
      <div className="grid gap-3"><h1 className="text-2xl lg:text-3xl">Sample sign-ins</h1><p className="max-w-[60ch] text-ink-2">Two working restaurants, each with an owner, managers and a team. Everyone in one restaurant sees the same day, so sign in as different people on different devices.{d && !d.pin && !d.open && ' You’ll need the PIN.'}</p></div>
      <Problem>{err ?? a.error}</Problem>{!d && !err && <Loading />}
      {d && x && <>
        <Choice label="Restaurant" className="w-full max-w-sm" value={at} onChange={setAt} options={d.places.map(p => ({ id: p.id, name: p.name }))} />
        <Section title="2-minute tour"><ol className="grid gap-3 md:grid-cols-3">{[
          { name: 'Hear a brief', about: `${cook!.name}’s phone explains a kitchen job in ${at === 'erode' ? 'Tamil' : 'Hindi'}.`, tap: 'Play it', busy: cook!.sign_in + '/messages', go: () => open(cook!, '/messages') },
          { name: 'Take a cover call', about: `${cook!.name}’s screen opens. Tap that you can’t come, then answer as ${next!.name}. Talk, or type in English.`, tap: 'Open it', go: () => { demo.open(at as Place); go('/demo') } },
          { name: 'Upload a purchase bill', about: 'A photo of a supplier slip or shop bill goes into stock. A sample is ready.', tap: 'Upload it', busy: of('manager').sign_in + '/deliveries', go: () => open(of('manager'), '/deliveries', { scan: true }) },
        ].map((t, i) => <li key={i} className="flex flex-col gap-4 rounded-2xl bg-soft p-5"><div className="grow"><p className="flex items-center gap-2 text-sm text-ink-2 tabular-nums">{i + 1}{seen.includes(i) && <CheckIcon weight="bold" className="size-4 text-ink" aria-label="Done" />}</p><h3 className="mt-1 text-lg">{t.name}</h3><p className="mt-1 text-sm text-ink-2">{t.about}</p></div>
          <Button look="primary" className="w-full" busy={!!t.busy && a.busy === t.busy} disabled={!!a.busy} onClick={() => step(i, t.go)}>{t.tap}</Button></li>)}</ol></Section>
        <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_18rem] lg:gap-12">
          <div className="grid grid-cols-[minmax(0,1fr)] gap-10">
            <Panel>{d.pin && <div className="flex min-h-16 items-center justify-between gap-4 bg-soft px-5 py-3"><span className="text-sm text-ink-2">PIN for everyone here</span><span className="text-xl font-medium tracking-[0.12em] tabular-nums">{d.pin}</span></div>}
              {x.people.map(p => <Row key={p.sign_in} className={d.pin ? 'first:border-t-0 [&:nth-child(2)]:border-t' : 'first:border-t-0'} lead={<Avatar name={p.name} className="max-sm:hidden" />} title={p.sign_in} sub={`${p.name}, ${p.role === 'staff' ? p.does : ROLE[p.role].toLowerCase()}`}><Button size="sm" busy={a.busy === p.sign_in} aria-label={`Sign in as ${p.name}`} onClick={() => open(p)}>Sign in</Button></Row>)}</Panel>
            <Section title="One way through it"><Panel><ol>{[
              <><strong>{cook!.name}</strong> on a phone: say you can’t come tomorrow, by tapping it or by talking.</>,
              <><strong>{next!.name}</strong> on another device: the phone rings. Answer, ask what it pays, then agree.</>,
              <><strong>{of('manager').name}</strong>: tomorrow is covered, the pay is recorded and the call can be read.</>,
              <><strong>{of('owner').name}</strong>: open Workflows and start the night summary, or tell the whole team something.</>,
            ].map((t, i) => <li key={i} className="flex gap-4 border-t border-line px-5 py-4 first:border-t-0 [&_strong]:font-medium"><span aria-hidden className="w-4 shrink-0 text-ink-2 tabular-nums">{i + 1}</span><p>{t}</p></li>)}</ol></Panel></Section>
          </div>
          <div className="grid justify-items-start gap-4 max-lg:hidden"><img src={x.qr} width={224} height={224} alt={d.open ? 'QR code that opens this page' : `QR code that opens the staff sign-in for ${cook!.name}`} className="size-56 rounded-2xl border border-line p-3" /><p className="text-sm text-ink-2">{d.open ? 'Scan to open this page on your phone.' : `Scan to open ${cook!.name}’s sign-in on your phone.`}</p></div>
        </div>
        <p className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-5 text-sm text-ink-2">Only one device?<Link href="/demo" className="press inline-flex min-h-11 items-center gap-1 font-medium text-ink">Open a private copy with both screens side by side<ArrowRightIcon weight="bold" className="size-4 shrink-0" /></Link></p>
      </>}
    </main>
  )
}
