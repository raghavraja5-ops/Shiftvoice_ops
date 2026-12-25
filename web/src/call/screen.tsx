import { CheckIcon, MicrophoneIcon, MicrophoneSlashIcon, PaperPlaneRightIcon, PhoneDisconnectIcon, PhoneIcon, XIcon } from '@phosphor-icons/react'
import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { cn, hours } from '@/lib/format'
import { SessionContext } from '@/lib/session'
import type { Call, Lang } from '@/lib/types'
import { stationName, WORDS } from '@/lib/words'
import { Mark, Problem } from '@/ui/base'
import { LiveCall, ringing } from './engine'

const Talk = createContext<() => void>(() => {})
export const useTalk = () => useContext(Talk)

/** Rings when ShiftVoice calls this person, and lets them start a call themselves from anywhere. */
export function CallLayer({ children, auto }: { children: ReactNode; auto?: boolean }) {
  const { s, d } = useContext(SessionContext)!
  const [live, setLive] = useState<{ c: LiveCall; ring: Call | null } | null>(null), [gone, setGone] = useState<string | null>(null)
  const ring = d.ring && d.ring.id !== gone && !live ? d.ring : null
  const start = (r: Call | null) => { setLive({ c: new LiveCall(s.token, r?.id), ring: r }); void s.live.load(true) }
  const close = () => { live?.c.hangUp(); setLive(null); setTimeout(() => void s.live.load(true), 400) }
  useEffect(() => () => live?.c.hangUp(), [live])
  return (
    <Talk value={() => start(null)}>
      {children}
      {ring && <Ringing ring={ring} lang={d.me.lang} quiet={!!auto} answer={() => start(ring)} decline={() => { setGone(ring.id); void s.act('reject', { id: ring.id }).catch(() => {}) }} />}
      {live && <InCall c={live.c} ring={live.ring} lang={d.me.lang} close={close} />}
    </Talk>
  )
}

const Stage = ({ children, label }: { children: ReactNode; label: string }) => {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { const was = document.activeElement as HTMLElement | null; box.current?.focus(); document.body.style.overflow = 'hidden'; return () => { document.body.style.overflow = ''; was?.focus?.() } }, [])
  return (
    <div ref={box} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className="enter fixed inset-0 z-80 flex justify-center overflow-clip bg-canvas outline-none">
      <div aria-hidden className="glow absolute inset-x-0 top-0 h-[70%]" />
      <div className="pt-safe relative flex h-full w-full max-w-lg flex-col px-5 pb-[calc(1.5rem+env(safe-area-inset-bottom))]">{children}</div>
    </div>
  )
}
const what = (r: Call, lang: Lang) => r.shift && { title: `${stationName(lang, r.shift.station, r.shift.name)}`, time: hours(r.shift) }

function Ringing({ ring, lang, quiet, answer, decline }: { ring: Call; lang: Lang; quiet: boolean; answer: () => void; decline: () => void }) {
  const w = WORDS[lang], about = what(ring, lang)
  useEffect(() => quiet ? undefined : ringing(), [quiet])
  return (
    <Stage label={`ShiftVoice ${w.calling}`}>
      <div className="flex flex-1 flex-col items-center justify-center gap-7 text-center">
        <span className="ring-pulse relative grid size-28 place-items-center rounded-full bg-surface shadow-float"><Mark className="size-14" /></span>
        <div className="grid gap-2"><h1 className="text-3xl">ShiftVoice</h1><p className="text-lg text-ink-2">{w.calling}</p></div>
        {about && <div className="rounded-3xl bg-surface/80 px-6 py-4 shadow-card"><p className="text-lg font-medium">{about.title}</p><p className="text-ink-2">{ring.shift!.label === 'tomorrow' ? w.tomorrow : ring.shift!.label === 'today' ? w.today : ring.shift!.label}, {about.time}</p></div>}
      </div>
      <div className="mx-auto flex w-full max-w-xs justify-between pb-6">
        <Round label={w.decline} onClick={decline} className="bg-bad text-canvas"><PhoneDisconnectIcon weight="fill" className="size-8" /></Round>
        <Round label={w.answer} onClick={answer} className="bg-go text-canvas"><PhoneIcon weight="fill" className="size-8" /></Round>
      </div>
    </Stage>
  )
}
const Round = ({ label, className, children, onClick }: { label: string; className: string; children: ReactNode; onClick: () => void }) => (
  <button type="button" onClick={onClick} className="press grid justify-items-center gap-2 text-sm font-medium"><span className={cn('grid size-18 place-items-center rounded-full shadow-float', className)}>{children}</span>{label}</button>
)

function InCall({ c, ring, lang, close }: { c: LiveCall; ring: Call | null; lang: Lang; close: () => void }) {
  const v = useSyncExternalStore(c.subscribe, c.get), w = WORDS[lang], about = ring && what(ring, lang)
  const orb = useRef<HTMLDivElement>(null), list = useRef<HTMLDivElement>(null), [text, setText] = useState('')
  useEffect(() => {
    let f = 0, shown = 0
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const draw = () => { shown += (c.level() - shown) * 0.25; orb.current?.style.setProperty('--level', still ? '0' : shown.toFixed(3)); f = requestAnimationFrame(draw) }
    draw()
    return () => cancelAnimationFrame(f)
  }, [c])
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [v.lines, v.hearing, v.card])
  useEffect(() => { if (v.phase === 'ended' && !v.error) { const t = setTimeout(close, 1800); return () => clearTimeout(t) } }, [v.phase]) // eslint-disable-line
  const over = v.phase === 'ended'
  const status = over ? w.ended : !v.mic && v.phase === 'listening' ? w.noMic : v.muted && v.phase === 'listening' ? w.mute : w[v.phase as 'listening']
  return (
    <Stage label="ShiftVoice">
      <header className="flex items-center gap-4 pt-5">
        <div ref={orb} aria-hidden className={cn('orb size-16 shrink-0', v.phase === 'thinking' && 'orb-think', over && 'opacity-40')} />
        <div className="min-w-0 flex-1"><p className="font-medium">{about ? `${about.title}, ${about.time}` : 'ShiftVoice'}</p><p role="status" className="text-sm text-ink-2">{status}</p></div>
      </header>
      <div ref={list} className="no-bar -mx-2 mt-5 flex min-h-0 flex-1 flex-col overflow-y-auto px-2">
        <div className="mt-auto grid gap-3 py-2">
          {v.lines.map((l, i) => <p key={i} className={cn('enter max-w-[88%] text-pretty', l.who === 'bot' ? 'text-xl leading-snug' : 'justify-self-end rounded-3xl rounded-br-lg bg-surface px-4 py-2.5 shadow-card', l.who === 'bot' && i < v.lines.length - 2 && 'text-ink-2')}>{l.text}</p>)}
          {v.hearing && <p className="max-w-[88%] justify-self-end rounded-3xl rounded-br-lg bg-surface/60 px-4 py-2.5 text-ink-2">{v.hearing}</p>}
        </div>
      </div>
      {v.card && (
        <div className={cn('enter mt-3 flex items-center gap-3 rounded-[1.75rem] p-4 pl-5', v.card.state === 'saved' ? 'bg-ink text-canvas' : 'bg-surface shadow-float')}>
          <div className="min-w-0 flex-1"><p className="font-medium">{v.card.title}</p><p className={cn('text-sm', v.card.state === 'saved' ? 'text-canvas/70' : 'text-ink-2')}>{v.card.detail}</p></div>
          {v.card.state === 'saved' ? <span className="inline-flex items-center gap-1.5 text-sm font-medium"><CheckIcon weight="bold" className="size-4 text-mint" />{w.saved}</span>
            : !over && <button type="button" onClick={c.yes} className="press h-11 shrink-0 rounded-2xl bg-ink px-4 text-sm font-medium text-canvas hover:bg-ink-hover">{w.yes}</button>}
        </div>
      )}
      <Problem className="mt-3">{v.error}</Problem>
      {over ? <button type="button" onClick={close} className="press mt-4 h-13 rounded-[1.25rem] border-[1.5px] border-ink font-medium">OK</button> : (
        <form className="mt-4 flex items-center gap-2" onSubmit={e => { e.preventDefault(); const t = text.trim(); if (t) { c.type(t); setText('') } }}>
          <button type="button" onClick={c.mute} aria-pressed={v.muted} disabled={!v.mic} aria-label={v.muted ? w.unmute : w.mute} className={cn('press grid size-13 shrink-0 place-items-center rounded-full bg-surface shadow-card disabled:opacity-40', v.muted && 'bg-ink text-canvas')}>{v.muted || !v.mic ? <MicrophoneSlashIcon className="size-6" /> : <MicrophoneIcon className="size-6" />}</button>
          <div className="relative min-w-0 flex-1"><input value={text} onChange={e => setText(e.target.value)} placeholder={w.type} aria-label={w.type} maxLength={300} enterKeyHint="send" autoComplete="off" className="h-13 w-full rounded-full bg-surface pr-12 pl-5 shadow-card placeholder:text-ink-2" />
            {text.trim() && <button type="submit" aria-label={w.send} className="press absolute top-1.5 right-1.5 grid size-10 place-items-center rounded-full bg-ink text-canvas"><PaperPlaneRightIcon weight="fill" className="size-4.5" /></button>}</div>
          <button type="button" onClick={close} aria-label={w.end} className="press grid size-13 shrink-0 place-items-center rounded-full bg-bad text-canvas"><XIcon weight="bold" className="size-6" /></button>
        </form>
      )}
    </Stage>
  )
}
