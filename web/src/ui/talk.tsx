import { MicrophoneIcon, PaperPlaneRightIcon, StopIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { cn } from '@/lib/format'
import type { useTalk } from '@/lib/voice'
import { IconButton } from './base'

type Talk = ReturnType<typeof useTalk>

/** The microphone. Its ring follows the speaker's own voice, so they can see that they're heard. */
export function Mic({ talk, label, big, className }: { talk: Talk; label: string; big?: boolean; className?: string }) {
  const on = talk.phase === 'listening', busy = talk.phase === 'thinking'
  return (
    <span className={cn('relative grid shrink-0 place-items-center', big ? 'size-24' : 'size-11', className)}>
      <span ref={talk.ring} aria-hidden className={cn('absolute inset-0 rounded-full bg-brand/20 opacity-0 transition-opacity duration-200 [scale:calc(1+var(--level,0)*0.55)]', on && 'opacity-100')} />
      <button type="button" {...talk.bind} disabled={busy} aria-label={label} aria-pressed={on} data-talk
        className={cn('press relative grid size-full touch-none place-items-center rounded-full bg-brand text-on-brand hover:bg-brand-press disabled:bg-fill-strong disabled:text-ink-3', on && 'bg-brand-press')}>
        {busy ? <span aria-hidden className="flex gap-1.5">{[0, 1, 2].map(i => <i key={i} className={cn('animate-pulse rounded-full bg-current', big ? 'size-2.5' : 'size-1.5')} style={{ animationDelay: `${i * 160}ms`, animationDuration: '1s' }} />)}</span>
          : on ? <StopIcon weight="fill" className={big ? 'size-9' : 'size-5'} /> : <MicrophoneIcon weight="fill" className={big ? 'size-10' : 'size-5'} />}
      </button>
    </span>
  )
}

/** Type or talk. The microphone turns into a send button once there is something typed. */
export function Composer({ talk, placeholder, onSend, holdLabel, sendLabel = 'Send' }: { talk: Talk; placeholder: string; onSend: (text: string) => Promise<boolean>; holdLabel: string; sendLabel?: string }) {
  const [text, setText] = useState('')
  // If it couldn't be sent, the words go back in the box.
  const submit = async (t: string) => { setText(''); if (!await onSend(t)) setText(now => now || t) }
  const say = { idle: null, starting: 'Turning on the microphone', listening: 'Listening. Let go to send.', thinking: 'One moment' }[talk.phase]
  return (
    <form onSubmit={e => { e.preventDefault(); const t = text.trim(); if (t) void submit(t) }} className="flex items-center gap-1.5 rounded-full bg-raised p-1.5 pl-4 shadow-float">
      <input value={text} onChange={e => setText(e.target.value)} placeholder={say ?? placeholder} aria-label={placeholder} maxLength={300} enterKeyHint="send" autoComplete="off" disabled={!!say}
        className="h-11 min-w-0 flex-1 bg-transparent text-base placeholder:text-ink-3 focus-visible:outline-none" />
      {text.trim() ? <IconButton type="submit" label={sendLabel} className="bg-brand text-on-brand hover:bg-brand-press hover:text-on-brand"><PaperPlaneRightIcon weight="fill" className="size-5" /></IconButton> : <Mic talk={talk} label={holdLabel} />}
    </form>
  )
}
