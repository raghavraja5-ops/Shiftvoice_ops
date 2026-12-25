import { CheckCircleIcon, CircleDashedIcon, KeyboardIcon, ListBulletsIcon } from '@phosphor-icons/react'
import { useState } from 'react'
import { clock, cn, mmss } from '@/lib/format'
import { useAction, useNow, useQueue } from '@/lib/live'
import { useSession, type Reply } from '@/lib/session'
import type { CheckCard, Stop } from '@/lib/types'
import { useTalk } from '@/lib/voice'
import { SAYINGS, WORDS } from '@/lib/words'
import { Button, IconButton, inputClass, Panel, Problem, Section, Sheet } from '@/ui/base'
import { Mic } from '@/ui/talk'
import { AccountMenu, Offline, OutletMenu } from './shell'
import { DishList, DishSheet } from './stock'

/** The cook's whole app: one button, and what it did. */
export function CookPage({ leave }: { leave: () => void }) {
  const { s, d } = useSession()
  const w = WORDS[d.me.lang], a = useAction(), q = useQueue()
  const [reply, setReply] = useState<{ heard?: string; text: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [menu, setMenu] = useState(false), [typing, setTyping] = useState(false), [dish, setDish] = useState<string | null>(null)
  const show = (r: Reply) => setReply(r)
  const send = async (what: string | Blob) => { setError(null); a.clear(); await q.push(async () => show(await s.say(what))) }
  const talk = useTalk(send, setError)
  const now = useNow()
  const fresh = d.stops.filter(x => x.undo_until && x.undo_until > now), rest = d.stops.filter(x => !fresh.includes(x))
  const checks = d.todo.filter(t => t.kind === 'check')
  const last = d.chat.at(-1), ask = last?.card?.kind === 'ask' && last.card.open ? last.card : null
  const dishes = d.menu[d.outlet] ?? [], picked = dishes.find(x => x.id === dish) ?? null
  const idle = !reply && !d.stops.length && !checks.length
  const phase = q.busy ? 'thinking' : talk.phase
  return (
    <div lang={d.me.lang} className="mx-auto flex h-dvh max-w-xl flex-col">
      <header className="pt-safe shrink-0"><div className="flex h-15 items-center justify-between gap-3 px-3"><OutletMenu /><AccountMenu leave={leave} /></div><Offline /></header>
      <main className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-6">
        <div className={cn('grid min-h-full gap-6 pt-2', idle ? 'content-center text-center' : 'content-start')}>
          <div aria-live="polite" className="grid gap-3 px-1">
            {reply ? <div key={reply.text + reply.heard} className="enter grid gap-1">{reply.heard && <p className="text-sm text-ink-2">{w.said}: “{reply.heard}”</p>}<h1 className="text-2xl font-semibold">{reply.text}</h1></div>
              : <div className="grid gap-1"><h1 className={cn('font-semibold', idle ? 'text-3xl' : 'text-2xl')}>{w.ask}</h1><p className="text-ink-2">{w.hint}</p></div>}
            {ask && <div className="flex flex-wrap gap-2">{ask.options.map(o => <Button key={o.id} size="lg" busy={a.busy === String(o.id)} onClick={() => a.run(String(o.id), async () => show(await s.act('choice', { choice: o.id }, true)))}>{o.label}</Button>)}</div>}
            {idle && <ul className="mt-4 grid gap-2 text-lg text-ink-2">{SAYINGS[d.me.lang].map(x => <li key={x}>“{x}”</li>)}</ul>}
          </div>
          {checks.map(c => <Check key={c.id} c={c} />)}
          {fresh.map(x => <Fresh key={x.id} x={x} left={x.undo_until! - now} done={show} />)}
          {rest.length > 0 && <Section title={w.now}><Panel>{rest.map(x => <Off key={x.id} x={x} done={show} />)}</Panel></Section>}
        </div>
      </main>
      <footer className="pb-safe shrink-0 px-4 pt-2">
        <Problem className="mb-3 justify-center text-center">{error ?? q.error ?? a.error}</Problem>
        <div className="flex items-center justify-around">
          <IconButton label={w.list} className="size-13 bg-surface shadow-card" onClick={() => setMenu(true)}><ListBulletsIcon weight="bold" className="size-6" /></IconButton>
          <Mic big talk={talk} label={w.hold} />
          <IconButton label={w.type} className="size-13 bg-surface shadow-card" onClick={() => setTyping(true)}><KeyboardIcon weight="bold" className="size-6" /></IconButton>
        </div>
        <p aria-live="polite" className="mt-2 text-center text-sm font-semibold text-ink-2">{phase === 'listening' ? w.listen : phase === 'thinking' ? w.think : w.hold}</p>
      </footer>
      <Sheet open={menu} onClose={() => setMenu(false)} title={w.list}><div className="grid gap-5"><DishList dishes={dishes} find="" onPick={x => { setMenu(false); setDish(x.id) }} /></div></Sheet>
      <DishSheet x={picked} outlet={d.outlet} onClose={() => setDish(null)} done={text => setReply({ text })} />
      <TypeSheet open={typing} title={w.type} onClose={() => setTyping(false)} send={t => { setTyping(false); void send(t) }} />
    </div>
  )
}

function TypeSheet({ open, onClose, title, send }: { open: boolean; onClose: () => void; title: string; send: (t: string) => void }) {
  const { d } = useSession()
  const [text, setText] = useState('')
  return <Sheet open={open} onClose={onClose} title={title}><form className="grid gap-3" onSubmit={e => { e.preventDefault(); if (text.trim()) { send(text.trim()); setText('') } }}><input autoFocus value={text} onChange={e => setText(e.target.value)} aria-label={title} placeholder={SAYINGS[d.me.lang][0]} maxLength={300} enterKeyHint="send" className={inputClass} /><Button type="submit" look="primary" size="lg" disabled={!text.trim()}>{WORDS[d.me.lang].send}</Button></form></Sheet>
}

function Told({ x }: { x: Stop }) {
  const { d } = useSession(), w = WORDS[d.me.lang]
  const names: Record<string, string> = { 'Waiters and bookings': w.staff, 'Online menu': w.online }
  return <ul className="grid gap-2">{x.told.map(t => <li key={t.to} className="flex items-center gap-2.5 text-sm">{t.done ? <CheckCircleIcon weight="fill" className="size-5 text-brand-ink" aria-label="Done" /> : <CircleDashedIcon weight="bold" className="size-5 text-warn" aria-label="Waiting" />}<span className="flex-1 font-medium">{names[t.to] ?? t.to}</span>{t.done && <span className="text-ink-2 tabular-nums">{clock(t.done)}</span>}</li>)}</ul>
}

function Fresh({ x, left, done }: { x: Stop; left: number; done: (r: Reply) => void }) {
  const { s, d } = useSession(), w = WORDS[d.me.lang], a = useAction()
  return (
    <Panel className="enter grid gap-4 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0"><p className="text-lg font-semibold">{x.name}{x.mode === 'low' && ` · ${x.left} ${w.low}`}</p>{(x.dishes.length > 1 || x.dishes[0] !== x.name) && <p className="text-sm text-ink-2">{x.dishes.join(', ')}</p>}</div>
        <Button busy={!!a.busy} onClick={() => a.run('u', async () => done(await s.act('undo', { id: x.id }, true)))}>{w.undo}<span className="font-medium text-ink-2 tabular-nums">{mmss(left)}</span></Button>
      </div>
      <Told x={x} /><Problem>{a.error}</Problem>
    </Panel>
  )
}

function Off({ x, done }: { x: Stop; done: (r: Reply) => void }) {
  const { s, d } = useSession(), w = WORDS[d.me.lang], a = useAction()
  const waiting = x.told.filter(t => !t.done).map(t => t.to)
  return (
    <div className="grid gap-2 border-t border-line px-4 py-3 first:border-0">
      <div className="flex items-center gap-3"><div className="min-w-0 flex-1"><p className="font-semibold">{x.name}{x.mode === 'low' && ` · ${x.left} ${w.low}`}</p><p className="text-sm text-ink-2 tabular-nums">{x.until ? `${w.until} ${clock(x.until)}` : clock(x.at)}{waiting.length > 0 && <span className="text-warn"> · {waiting.join(', ')}…</span>}</p></div>
        <Button busy={!!a.busy} onClick={() => a.run('b', async () => done(await s.act('report', { action: 'back', item: x.item }, true)))}>{w.back}</Button></div>
      <Problem>{a.error}</Problem>
    </div>
  )
}

function Check({ c }: { c: CheckCard }) {
  const { s, d } = useSession(), w = WORDS[d.me.lang], a = useAction()
  const go = (finished: boolean) => a.run(String(finished), () => s.act('check', { id: c.id, finished }))
  return <Panel className="enter grid gap-3 p-4"><div><p className="text-lg font-semibold">{c.name}?</p>{c.by && <p className="text-sm text-ink-2">{c.by} {w.asks}</p>}</div><div className="grid grid-cols-2 gap-2"><Button look="primary" busy={a.busy === 'true'} onClick={() => go(true)}>{w.yes}</Button><Button busy={a.busy === 'false'} onClick={() => go(false)}>{w.no}</Button></div><Problem>{a.error}</Problem></Panel>
}
