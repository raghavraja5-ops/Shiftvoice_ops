import { CheckIcon, MicrophoneIcon, MicrophoneSlashIcon, PaperPlaneRightIcon, PhoneDisconnectIcon, PhoneIcon } from '@phosphor-icons/react'
import { createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useLocation } from 'wouter'
import { cn, hours } from '@/lib/format'
import { SessionContext } from '@/lib/session'
import type { Call, Lang } from '@/lib/types'
import { stationName, WORDS } from '@/lib/words'
import { Button, Problem, tint, Voice } from '@/ui/base'
import { LiveCall, ringing, type Card, type Topic } from './engine'

const Talk = createContext<(topic?: Topic) => void>(() => {})
export const useTalk = () => useContext(Talk)

/** Rings when ShiftVoice calls this person, and lets them start a call themselves from anywhere. */
export function CallLayer({ children, auto }: { children: ReactNode; auto?: boolean }) {
  const { s, d } = useContext(SessionContext)!
  const [live, setLive] = useState<{ c: LiveCall; ring: Call | null } | null>(null), [gone, setGone] = useState<string | null>(null)
  const ring = d.ring && d.ring.id !== gone && !live ? d.ring : null
  const start = useCallback((r: Call | null, topic?: Topic) => { setLive({ c: new LiveCall(s.token, r?.id, topic), ring: r }); void s.live.load(true) }, [s]), talk = useCallback((topic?: Topic) => start(null, topic), [start])
  const [, go] = useLocation()
  const close = () => {
    const x = live?.c.get().card, added = x?.state === 'saved' ? x.person : undefined
    live?.c.hangUp(); setLive(null)
    if (added) go('/team', { state: { added } })
    setTimeout(() => void s.live.load(true), 400)
  }
  useEffect(() => () => live?.c.hangUp(), [live])
  return (
    <Talk value={talk}>
      <div id="app">{children}</div>
      {ring && <Ringing ring={ring} from={d.restaurant} lang={d.me.lang} quiet={!!auto} answer={() => start(ring)} decline={() => { setGone(ring.id); void s.act('reject', { id: ring.id }).catch(() => {}) }} />}
      {live && <InCall c={live.c} ring={live.ring} from={d.restaurant} lang={d.me.lang} close={close} />}
    </Talk>
  )
}

const Stage = ({ children, label }: { children: ReactNode; label: string }) => {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const was = document.activeElement as HTMLElement | null, app = document.getElementById('app')
    app?.setAttribute('inert', ''); box.current?.focus(); document.body.style.overflow = 'hidden'
    return () => { app?.removeAttribute('inert'); document.body.style.overflow = ''; was?.focus?.() }
  }, [])
  return (
    <div ref={box} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className="enter fixed inset-0 z-80 flex justify-center overflow-clip bg-ink text-canvas outline-none">
      <div className="pt-safe relative flex h-full w-full max-w-lg flex-col px-5 pb-[calc(1.25rem+var(--bottom))]">{children}</div>
    </div>
  )
}
const what = (r: Call, lang: Lang) => r.shift && { title: `${stationName(lang, r.shift.station, r.shift.name)}`, time: hours(r.shift) }

function Ringing({ ring, from, lang, quiet, answer, decline }: { ring: Call; from: string; lang: Lang; quiet: boolean; answer: () => void; decline: () => void }) {
  const w = WORDS[lang], about = what(ring, lang)
  useEffect(() => quiet ? undefined : ringing(), [quiet])
  return (
    <Stage label={`${from} ${w.calling}`}>
      <div className="flex flex-1 flex-col justify-center gap-10">
        <Voice className="voice-ring bar-12 h-32 w-auto justify-start" />
        <div className="min-w-0"><h1 className="text-3xl">{from}</h1><p className="mt-1 text-xl text-canvas/70">{w.calling}{ring.by && `, ${w.by.replace('{n}', ring.by)}`}</p></div>
        {about && <div className={cn('rounded-2xl p-5 text-ink', tint(ring.shift!.station))}><p className="text-xl font-medium">{about.title}</p><p>{ring.shift!.label === 'tomorrow' ? w.tomorrow : ring.shift!.label === 'today' ? w.today : ring.shift!.label}, {about.time}</p></div>}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <button type="button" onClick={decline} className={cn(CALL, 'bg-bad')}><PhoneDisconnectIcon weight="fill" className="size-6" />{w.decline}</button>
        <button type="button" onClick={answer} className={cn(CALL, 'bg-canvas text-ink')}><PhoneIcon weight="fill" className="size-6" />{w.answer}</button>
      </div>
    </Stage>
  )
}
const CALL = 'press flex h-14 items-center justify-center gap-2 rounded-xl px-3 font-medium'

function InCall({ c, ring, from, lang, close }: { c: LiveCall; ring: Call | null; from: string; lang: Lang; close: () => void }) {
  const v = useSyncExternalStore(c.subscribe, c.get), w = WORDS[lang], about = ring && what(ring, lang)
  const orb = useRef<HTMLSpanElement>(null), list = useRef<HTMLDivElement>(null), [text, setText] = useState('')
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
    <Stage label={from}>
      <header className="flex items-center gap-4 pt-5 pb-4">
        <Voice ref={orb} className={cn('bar-4 size-14 rounded-2xl bg-canvas text-ink', v.phase === 'thinking' && 'voice-think', over && 'opacity-40')} />
        <div className="min-w-0 flex-1"><p className="font-medium">{about ? `${about.title}, ${about.time}` : from}</p><p role="status" className="text-sm text-canvas/70">{status}</p></div>
      </header>
      {v.readers.length > 0 && <p className="border-t border-canvas/15 py-2 text-xs text-canvas/70">{w.readers.replace('{n}', v.readers.join(', '))}</p>}
      <div ref={list} className="no-bar flex min-h-0 flex-1 flex-col overflow-y-auto border-t border-canvas/15">
        <div className="mt-auto grid gap-4 py-5">
          {v.lines.map((l, i) => <p key={`${i}${l.who}`} className={cn('enter max-w-[88%] text-pretty', l.who === 'bot' ? 'text-xl' : 'justify-self-end rounded-2xl bg-canvas/12 px-4 py-3', l.who === 'bot' && i < v.lines.length - 2 && 'text-canvas/60')}>{l.text}</p>)}
          {v.hearing && <p className="max-w-[88%] justify-self-end rounded-2xl bg-canvas/8 px-4 py-3 text-canvas/70">{v.hearing}</p>}
        </div>
      </div>
      {v.card && (
        <div className={cn('enter mb-3 flex flex-wrap items-center gap-4 rounded-2xl p-5 text-ink', v.card.state === 'saved' ? 'bg-good' : 'bg-canvas')}>
          <div className="min-w-0 flex-1"><p className="font-medium">{v.card.title}</p>{v.card.detail && <p className="text-sm">{v.card.detail}</p>}</div>
          {v.card.fields && <Details card={v.card} />}
          {v.card.state === 'form' ? null : v.card.state === 'saved' ? <span className="inline-flex items-center gap-1 text-sm font-medium"><CheckIcon weight="bold" className="size-4" />{w.saved}</span>
            : !over && <Button size="sm" look="primary" onClick={c.yes}>{w.yes}</Button>}
        </div>
      )}
      {v.error && <Problem className="mb-3 rounded-xl bg-bad-soft px-4 py-3">{v.error}</Problem>}
      {over ? <button type="button" onClick={close} className={cn(CALL, 'bg-canvas text-ink')}>OK</button> : (
        <form className="flex items-center gap-2" onSubmit={e => { e.preventDefault(); const t = text.trim(); if (t) { c.type(t); setText('') } }}>
          <button type="button" onClick={c.mute} aria-pressed={v.muted} disabled={!v.mic} aria-label={v.muted ? w.unmute : w.mute} className={cn(ROUND, 'disabled:opacity-50', v.muted ? 'bg-canvas text-ink' : 'bg-canvas/12')}>{v.muted || !v.mic ? <MicrophoneSlashIcon className="size-6" /> : <MicrophoneIcon className="size-6" />}</button>
          <div className="relative min-w-0 flex-1"><input value={text} onChange={e => setText(e.target.value)} placeholder={w.type} aria-label={w.type} maxLength={300} enterKeyHint="send" autoComplete="off" className="h-14 w-full rounded-xl bg-canvas/12 pr-13 pl-4 text-canvas placeholder:text-canvas/70" />
            {text.trim() && <button type="submit" aria-label={w.send} className="press absolute top-2 right-2 grid size-10 place-items-center rounded-lg bg-canvas text-ink"><PaperPlaneRightIcon weight="fill" className="size-5" /></button>}</div>
          <button type="button" onClick={close} aria-label={w.end} className={cn(ROUND, 'bg-bad')}><PhoneDisconnectIcon weight="fill" className="size-6" /></button>
        </form>
      )}
    </Stage>
  )
}
const ORDER = ['Name', 'Role', 'Station', 'Outlet', 'Language', 'Monthly pay']
/** Someone being added: each detail lands in its place as it's said. */
const Details = ({ card }: { card: Card }) => (
  <dl className="order-last grid w-full grid-cols-2 gap-x-6 gap-y-3 border-t border-ink/15 pt-4 text-sm">
    {[...card.fields!, ...(card.missing ?? []).map((k): [string, string] => [k, ''])].sort((a, b) => ORDER.indexOf(a[0]) - ORDER.indexOf(b[0])).map(([k, x]) => <div key={k}><dt className="text-ink-2">{k}</dt><dd className="flex h-6 items-center text-base font-medium">{x ? <span className="enter block">{x}</span> : <span aria-label="Not said yet" className="block h-px w-10 bg-ink/40" />}</dd></div>)}
  </dl>
)
const ROUND = 'press grid size-14 shrink-0 place-items-center rounded-xl'
