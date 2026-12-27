import { MicrophoneIcon, ShareNetworkIcon, StopIcon, TrashIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { message } from '@/lib/api'
import { cn, mmss, plural, stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useRecorder } from '@/lib/recorder'
import { useLead } from '@/lib/session'
import { fetched } from '@/lib/sound'
import type { Brief, Lang } from '@/lib/types'
import { Button, Choice, Confirm, Empty, Field, inputClass, Loading, notify, PageTitle, Panel, Problem, Row, Section, Select, Sheet, Tag } from '@/ui/base'
import { clipFrom, clipKey, Listen, type Clip } from '@/ui/listen'

const VOICED: Lang[] = ['ta-IN', 'hi-IN', 'kn-IN', 'te-IN'], ALL: Lang[] = [...VOICED, 'en-IN'], NAMES: Record<Lang, string> = { 'ta-IN': 'Tamil', 'hi-IN': 'Hindi', 'kn-IN': 'Kannada', 'te-IN': 'Telugu', 'en-IN': 'English' }, LONGEST = 28 // seconds one recording can be
const START = {
  job: [['Closing the station', 'First turn off the gas. Scrape and wipe the tawa while it is still hot. Cover the leftover dough and put it in the fridge. Finish by 11 at night.'], ['Washing hands', 'Wash your hands with soap for 20 seconds before you start, and every time you touch raw chicken. Keep raw and cooked food apart.'], ['A cold plate', 'If a guest says the food is cold, say sorry and take the plate back. Tell the kitchen first. Bring the new plate yourself. Never argue.']],
  first: [['What to bring', 'Wear closed shoes and a cap. Bring your own apron. Keep your phone in the locker near the back door.']],
}
const clip = (b: Brief, lang: Lang): Clip => ({ id: b.id, lang, title: b.text[lang].title, lines: b.text[lang].lines })

/** A manager's rough words, turned into 30 seconds that everyone hears in their own language. */
export function StudioPage() {
  const { s, d } = useLead(), [all, setAll] = useState<Brief[] | null>(null), [error, setError] = useState<string | null>(null), [open, setOpen] = useState<string | null>(null)
  useEffect(() => { let on = true; s.get<{ briefs: Brief[] }>('studio').then(r => { if (on) { setAll(r.briefs); setError(null) } }, e => { if (on) setError(message(e)) }); return () => { on = false } }, [s, d.rev])
  const list = all?.filter(b => d.outlet === 'all' || b.outlet === d.outlet)
  const keep = (b: Brief) => setAll(x => [b, ...(x ?? []).filter(y => y.id !== b.id)])
  return <>
    <PageTitle title="Content Studio" />
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-10 xl:grid-cols-[minmax(0,1fr)_24rem] xl:gap-12">
      <div className="xl:col-start-2 xl:row-start-1"><Compose done={b => { keep(b); setOpen(b.id) }} /></div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 xl:col-start-1 xl:row-start-1"><Section title="Briefs">
        <Problem>{error}</Problem>{!list && !error && <Loading rows={2} />}
        {list && <Panel>{list.length ? list.map(b => { const n = b.people.filter(p => p.how).length; return (
          <Row key={b.id} onClick={() => setOpen(b.id)} title={b.text['en-IN'].title} sub={[b.station ? d.stations[b.station]?.name : 'Everyone', d.outlet === 'all' && b.outlet_name, b.name].filter(Boolean).join(', ')}><Tag tone={!b.sent || b.old ? 'wait' : n && n === b.people.length ? 'good' : 'quiet'}>{b.old ? 'Out of date' : !b.sent ? 'Not sent' : b.people.length ? `${n} of ${b.people.length} done` : 'For new people'}</Tag></Row>) }) : <Empty title="No briefs yet" />}</Panel>}
      </Section></div>
    </div>
    <BriefSheet b={all?.find(b => b.id === open) ?? null} keep={keep} onClose={() => setOpen(null)} />
  </>
}

function Compose({ done }: { done: (b: Brief) => void }) {
  const { s, d } = useLead(), a = useAction(), [kind, setKind] = useState<'job' | 'first'>('job'), [pick, setPick] = useState(''), [at, setAt] = useState(''), [said, setSaid] = useState('')
  const outlet = d.outlet !== 'all' ? d.outlet : pick || d.outlets[0].id, here = Object.keys(d.hours[outlet] ?? {}), station = here.includes(at) ? at : kind === 'first' ? here[0] : ''
  const rec = useRecorder(LONGEST, audio => { const f = new FormData(); f.set('audio', audio, 'brief'); void a.run('say', async () => { const r = await s.post<{ text: string }>('studio/say', f, 60000); setSaid(x => (x.trim() ? x.trim() + '\n' : '') + r.text) }) })
  const write = () => a.run('write', async () => { const b = await s.post<Brief>('studio/write', { kind, outlet, station, said }, 90000); setSaid(''); done(b) })
  return <Section title="New brief"><Panel><form className="grid grid-cols-[minmax(0,1fr)] gap-4 p-5" onSubmit={e => { e.preventDefault(); void write() }}>
    <Choice label="Kind of brief" value={kind} onChange={v => { setKind(v as 'job' | 'first'); a.clear() }} options={[{ id: 'job', name: 'How to do a job' }, { id: 'first', name: 'First shift' }]} className="[&>button]:px-2" />
    {d.outlet === 'all' && d.outlets.length > 1 && <Field label="Outlet"><Select value={outlet} onChange={e => setPick(e.target.value)}>{d.outlets.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></Field>}
    <Field label="Who it’s for"><Select value={station} onChange={e => setAt(e.target.value)}>{kind === 'job' && <option value="">Everyone</option>}{here.map(k => <option key={k} value={k}>{d.stations[k]?.name ?? k}</option>)}</Select></Field>
    <Field label={kind === 'job' ? 'How is it done?' : 'What else should they know?'}><textarea className={cn(inputClass, 'h-40 resize-none py-3')} value={said} onChange={e => setSaid(e.target.value)} maxLength={900} disabled={rec.on || a.busy === 'say'} placeholder={rec.on ? 'Listening' : 'Type it or say it, in any language.'} /></Field>
    {kind === 'first' && <p className="text-sm text-ink-2">Shift hours, checking in, what to do if they can’t come, and who to ask are added for you.</p>}
    {!said && !rec.on && <div className="flex flex-wrap items-center gap-2"><span className="text-sm text-ink-2">Try</span>{START[kind].map(([name, text]) => <Button key={name} size="sm" onClick={() => setSaid(text)}>{name}</Button>)}</div>}
    <Problem>{a.error ?? rec.error}</Problem>
    <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2"><Button type="submit" look="primary" busy={a.busy === 'write'} disabled={rec.on || !!a.busy || kind === 'job' && said.trim().length < 12}>Write it</Button>
      {rec.on ? <Button look="danger" onClick={rec.stop} icon={<StopIcon weight="fill" className="size-5" />}>Stop, {mmss(rec.left!)}</Button> : <Button busy={a.busy === 'say'} disabled={!!a.busy} onClick={() => { a.clear(); void rec.start() }} icon={<MicrophoneIcon weight="fill" className="size-5" />}>Say it</Button>}</div>
  </form></Panel></Section>
}

function BriefSheet({ b, keep, onClose }: { b: Brief | null; keep: (b: Brief) => void; onClose: () => void }) {
  const { s, d } = useLead(), a = useAction(), [lang, setLang] = useState<Lang>(VOICED.includes(d.me.lang) ? d.me.lang : 'ta-IN'), [draft, setDraft] = useState<{ title: string; text: string } | null>(null), [ask, setAsk] = useState(''), [who, setWho] = useState<string | null>(null), [drop, setDrop] = useState(false), [failed, setFailed] = useState<string | null>(null)
  const words = b && JSON.stringify(b.text)
  useEffect(() => { setDraft(null); setAsk(''); setWho(null); setFailed(null); a.clear() }, [b?.id]) // eslint-disable-line
  // All four languages are recorded as soon as the words are there, side by side.
  useEffect(() => { if (!b) return; setFailed(null); for (const l of VOICED) if (!b.clips[l]) fetched(clipKey(clip(b, l)), clipFrom(s, clip(b, l))).then(() => void s.live.load(), e => setFailed(message(e))) }, [b?.id, words]) // eslint-disable-line
  if (!b) return <Sheet open={false} onClose={onClose} title="Brief"><span /></Sheet>
  const t = b.text[lang], en = b.text['en-IN'], ready = VOICED.filter(l => b.clips[l]).length, to = who ?? b.who, team = d.people.filter(p => p.role === 'staff' && p.outlet === b.outlet), at = b.station ? d.stations[b.station]?.name : null
  const save = () => a.run('save', async () => { keep(await s.post<Brief>('studio/edit', { id: b.id, lang, title: draft!.title, lines: draft!.text.split('\n') }, 90000)); setDraft(null) })
  const again = (body: object) => a.run('again', async () => { keep(await s.post<Brief>('studio/write', { id: b.id, ...body }, 90000)); setAsk('') })
  const send = () => a.run('send', async () => { const r = await s.act('send_brief', { id: b.id, who: to }); onClose(); notify(r.n ? `Sent to ${plural(r.n, 'person', 'people')}` : 'Saved for the next person who joins') })
  const share = () => a.run('share', async () => {
    const f = new File([await fetched(clipKey(clip(b, lang)), clipFrom(s, clip(b, lang)))], `${en.title.replace(/[^\w ]/g, '')} in ${NAMES[lang]}.mp3`, { type: 'audio/mpeg' })
    if (matchMedia('(pointer: coarse)').matches && navigator.canShare?.({ files: [f] })) { await navigator.share({ files: [f], title: t.title }).catch(e => { if ((e as Error).name !== 'AbortError') throw e }); return }
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(f), download: f.name }); document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(link.href), 60000)
  })
  return <Sheet open onClose={onClose} title={en.title} note={[at ?? 'Everyone', b.outlet_name, b.name].join(', ')}
    footer={<><Field label="Send to"><Select value={to} onChange={e => setWho(e.target.value)}>
      <option value="team">{at ? `Everyone on ${at}` : 'All staff'} ({b.sizes.team})</option><option value="new">New people{at ? ` on ${at}` : ''} ({b.sizes.new} now)</option>{team.map(p => <option key={p.id} value={p.id}>{p.name}, {p.title.toLowerCase()}</option>)}</Select></Field>{(to === 'team' || to === 'new') && <p className="text-sm text-ink-2">Anyone who joins later gets it too.</p>}
      <Problem>{a.error}</Problem><Button look="primary" busy={a.busy === 'send'} disabled={!!a.busy || !!draft || !!b.old} onClick={() => void send()}>{b.sent ? 'Send again' : 'Send'}</Button></>}>
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      {b.old && <div className="grid gap-3 rounded-2xl bg-wait p-4 text-wait-ink"><p className="text-sm font-medium">{b.old}</p><Button look="white" size="sm" className="justify-self-start" busy={a.busy === 'again'} disabled={!!a.busy} onClick={() => void again({})}>Update it</Button></div>}
      {Array.isArray(en.check) && !b.sent && <div className="grid gap-1 rounded-2xl bg-wait p-4 text-sm font-medium text-wait-ink">{en.check.map(x => <p key={x}>{x}</p>)}</div>}
      <Choice label="Language" value={lang} onChange={l => { setLang(l as Lang); setDraft(null) }} options={ALL.map(id => ({ id, name: d.langs[id] }))} className="[&>button]:px-3" />
      {draft ? <form className="grid gap-4" onSubmit={e => { e.preventDefault(); void save() }}>
        <Field label="Title"><input className={inputClass} value={draft.title} maxLength={80} onChange={e => setDraft({ ...draft, title: e.target.value })} /></Field>
        <Field label="Words, one line for each sentence"><textarea className={cn(inputClass, 'h-64 resize-none py-3')} value={draft.text} onChange={e => setDraft({ ...draft, text: e.target.value })} /></Field>
        {lang === 'en-IN' && <p className="text-sm text-ink-2">The other languages change with it.</p>}
        <div className="flex gap-2"><Button type="submit" look="primary" busy={a.busy === 'save'} disabled={!draft.title.trim() || !draft.text.trim()}>Save</Button><Button onClick={() => setDraft(null)}>Cancel</Button></div>
      </form> : <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <h3 lang={lang.slice(0, 2)} className="text-xl">{t.title}</h3>
        {t.check === true && <p className="text-sm font-medium text-wait-ink">Check the numbers and names in this language.</p>}
        <Listen key={clipKey(clip(b, lang))} clip={clip(b, lang)} ends={b.clips[lang]} secs={b.secs} words="en-IN" />
        {failed ? <Problem>{failed}</Problem> : ready < VOICED.length && <p role="status" className="text-sm text-ink-2">Recording, {ready} of {VOICED.length} languages ready</p>}
        <div className="flex flex-wrap gap-2"><Button size="sm" disabled={!!a.busy} onClick={() => setDraft({ title: t.title, text: t.lines.join('\n') })}>Edit</Button><Button size="sm" busy={a.busy === 'share'} disabled={!!a.busy} onClick={() => void share()} icon={<ShareNetworkIcon className="size-4" />}>Share audio</Button><Button size="sm" look="plain" className="ml-auto" disabled={!!a.busy} onClick={() => setDrop(true)} icon={<TrashIcon className="size-4" />}>Remove</Button></div>
        <form className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2 border-t border-line pt-5" onSubmit={e => { e.preventDefault(); void again({ ask }) }}><Field label="Ask for a change"><input className={inputClass} value={ask} maxLength={300} onChange={e => setAsk(e.target.value)} placeholder="Say the tawa must cool down first" /></Field><Button type="submit" busy={a.busy === 'again' && !!ask} disabled={ask.trim().length < 4 || !!a.busy}>Change</Button></form>
      </div>}
      {b.sent && b.people.length > 0 && <section className="grid gap-2"><h3 className="text-lg">Sent {stamp(b.sent)}</h3><Panel>{b.people.map(p => <Row key={p.id} title={p.name} sub={p.lang}><Tag tone={p.how ? 'good' : 'quiet'}>{p.how === 'heard' ? 'Heard it' : p.how === 'read' ? 'Read it' : 'Not yet'}</Tag></Row>)}</Panel></section>}
    </div>
    <Confirm open={drop} onClose={() => setDrop(false)} title="Remove this brief?" note="It disappears from everyone’s phone, with its recordings." yes="Remove" busy={a.busy === 'drop'} error={a.error} onYes={() => void a.run('drop', () => s.act('drop_brief', { id: b.id })).then(ok => { if (ok) { setDrop(false); onClose() } })} />
  </Sheet>
}
