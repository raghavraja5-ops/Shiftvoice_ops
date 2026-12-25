import { CaretRightIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { message } from '@/lib/api'
import { mmss, stamp } from '@/lib/format'
import { useLead } from '@/lib/session'
import type { Call } from '@/lib/types'
import { Avatar, Badge, Empty, Loading, PageTitle, Panel, Problem, Sheet, type Tone } from '@/ui/base'
import { Transcript } from './cover'

const result = (c: Call): [string, Tone] => c.state === 'ringing' ? ['Ringing', 'wait'] : c.state === 'live' ? ['On the call', 'wait'] : c.state === 'missed' ? ['No answer', 'quiet'] : c.outcome === 'later' ? ['Call later', 'wait'] : c.outcome === 'stopped' ? ['Not needed', 'quiet'] : c.outcome === 'yes' ? [c.kind !== 'cover' ? 'Coming' : 'Said yes', 'good'] : c.outcome === 'no' ? [c.kind !== 'cover' ? 'Can’t come' : 'Said no', c.kind !== 'cover' ? 'ink' : 'quiet'] : c.state === 'declined' ? ['Declined', 'quiet'] : ['No decision', 'quiet']

export function CallsPage() {
  const { d } = useLead(), [open, setOpen] = useState<string | null>(null)
  const who = (id: string) => d.people.find(p => p.id === id)?.name ?? 'Left the team'
  return <>
    <PageTitle title="Calls" />
    <Panel>{d.calls.length ? d.calls.map(c => { const [t, tone] = result(c); return (
      <button key={c.id} type="button" onClick={() => setOpen(c.id)} className="press-row flex min-h-17 w-full items-center gap-3.5 border-t border-line px-5 py-3 text-left first:border-0 lg:px-6"><Avatar name={who(c.person)} />
        <div className="min-w-0 flex-1"><p className="font-medium">{who(c.person)}</p><p className="truncate text-sm text-ink-2">{c.kind === 'cover' ? 'Asked to cover ' : c.kind === 'late' ? 'Late for ' : 'Checked for '}{c.title?.toLowerCase()} · {stamp(c.at)}{c.seconds ? ` · ${mmss(c.seconds)}` : ''}</p></div><Badge tone={tone}>{t}</Badge><CaretRightIcon weight="bold" className="size-4 text-ink-2 max-sm:hidden" /></button>) }) : <Empty title="No calls yet">Calls appear here when someone can’t come or tomorrow is being checked.</Empty>}</Panel>
    <CallSheet id={open} onClose={() => setOpen(null)} />
  </>
}

export function CallSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { s, d } = useLead(), [c, setC] = useState<Call | null>(null), [err, setErr] = useState<string | null>(null)
  const live = d.calls.find(x => x.id === id)?.state === 'live'
  useEffect(() => { if (!id) return; setErr(null); s.get<Call>(`call/${id}`).then(setC, e => setErr(message(e))) }, [id, live && d.rev]) // eslint-disable-line
  const shown = c && c.id === id ? c : null
  return <Sheet open={!!id} onClose={onClose} title={shown ? d.people.find(p => p.id === shown.person)?.name ?? 'Call' : 'Call'} note={shown ? [shown.title, shown.time].filter(Boolean).join(' · ') : undefined}>
    <Problem>{err}</Problem>{!shown && !err && <Loading rows={2} />}
    {shown && <div className="grid gap-5"><div className="flex flex-wrap items-center gap-2"><Badge tone={result(shown)[1]}>{result(shown)[0]}</Badge><span className="text-sm text-ink-2">{stamp(shown.at)}{shown.seconds ? ` · ${mmss(shown.seconds)}` : ''}</span></div>
      {shown.said && <p className="text-ink-2">{shown.said}</p>}{shown.log?.length ? <Transcript lines={shown.log} /> : <p className="text-ink-2">Nothing was said on this call.</p>}</div>}
  </Sheet>
}
