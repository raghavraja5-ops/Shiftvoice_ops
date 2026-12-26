import { useEffect, useState, type ReactNode } from 'react'
import { message } from '@/lib/api'
import { mmss, stamp } from '@/lib/format'
import { useLead } from '@/lib/session'
import type { Call } from '@/lib/types'
import { Avatar, Choice, Empty, Loading, PageTitle, Panel, Problem, Row, Sheet, Tag, type Tone } from '@/ui/base'
import { Transcript } from './cover'

/** Calls made by a workflow, and what a finished one is called. */
const JOBS: Partial<Record<Call['kind'], string>> = { tell: 'Heard it', count: 'Counted', brief: 'Done' }
const job = (c: Call) => JOBS[c.kind]
const group = (c: Call) => c.kind === 'talk' ? 'talk' : job(c) ? 'job' : 'shift'
const result = (c: Call): [string, Tone] => c.kind === 'talk' ? [c.said ? 'Changed something' : 'Talked', c.said ? 'good' : 'quiet'] : job(c) && c.outcome === 'yes' ? [c.said === 'Read it' ? 'Read it' : job(c)!, 'good'] : c.state === 'ringing' ? ['Ringing', 'wait'] : c.state === 'live' ? ['On the call', 'wait'] : c.state === 'missed' ? ['No answer', 'quiet'] : c.outcome === 'later' ? ['Call later', 'wait'] : c.outcome === 'stopped' ? ['Not needed', 'quiet'] : c.outcome === 'yes' ? [c.kind !== 'cover' ? 'Coming' : 'Said yes', 'good'] : c.outcome === 'no' ? [c.kind !== 'cover' ? 'Can’t come' : 'Said no', c.kind !== 'cover' ? 'bad' : 'quiet'] : c.state === 'declined' ? ['Declined', 'quiet'] : ['No decision', 'quiet']

export function CallsPage() {
  const { d } = useLead(), [open, setOpen] = useState<string | null>(null)
  const [kind, setKind] = useState('all'), who = (id: string) => d.people.find(p => p.id === id)?.name ?? 'Left the team'
  const own = d.me.role === 'owner', calls = d.calls.filter(c => kind === 'all' || group(c) === kind)
  const about = (c: Call): ReactNode => c.kind === 'talk' ? c.said ?? c.about ?? (c.person === d.me.id ? 'You called' : 'Called in') : job(c) ? c.title : <>{c.kind === 'cover' ? 'Asked to cover ' : c.kind === 'late' ? 'Late for ' : 'Checked for '}{c.title && c.title[0].toLowerCase() + c.title.slice(1)}{c.by && `, for ${c.by}`}</>
  return <>
    <PageTitle title="Calls"><Choice label="Which calls" value={kind} onChange={setKind} options={[{ id: 'all', name: 'All' }, { id: 'shift', name: 'Shifts' }, { id: 'job', name: 'Workflows' }, { id: 'talk', name: own ? 'From the team' : 'From you' }]} /></PageTitle>
    <p className="-mt-3 mb-6 max-w-[64ch] text-sm text-ink-2 lg:-mt-5">{own ? 'You can read every call. Managers can read calls about shifts at their outlet, and their own.' : `You can read calls about shifts at your outlet, and your own. ${d.owner ?? 'The owner'} can read them all.`}</p>
    <Panel>{calls.length ? calls.map(c => { const [t, tone] = result(c); return (
      <Row key={c.id} onClick={() => setOpen(c.id)} lead={<Avatar name={who(c.person)} />} title={who(c.person)} sub={<><span className="line-clamp-2">{about(c)}</span><span className="block">{stamp(c.at)}{c.seconds ? `, ${mmss(c.seconds)}` : ''}</span></>}><Tag tone={tone}>{t}</Tag></Row>) }) : <Empty title="No calls yet">Calls appear here when someone can’t come or tomorrow is being checked.</Empty>}</Panel>
    <CallSheet id={open} onClose={() => setOpen(null)} />
  </>
}

export function CallSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { s, d } = useLead(), [c, setC] = useState<Call | null>(null), [err, setErr] = useState<string | null>(null)
  const live = d.calls.find(x => x.id === id)?.state === 'live'
  useEffect(() => { if (!id) return; setErr(null); s.get<Call>(`call/${id}`).then(setC, e => setErr(message(e))) }, [id, live && d.rev]) // eslint-disable-line
  const shown = c && c.id === id ? c : null
  return <Sheet open={!!id} onClose={onClose} title={shown ? d.people.find(p => p.id === shown.person)?.name ?? 'Call' : 'Call'} note={shown ? shown.kind === 'talk' ? 'Started this call' : [shown.title, shown.time, shown.by && `for ${shown.by}`].filter(Boolean).join(', ') : undefined}>
    <Problem>{err}</Problem>{!shown && !err && <Loading rows={2} />}
    {shown && <div className="grid gap-5"><div className="flex flex-wrap items-center gap-2"><Tag tone={result(shown)[1]}>{result(shown)[0]}</Tag><span className="text-sm text-ink-2">{stamp(shown.at)}{shown.seconds ? `, ${mmss(shown.seconds)}` : ''}</span></div>
      {shown.said && <p className="text-ink-2">{shown.said}</p>}{shown.log?.length ? <Transcript lines={shown.log} /> : <p className="text-ink-2">Nothing was said on this call.</p>}</div>}
  </Sheet>
}
