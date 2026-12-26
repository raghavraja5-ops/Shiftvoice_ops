import { useState } from 'react'
import { stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import type { CrewState } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Panel, Problem, Section } from '@/ui/base'
import { Listen } from '@/ui/listen'

/** Something the owner or manager told the whole team. "Got it" also stops the call about it. */
export function News({ n }: { n: CrewState['news'][number] }) {
  const { s, d } = useCrew(), w = WORDS[d.me.lang], a = useAction()
  return <Panel className="grid gap-4 p-5"><div><p className="text-sm text-ink-2">{[n.by && w.newsFrom.replace('{n}', n.by), stamp(n.at)].filter(Boolean).join(', ')}</p><p className="mt-1 text-xl break-words">{n.text}</p></div>{!n.seen && <Button look="primary" busy={!!a.busy} onClick={() => a.run('h', () => s.act('heard', { id: n.id }))}>{w.gotIt}</Button>}<Problem>{a.error}</Problem></Panel>
}

/** How a job is done here, or what to know before a first shift, read aloud in their own language. */
export function Brief({ b }: { b: CrewState['briefs'][number] }) {
  const { s, d } = useCrew(), w = WORDS[d.me.lang], a = useAction(), [open, setOpen] = useState(!b.seen)
  const done = (how: string) => { if (!b.seen) void a.run('d', () => s.act('learned', { id: b.id, how })) }
  return <Panel className="grid grid-cols-[minmax(0,1fr)] gap-4 p-5">
    <button type="button" disabled={!b.seen} aria-expanded={b.seen ? open : undefined} onClick={() => setOpen(!open)} className="text-left"><span className="block text-sm text-ink-2">{[b.by && w.from.replace('{n}', b.by), stamp(b.at)].filter(Boolean).join(', ')}</span><span className="mt-1 block text-xl break-words">{b.title}</span></button>
    <Listen clip={{ id: b.id, lang: d.me.lang, title: b.title, lines: b.lines }} ends={b.ends} secs={b.secs} words={d.me.lang} size="big" open={open} onEnd={() => done('heard')} />
    {!b.seen && <Button busy={!!a.busy} onClick={() => done('read')}>{w.gotIt}</Button>}<Problem>{a.error}</Problem></Panel>
}

export function MessagesPage() {
  const { d } = useCrew(), w = WORDS[d.me.lang]
  if (!d.news.length && !d.notes.length && !d.briefs.length) return <Panel><p className="p-5">{w.noNews}</p></Panel>
  const list = <div className="grid grid-cols-[minmax(0,1fr)] gap-3">{d.news.map(n => <News key={n.id} n={n} />)}
    {d.notes.map(n => <Panel key={n.id} className="grid gap-1 p-5"><p className="text-ink-2">{n.text}</p><p className="font-medium">{n.reply ? `${n.replied_by}: ${n.reply}` : w.noReply}</p></Panel>)}</div>
  if (!d.briefs.length) return list
  return <><Section title={w.learn}><div className="grid grid-cols-[minmax(0,1fr)] gap-3">{d.briefs.map(b => <Brief key={b.id} b={b} />)}</div></Section>{(d.news.length > 0 || d.notes.length > 0) && <Section title={w.messages}>{list}</Section>}</>
}
