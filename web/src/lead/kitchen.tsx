import { CameraIcon, CaretRightIcon, CopyIcon, WhatsappLogoIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'wouter'
import { useTalk } from '@/call/screen'
import { message } from '@/lib/api'
import { BASE } from '@/lib/base'
import { clock, plural, rupees } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Board, Dish, Slip } from '@/lib/types'
import { Button, Choice, Empty, Facts, Field, inputClass, Loading, notify, PageTitle, Panel, Problem, Row, Section, Select, Sheet, Tag, Voice } from '@/ui/base'

/** Each outlet's kitchen, read again whenever anything in the restaurant changes. */
function useBoards() {
  const { s, d } = useLead(), [boards, setBoards] = useState<Board[] | null>(null), [error, setError] = useState<string | null>(null)
  useEffect(() => { let on = true; s.get<{ boards: Board[] }>(`kitchen?outlet=${d.outlet}`).then(r => { if (on) { setBoards(r.boards); setError(null) } }, e => { if (on) setError(message(e)) }); return () => { on = false } }, [s, d.outlet, d.rev])
  return { boards, error }
}
const amount = (n: number, unit: string) => unit === 'portions' ? plural(n, 'portion') : `${n} ${unit}`
const digits = (v: string) => v.replace(/[^\d.]/g, '').slice(0, 5)

/** Home's way in, and the only one on a phone. */
export function KitchenRows() {
  const { d } = useLead(), [, go] = useLocation(), out = d.kitchen.flatMap(k => k.out), low = d.kitchen.reduce((n, k) => n + k.low.length, 0), claim = d.kitchen.reduce((n, k) => n + k.claim, 0)
  const more = <CaretRightIcon weight="bold" className="size-4 text-ink-2" aria-hidden />
  return <Panel><Row onClick={() => go('/kitchen')} title={out.length ? `${plural(out.length, 'dish', 'dishes')} finished` : 'Nothing finished'} sub={out.length ? out.join(', ') : low ? `${low} running low` : 'Everything is stocked'}>{more}</Row>
    <Row onClick={() => go('/deliveries')} title={claim ? `${rupees(claim)} to claim` : 'Deliveries are fine'} sub={claim ? d.kitchen.find(k => k.claim)!.supplier : 'Nothing missing or damaged'}>{more}</Row>
    <Row onClick={() => go('/handover')} title="Handover notes" sub="For the next shift">{more}</Row></Panel>
}

export function KitchenPage() {
  const { d } = useLead(), talk = useTalk(), { boards, error } = useBoards(), [open, setOpen] = useState<{ outlet: string; id: string } | null>(null)
  const at = boards?.find(b => b.outlet === open?.outlet), dish = at?.items.find(x => x.id === open?.id) ?? null
  return <>
    <PageTitle title="Kitchen"><Button look="primary" size="sm" onClick={() => talk('kitchen')} icon={<Voice className="-ml-2 size-7" />}>Say what’s finished</Button></PageTitle>
    <Problem>{error}</Problem>{!boards && !error && <Loading />}
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10">{boards?.map(b => { const list = <Panel key={b.outlet}>{b.items.map(x => (
      <Row key={x.id} onClick={() => setOpen({ outlet: b.outlet, id: x.id })} title={x.name} sub={x.by && x.at ? `${x.by}, ${clock(x.at)}` : undefined}>
        <span className="text-right text-sm text-ink-2">{x.status !== 'out' && amount(x.left, x.unit)}</span>{x.status !== 'ok' && <Tag tone={x.status === 'out' ? 'bad' : 'wait'}>{x.status === 'out' ? 'Finished' : 'Low'}</Tag>}</Row>))}</Panel>
      return d.outlet === 'all' ? <Section key={b.outlet} title={b.name}>{list}</Section> : list })}</div>
    <DishSheet x={dish} outlet={open?.outlet ?? ''} place={at?.name ?? ''} onClose={() => setOpen(null)} />
  </>
}

function DishSheet({ x: now, outlet, place, onClose }: { x: Dish | null; outlet: string; place: string; onClose: () => void }) {
  const { s } = useLead(), a = useAction(), [left, setLeft] = useState(''), [last, setLast] = useState(now)
  useEffect(() => { if (now) setLast(now) }, [now])
  useEffect(() => { setLeft(''); a.clear() }, [now?.id]) // eslint-disable-line
  const x = now ?? last
  if (!x) return null
  const save = (n: number) => a.run(n ? 'save' : 'out', async () => { await s.post('kitchen', { kind: 'count', outlet, item: x.id, left: n }); setLeft('') })
  return <Sheet open={!!now} onClose={onClose} title={x.name} note={place} footer={x.status !== 'out' ? <Button look="danger" busy={a.busy === 'out'} onClick={() => void save(0)}>Mark as finished</Button> : undefined}>
    <div className="grid gap-6">
      <Facts rows={[['Left now', x.status === 'out' ? 'Finished' : amount(x.left, x.unit)], ...(x.expected ? [['Should be left, by the bills', amount(x.expected, x.unit)], ['Not on any bill', rupees(x.gap)]] as [string, string][] : [])]} />
      <form className="grid gap-2" onSubmit={e => { e.preventDefault(); if (left) void save(Number(left)) }}><Field label={`How much is left, in ${x.unit}`}><span className="flex gap-2"><input className={inputClass} inputMode="decimal" value={left} onChange={e => setLeft(digits(e.target.value))} placeholder={String(x.left)} /><Button type="submit" look="primary" busy={a.busy === 'save'} disabled={!left || isNaN(Number(left))}>Save</Button></span></Field></form>
      <Problem>{a.error}</Problem>
      {x.order && <Letter title={`Order from ${x.order.supplier}`} text={x.order.text} />}
    </div></Sheet>
}

/** A message that's ready to go. A person always sends it. */
function Letter({ title, text }: { title: string; text: string }) {
  return <section className="grid gap-3"><h3 className="font-medium">{title}</h3><p className="rounded-2xl border border-line p-4 text-pretty">{text}</p>
    <div className="flex flex-wrap gap-2"><Button size="sm" look="primary" nativeButton={false} render={<a href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer" />} icon={<WhatsappLogoIcon weight="fill" className="size-5" />}>Send on WhatsApp</Button>
      <Button size="sm" onClick={() => void navigator.clipboard.writeText(text).then(() => notify('Message copied'), () => notify('Can’t copy here'))} icon={<CopyIcon className="size-5" />}>Copy</Button></div></section>
}

export function DeliveriesPage() {
  const { d } = useLead(), talk = useTalk(), { boards, error } = useBoards(), [open, setOpen] = useState<{ outlet: string; what: 'fix' | 'claim' } | null>(null), [scan, setScan] = useState(() => !!(history.state as { scan?: boolean } | null)?.scan)
  const at = boards?.find(b => b.outlet === open?.outlet) ?? null
  return <>
    <PageTitle title="Deliveries"><Button size="sm" className="max-sm:w-full" onClick={() => setScan(true)} icon={<CameraIcon className="size-5" />}>Upload a purchase bill</Button><Button look="primary" size="sm" className="max-sm:w-full" onClick={() => talk('delivery')} icon={<Voice className="-ml-2 size-7" />}>Say what came</Button></PageTitle>
    <Problem>{error}</Problem>{!boards && !error && <Loading rows={2} />}
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10">{boards?.map(b => { const card = <Received key={b.outlet} b={b} onOpen={what => setOpen({ outlet: b.outlet, what })} />
      return d.outlet === 'all' ? <Section key={b.outlet} title={b.name}>{card}</Section> : card })}</div>
    <FixSheet b={open?.what === 'fix' ? at : null} onClose={() => setOpen(null)} /><ClaimSheet b={open?.what === 'claim' ? at : null} onClose={() => setOpen(null)} />
    <ScanSheet open={scan} boards={boards ?? []} onClose={() => { setScan(false); if (history.state?.scan) history.replaceState(null, '') }} />
  </>
}

function Received({ b, onOpen }: { b: Board; onOpen: (what: 'fix' | 'claim') => void }) {
  const { s } = useLead(), a = useAction(), x = b.delivery
  return <Panel>
    <div className="flex flex-wrap items-center justify-between gap-4 p-5"><div>{x.open ? <><p className="figure text-3xl">{rupees(x.claim)}</p><p className="mt-1 text-sm text-ink-2">to claim from {x.supplier}</p></> : <><p className="font-medium">{x.supplier}</p><p className="text-sm text-ink-2">{x.what}, today</p></>}</div>{!x.open && <Tag tone="good">{x.claim ? 'Settled' : 'All came'}</Tag>}</div>
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line p-5 sm:grid-cols-4">{([['Crates ordered', x.ordered], ['Came', x.received], ['Missing', x.missing], ['Damaged', x.damaged]] as const).map(([k, v]) => <div key={k}><dt className="text-sm text-ink-2">{k}</dt><dd className="figure text-2xl">{v}</dd></div>)}</dl>
    <div className="flex flex-wrap gap-2 border-t border-line p-5">{x.open && <Button size="sm" look="primary" onClick={() => onOpen('claim')}>Message the supplier</Button>}<Button size="sm" onClick={() => onOpen('fix')}>Correct the count</Button>
      {x.open && <Button size="sm" busy={!!a.busy} onClick={() => void a.run('s', async () => { await s.post('kitchen', { kind: 'settle', outlet: b.outlet }); notify('Delivery settled') })}>Mark as settled</Button>}</div><Problem className="px-5 pb-5">{a.error}</Problem></Panel>
}

function FixSheet({ b, onClose }: { b: Board | null; onClose: () => void }) {
  const { s } = useLead(), a = useAction(), [came, setCame] = useState(''), [bad, setBad] = useState('')
  useEffect(() => { if (b) { setCame(String(b.delivery.received)); setBad(String(b.delivery.damaged)); a.clear() } }, [b?.outlet]) // eslint-disable-line
  const save = () => a.run('f', () => s.post('kitchen', { kind: 'delivery', outlet: b!.outlet, received: Number(came), damaged: Number(bad) })).then(ok => { if (ok) { notify('Count corrected'); onClose() } })
  return <Sheet open={!!b} onClose={onClose} title="Correct the count" note={b?.delivery.supplier} footer={<><Problem>{a.error}</Problem><Button look="primary" busy={!!a.busy} disabled={!came || !bad} onClick={() => void save()}>Save</Button></>}>
    <div className="grid gap-5"><Field label={`Crates that came${b ? `, out of ${b.delivery.ordered}` : ''}`}><input className={inputClass} inputMode="numeric" value={came} onChange={e => setCame(e.target.value.replace(/\D/g, '').slice(0, 3))} /></Field>
      <Field label="Crates damaged"><input className={inputClass} inputMode="numeric" value={bad} onChange={e => setBad(e.target.value.replace(/\D/g, '').slice(0, 3))} /></Field></div></Sheet>
}

function ClaimSheet({ b, onClose }: { b: Board | null; onClose: () => void }) {
  const [lang, setLang] = useState(''), [last, setLast] = useState(b)
  useEffect(() => { if (b) setLast(b) }, [b])
  const x = (b ?? last)?.delivery
  if (!x) return null
  const m = x.messages.find(y => y.lang === lang) ?? x.messages[0]
  return <Sheet open={!!b} onClose={onClose} title={`${rupees(x.claim)} to claim`} note={x.supplier}><div className="grid gap-6"><Choice label="Language" value={m.lang} onChange={setLang} options={x.messages.map(y => ({ id: y.lang, name: y.lang }))} /><Letter title="Message" text={m.text} /></div></Sheet>
}

/** A phone's photo can be larger than a host accepts, and the reading needs far less. */
async function lighter(file: File): Promise<Blob> {
  if (file.size < 3e6 || !file.type.startsWith('image/')) return file
  try {
    const b = await createImageBitmap(file), k = Math.min(1, 2400 / Math.max(b.width, b.height)), c = document.createElement('canvas')
    c.width = Math.round(b.width * k); c.height = Math.round(b.height * k)
    c.getContext('2d')!.drawImage(b, 0, 0, c.width, c.height)
    return await new Promise<Blob>(ok => c.toBlob(x => ok(x && x.size < file.size ? x : file), 'image/jpeg', 0.88))
  } catch { return file }
}

function ScanSheet({ open, boards, onClose }: { open: boolean; boards: Board[]; onClose: () => void }) {
  const { s } = useLead(), a = useAction(), pick = useRef<HTMLInputElement>(null), [outlet, setOutlet] = useState(''), [got, setGot] = useState<Slip | null>(null)
  useEffect(() => { if (open) { setGot(null); a.clear() } }, [open]) // eslint-disable-line
  const at = outlet || boards[0]?.outlet || ''
  const send = (file?: File) => a.run(file ? 'own' : 'sample', async () => { const f = new FormData(); f.set('outlet', at); if (file) f.set('slip', await lighter(file)); setGot(await s.post<Slip>('kitchen/slip', f, 90000)) })
  return <Sheet open={open} onClose={onClose} title={got ? 'Added to the stock' : 'Upload a purchase bill'} note={got ? got.supplier || undefined : 'A supplier slip or shop bill. The items go into your stock.'} footer={got ? <Button onClick={onClose}>Done</Button> : undefined}>
    {got ? <div className="grid gap-4"><Panel>{got.added.map(x => <Row key={x.name} title={x.name} sub={`${amount(x.now, x.unit)} in stock now`}><span>+{amount(x.came, x.unit)}</span></Row>)}{!got.added.length && <Empty title="Nothing added" />}</Panel>{got.skipped.length > 0 && <p className="text-sm text-ink-2">Not on this kitchen’s list: {got.skipped.join(', ')}</p>}</div>
      : <div className="grid gap-6">{boards.length > 1 && <Field label="Outlet"><Select value={at} onChange={e => setOutlet(e.target.value)}>{boards.map(b => <option key={b.outlet} value={b.outlet}>{b.name}</option>)}</Select></Field>}
        <input ref={pick} type="file" accept="image/jpeg,image/png,application/pdf" className="sr-only" tabIndex={-1} aria-label="Photo of the bill" onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void send(f) }} />
        <Button look="primary" size="call" busy={a.busy === 'own'} disabled={!!a.busy} onClick={() => pick.current?.click()} icon={<CameraIcon className="size-6" />}>Take or choose a photo</Button><Problem>{a.error}</Problem>
        <div className="grid gap-3"><p className="text-sm text-ink-2">No bill with you? Try this one.</p><img src={`${BASE}api/kitchen/sample?outlet=${at}`} alt="Sample supplier slip" className="max-h-72 w-full rounded-2xl border border-line object-contain object-top" /><Button busy={a.busy === 'sample'} disabled={!!a.busy} onClick={() => void send()}>Use the sample bill</Button></div></div>}
  </Sheet>
}
