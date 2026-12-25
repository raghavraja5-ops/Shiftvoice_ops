import { useLayoutEffect, useRef, useState } from 'react'
import { cn } from '@/lib/format'
import { useAction, useQueue } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { Message } from '@/lib/types'
import { useTalk } from '@/lib/voice'
import { Badge, Button, Problem } from '@/ui/base'
import { Composer } from '@/ui/talk'

const TRY = {
  owner: ['How’s tonight?', 'What ran out today?', 'Take dishes off delivery at 3 plates'],
  manager: ['How’s tonight?', 'What’s waiting on me?', 'Mutton is finished'],
  counter: ['What’s still on Swiggy?', 'Which orders need a change?', 'Is paneer tikka available?'],
  waiter: ['What’s finished?', 'Is mutton biryani available?', 'What can I offer instead of ghee roast?'],
  cook: [],
}

export const Bubble = ({ me, children, className }: { me?: boolean; children: React.ReactNode; className?: string }) =>
  <div className={cn('enter max-w-[85%] text-base whitespace-pre-line', me ? 'justify-self-end rounded-3xl rounded-br-lg bg-brand-soft px-4 py-2.5' : 'justify-self-start py-1', className)}>{children}</div>
export const Typing = () => <div role="status" aria-label="Thinking" className="enter flex h-8 items-center gap-1.5">{[0, 1, 2].map(i => <i key={i} className="size-2 animate-pulse rounded-full bg-ink-3" style={{ animationDelay: `${i * 160}ms`, animationDuration: '1s' }} />)}</div>

export function AskPage() {
  const { s, d } = useSession()
  const q = useQueue(), end = useRef<HTMLDivElement>(null)
  const [pending, setPending] = useState<string[]>([])
  const send = async (what: string | Blob) => {
    setMicError(null)
    if (typeof what === 'string') setPending(p => [...p, what])
    const ok = await q.push(() => s.say(what))
    if (typeof what === 'string') setPending(p => p.slice(1))
    return ok
  }
  const [micError, setMicError] = useState<string | null>(null)
  const talk = useTalk(async clip => { await send(clip) }, setMicError)
  const last = d.chat.at(-1)?.id
  useLayoutEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [last, pending.length, q.busy])
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-8.25rem-env(safe-area-inset-bottom)-env(safe-area-inset-top))] max-w-2xl flex-col lg:min-h-[calc(100dvh-2.5rem)]">
      <h1 className="sr-only">Ask</h1>
      <div className="flex-1 pb-6">
        {!d.chat.length && !pending.length ? (
          <div className="grid gap-5 pt-[12dvh]">
            <p className="text-2xl font-semibold text-balance">Hi {d.me.name}. What do you need?</p>
            <div className="grid justify-items-start gap-2">{TRY[d.me.role].map(t => <Button key={t} className="h-auto min-h-11 py-2 text-left font-medium whitespace-normal" onClick={() => void send(t)}>{t}</Button>)}</div>
          </div>
        ) : <div role="log" aria-label="Conversation" className="grid gap-3 pt-2">{d.chat.map(m => <Line key={m.id} m={m} />)}{pending.map((t, i) => <Bubble key={i + t} me>{t}</Bubble>)}{q.busy && <Typing />}</div>}
        <div ref={end} className="scroll-mb-40" />
      </div>
      <div className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom))] z-10 grid gap-2 bg-canvas pt-2 pb-3 lg:bottom-0 lg:pb-6">
        <Problem className="px-2">{q.error ?? micError}</Problem>
        <Composer talk={talk} placeholder="Ask or tell ShiftVoice" holdLabel="Hold to talk" onSend={send} />
      </div>
    </div>
  )
}

function Line({ m }: { m: Message }) {
  const { s } = useSession()
  const a = useAction(), c = m.card
  if (m.me) return <Bubble me>{m.text}</Bubble>
  return (
    <Bubble className="grid gap-3">
      {m.text && <p>{m.text}</p>}
      {c?.kind === 'ask' && c.open && <div className="flex flex-wrap gap-2">{c.options.map(o => <Button key={o.id} busy={a.busy === String(o.id)} onClick={() => a.run(String(o.id), () => s.act('choice', { choice: o.id }))}>{o.label}</Button>)}</div>}
      {c?.kind === 'rule' && <div className="grid gap-3 rounded-2xl bg-surface p-4 shadow-card"><p className="font-medium">{c.text}</p>{c.state === 'open' ? <div className="flex gap-2"><Button size="sm" look="primary" busy={a.busy === 'on'} onClick={() => a.run('on', () => s.act('rule', { id: c.id, on: true }))}>Turn on</Button><Button size="sm" look="plain" busy={a.busy === 'off'} onClick={() => a.run('off', () => s.act('rule', { id: c.id, on: false }))}>Not now</Button></div> : <Badge tone={c.state === 'on' ? 'good' : 'quiet'} className="justify-self-start">{c.state === 'on' ? 'On' : 'Not used'}</Badge>}</div>}
      <Problem>{a.error}</Problem>
    </Bubble>
  )
}
