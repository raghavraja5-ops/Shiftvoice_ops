import { MicrophoneIcon, StopIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { message } from '@/lib/api'
import { clock, plural } from '@/lib/format'
import { useAction } from '@/lib/live'
import { useLead } from '@/lib/session'
import type { Handover } from '@/lib/types'
import { Button, Empty, Field, Loading, notify, PageTitle, Panel, Problem, Section, Select, Tag } from '@/ui/base'

const LONGEST = 28 // seconds one recording can be
interface Notes { outlet: string; name: string; notes: Handover[] }

/** Say what the next shift should know. It's written down as a few short lines. */
export function HandoverPage() {
  const { s, d } = useLead(), a = useAction(), [boards, setBoards] = useState<Notes[] | null>(null), [error, setError] = useState<string | null>(null)
  const [left, setLeft] = useState<number | null>(null), [pick, setPick] = useState(''), rec = useRef<MediaRecorder | null>(null), gone = useRef(false)
  const at = d.outlet !== 'all' ? d.outlet : pick || d.outlets[0].id
  useEffect(() => { let on = true; s.get<{ boards: Notes[] }>(`handover?outlet=${d.outlet}`).then(r => { if (on) { setBoards(r.boards); setError(null) } }, e => { if (on) setError(message(e)) }); return () => { on = false } }, [s, d.outlet, d.rev])
  useEffect(() => { gone.current = false; return () => { gone.current = true; if (rec.current?.state === 'recording') rec.current.stop() } }, [])
  const on = left !== null
  useEffect(() => { if (!on) return; const t = setInterval(() => setLeft(x => x === null ? x : Math.max(0, x - 1)), 1000); return () => clearInterval(t) }, [on])
  useEffect(() => { if (left === 0 && rec.current?.state === 'recording') rec.current.stop() }, [left])

  const save = (body: object | FormData) => a.run('save', () => s.post('handover', body, 60000)).then(ok => { if (ok) notify('Handover saved') })
  const start = async () => {
    a.clear(); setError(null)
    let mic: MediaStream
    try { mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }) } catch { setError('The microphone is off. Allow it for this site and try again.'); return }
    if (gone.current) { mic.getTracks().forEach(t => t.stop()); return }
    const type = ['audio/webm', 'audio/mp4', 'audio/ogg'].find(t => MediaRecorder.isTypeSupported(t)), r = rec.current = new MediaRecorder(mic, type ? { mimeType: type } : undefined), parts: Blob[] = []
    r.ondataavailable = e => { if (e.data.size) parts.push(e.data) }
    r.onstop = () => {
      mic.getTracks().forEach(t => t.stop())
      if (gone.current) return
      setLeft(null)
      const kind = (r.mimeType || type || 'audio/webm').split(';')[0], f = new FormData()
      f.set('outlet', at); f.set('audio', new Blob(parts, { type: kind }), 'note'); void save(f)
    }
    r.start(); setLeft(LONGEST)
  }

  return <>
    <PageTitle title="Handover" />
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10">
      <Panel className="grid gap-5 p-5">
        <p className="max-w-prose text-pretty">Say what the next shift should know: what’s broken, what came in, who’s covering. Speak in any language you like.</p>
        {d.outlet === 'all' && <div className="max-w-xs"><Field label="Outlet"><Select value={at} disabled={on} onChange={e => setPick(e.target.value)}>{d.outlets.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></Field></div>}
        <div className="flex flex-wrap items-center gap-2">
          {on ? <Button look="danger" onClick={() => rec.current?.stop()} icon={<StopIcon weight="fill" className="size-5" />}>Stop and save</Button>
            : <Button look="primary" busy={!!a.busy} onClick={() => void start()} icon={<MicrophoneIcon weight="fill" className="size-5" />}>Record a note</Button>}
          {on ? <p role="status" className="px-3 text-ink-2">Recording, {plural(left, 'second')} left</p> : <Button disabled={!!a.busy} onClick={() => void save({ outlet: at })}>Try a sample note</Button>}
        </div>
        <Problem>{a.error ?? error}</Problem>
      </Panel>
      {!boards && !error && <Loading rows={2} />}
      {boards?.map(b => { const list = <Panel key={b.outlet}>{b.notes.length ? b.notes.map(n => <Note key={n.id} n={n} />) : <Empty title="No notes yet" />}</Panel>
        return d.outlet === 'all' ? <Section key={b.outlet} title={b.name}>{list}</Section> : list })}
    </div>
  </>
}

const Note = ({ n }: { n: Handover }) => <article className="grid gap-3 border-t border-line p-5 first:border-t-0">
  <div className="flex items-center justify-between gap-3"><p className="text-sm text-ink-2">{n.by}, {clock(n.at)}</p>{n.sample && <Tag>Sample</Tag>}</div>
  <ul className="grid list-disc gap-1 pl-5 marker:text-ink-2">{n.lines.map((x, i) => <li key={i} className="text-pretty">{x}</li>)}</ul></article>
