import { CircleNotchIcon, PauseIcon, PlayIcon } from '@phosphor-icons/react'
import { useContext, useEffect } from 'react'
import { recording } from '@/lib/api'
import { cn, mmss } from '@/lib/format'
import { SessionContext, type Session } from '@/lib/session'
import { play, stop, useSound } from '@/lib/sound'
import type { Lang } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Problem } from './base'

export interface Clip { id: string; lang: Lang; title: string; lines: string[] }
/** The recording changes with its words, so they are part of its name. */
export const clipKey = (c: Clip) => [c.id, c.lang, c.title, ...c.lines].join('|')
export const clipFrom = (s: Session, c: Clip) => () => recording('studio/clip', { id: c.id, lang: c.lang }, s.token)

/** A brief that reads itself aloud. The line being spoken is the dark one, and tapping a line plays from there. */
export function Listen({ clip, ends, secs, words, size, onEnd, open = true }: { clip: Clip; ends: number[] | null | undefined; secs: number; words: Lang; size?: 'big'; onEnd?: () => void; open?: boolean }) {
  const { s, d } = useContext(SessionContext)!, sound = useSound(), w = WORDS[words], key = clipKey(clip), mine = sound.key === key, on = mine && sound.state === 'on', total = ends?.at(-1) ?? secs
  const start = (from?: number) => void play(key, clipFrom(s, clip), { from, end: onEnd }), at = mine ? sound.at : 0
  // The title is read first, so line i ends where the recording's part i + 1 does.
  const line = mine && sound.state !== 'loading' && ends ? ends.findIndex(x => at < x) - 1 : null
  useEffect(() => { if (d.ring) stop() }, [d.ring])
  useEffect(() => stop, [key])
  return <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
    <div className="flex items-center gap-4">
      <Button look="primary" className={size && 'min-w-36'} onClick={() => start()} aria-busy={mine && sound.state === 'loading'} icon={mine && sound.state === 'loading' ? <CircleNotchIcon weight="bold" className="size-5 animate-spin" /> : on ? <PauseIcon weight="fill" className="size-5" /> : <PlayIcon weight="fill" className="size-5" />}>{on ? w.pause : w.listen}</Button>
      <div aria-hidden className="h-1 min-w-0 flex-1 overflow-hidden rounded-full bg-well-2"><div className="h-full origin-left rounded-full bg-ink transition-transform duration-250 ease-linear" style={{ transform: `scaleX(${Math.min(1, at / total)})` }} /></div>
      <span className="text-sm text-ink-2 tabular-nums">{mine && at ? mmss(total - at) : mmss(Math.round(total))}</span>
    </div>
    {sound.failed === key && <Problem>{sound.error}</Problem>}
    {open && <ol lang={clip.lang.slice(0, 2)} className="grid grid-cols-[minmax(0,1fr)] gap-0">{clip.lines.map((x, i) => <li key={i}><button type="button" disabled={!ends} onClick={() => start(ends![i])} aria-current={line === i || undefined} className={cn('press-row -mx-2 w-[calc(100%+1rem)] rounded-xl px-2 py-1.5 text-left text-pretty transition-colors', size && 'text-lg', line !== null && line !== i && 'text-ink-2')}>{x}</button></li>)}</ol>}
  </div>
}
