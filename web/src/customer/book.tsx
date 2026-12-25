import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { CaretLeftIcon } from '@phosphor-icons/react'
import { Link } from 'wouter'
import { api } from '@/lib/api'
import { useQueue } from '@/lib/live'
import { speak, useTalk } from '@/lib/voice'
import { Bubble, Typing } from '@/staff/ask'
import { Button, Empty, IconButton, Panel, Problem } from '@/ui/base'
import { Composer } from '@/ui/talk'

type Card = { kind: 'pick'; options: string[] } | { kind: 'confirm' | 'booked'; party: number; when: string; outlet: string; name: string; phone?: string; table?: string }
interface Line { who: string; text: string; card?: Card | null }
interface Reply { log: Line[]; voice: string | null }

export function BookPage({ r }: { r: string }) {
  const [chat, setChat] = useState<string | null>(null), [log, setLog] = useState<Line[]>([]), [failed, setFailed] = useState<string | null>(null)
  const q = useQueue(), end = useRef<HTMLDivElement>(null)
  const [micError, setMicError] = useState<string | null>(null)
  const begun = useRef(false)
  useEffect(() => { if (begun.current) return; begun.current = true; api<{ chat: string; log: Line[] }>('guest/start', { r }).then(d => { setChat(d!.chat); setLog(d!.log) }, e => setFailed(e.message)) }, [r])
  const add = (l: Line) => setLog(x => [...x, l])
  const send = async (what: string | Blob) => {
    setMicError(null)
    const mine: Line = { who: 'guest', text: typeof what === 'string' ? what : '' }
    if (typeof what === 'string') add(mine)
    const ok = await q.push(async () => {
      const f = new FormData(); f.append('r', r); f.append('chat', chat!)
      if (typeof what === 'string') f.append('text', what); else f.append('audio', what, 'talk')
      const d = (await api<Reply>('guest/say', f))!
      if (typeof what !== 'string') speak(d.voice)
      setLog(d.log)
    })
    if (!ok && typeof what === 'string') setLog(x => x.filter(l => l !== mine))
    return ok
  }
  const choose = (n: number, label: string) => { add({ who: 'guest', text: label }); return q.push(async () => { setLog((await api<Reply>('guest/say', { r, chat, choice: n }))!.log) }) }
  const talk = useTalk(async clip => { await send(clip) }, setMicError)
  useLayoutEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [log.length, q.busy])
  if (failed) return <Empty title="Can’t open bookings">{failed}</Empty>
  return (
    <div className="mx-auto flex h-dvh max-w-xl flex-col">
      <header className="pt-safe"><div className="flex h-15 items-center gap-1 px-2"><IconButton label="Back to the menu" render={<Link href={`/menu/${r}`} />} nativeButton={false}><CaretLeftIcon weight="bold" className="size-5" /></IconButton><h1 className="font-semibold">Book a table</h1></div></header>
      <main role="log" aria-label="Conversation" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4"><div className="grid gap-3 pt-2 pb-6">
        {log.map((l, i) => l.who === 'guest' ? <Bubble key={i} me>{l.text}</Bubble> : <Bubble key={i} className="grid gap-3"><p>{l.text}</p>{l.card && <GuestCard card={l.card} last={i === log.length - 1 && !q.busy} choose={choose} />}</Bubble>)}
        {q.busy && <Typing />}<div ref={end} /></div></main>
      <footer className="pb-safe grid gap-2 px-4 pt-2"><Problem className="px-2">{q.error ?? micError}</Problem><Composer talk={talk} placeholder="Table for four tonight at 8" holdLabel="Hold to talk" onSend={send} /></footer>
    </div>
  )
}

function GuestCard({ card, last, choose }: { card: Card; last: boolean; choose: (n: number, label: string) => void }) {
  if (card.kind === 'pick') return last && <div className="flex flex-wrap gap-2">{card.options.map((o, i) => <Button key={o} onClick={() => choose(i, o)}>{o}</Button>)}</div>
  return (
    <Panel className="w-72 max-w-full p-4"><p className="font-semibold">{card.when}</p><p className="text-sm text-ink-2">Table for {card.party}, {card.outlet}</p><p className="text-sm text-ink-2">{[card.name, card.phone].filter(Boolean).join(', ')}</p>
      {card.kind === 'confirm' && last && <div className="mt-3 flex gap-2"><Button size="sm" look="primary" onClick={() => choose(1, 'Yes, book it')}>Book it</Button><Button size="sm" onClick={() => choose(0, 'Change something')}>Change</Button></div>}</Panel>
  )
}
