import { stamp } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useCrew } from '@/lib/session'
import type { CrewState } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Panel, Problem } from '@/ui/base'

/** Something the owner or manager told the whole team. "Got it" also stops the call about it. */
export function News({ n }: { n: CrewState['news'][number] }) {
  const { s, d } = useCrew(), w = WORDS[d.me.lang], a = useAction()
  return <Panel className="grid gap-4 p-5"><div><p className="text-sm text-ink-2">{[n.by && w.newsFrom.replace('{n}', n.by), stamp(n.at)].filter(Boolean).join(', ')}</p><p className="mt-1 text-xl break-words">{n.text}</p></div>{!n.seen && <Button look="primary" busy={!!a.busy} onClick={() => a.run('h', () => s.act('heard', { id: n.id }))}>{w.gotIt}</Button>}<Problem>{a.error}</Problem></Panel>
}

export function MessagesPage() {
  const { d } = useCrew(), w = WORDS[d.me.lang]
  if (!d.news.length && !d.notes.length) return <Panel><p className="p-5">{w.noNews}</p></Panel>
  return <div className="grid grid-cols-[minmax(0,1fr)] gap-3">{d.news.map(n => <News key={n.id} n={n} />)}
    {d.notes.map(n => <Panel key={n.id} className="grid gap-1 p-5"><p className="text-ink-2">{n.text}</p><p className="font-medium">{n.reply ? `${n.replied_by}: ${n.reply}` : w.noReply}</p></Panel>)}</div>
}
