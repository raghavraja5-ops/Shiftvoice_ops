import { Menu } from '@base-ui/react/menu'
import { ALONE } from '@/lib/base'
import { CaretUpDownIcon, CheckIcon, DotsThreeOutlineIcon, WifiSlashIcon } from '@phosphor-icons/react'
import { useContext, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'wouter'
import { useTalk } from '@/call/screen'
import { ChangePin } from '@/auth/pin'
import { cn } from '@/lib/format'
import { useAction, useLive } from '@/lib/live'
import { FRAME, SessionContext, useLead } from '@/lib/session'
import type { Lang } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Avatar, Button, Confirm, Mark, notify, Panel, Row, Sheet, Voice } from '@/ui/base'
import { BAR, MORE, PAGES, type Page } from './pages'

const popup = 'max-h-(--available-height) min-w-60 origin-(--transform-origin) overflow-y-auto rounded-2xl border border-ink/25 bg-canvas p-1 outline-none transition-[opacity,scale] duration-150 ease-out data-ending-style:scale-98 data-ending-style:opacity-0 data-starting-style:scale-98 data-starting-style:opacity-0'
const item = 'flex min-h-11 cursor-default items-center gap-3 rounded-xl px-3 text-sm font-medium outline-none select-none data-highlighted:bg-well'
function Options<T extends string>({ value, options, onChange }: { value: T; options: { id: T; name: string }[]; onChange: (v: T) => void }) {
  return <Menu.RadioGroup value={value} onValueChange={onChange}>{options.map(o => <Menu.RadioItem key={o.id} value={o.id} closeOnClick className={item}><span className="flex-1">{o.name}</span><Menu.RadioItemIndicator><CheckIcon weight="bold" className="size-4" /></Menu.RadioItemIndicator></Menu.RadioItem>)}</Menu.RadioGroup>
}
const Two = ({ top, sub }: { top: string; sub: string }) => <span className="min-w-0 flex-1 text-sm"><span className="block truncate font-medium">{top}</span><span className="block truncate text-ink-2">{sub}</span></span>

function OutletMenu() {
  const { s, d } = useLead(), text = <Two top={d.restaurant} sub={d.outlets.find(o => o.id === d.outlet)?.name ?? 'All outlets'} />
  if (d.outlets.length < 2) return <div className="flex min-w-0 items-center gap-3 lg:p-2"><Mark />{text}</div>
  return (
    <Menu.Root>
      <Menu.Trigger className="press -m-2 flex min-w-0 items-center gap-3 rounded-2xl p-2 pr-3 text-left hover:bg-well lg:m-0"><Mark />{text}<CaretUpDownIcon weight="bold" className="size-4 shrink-0 text-ink-2" /></Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align="start" className="z-50"><Menu.Popup className={popup}><Options value={d.outlet} options={[{ id: 'all', name: 'All outlets' }, ...d.outlets]} onChange={v => void s.pick(v)} /></Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

export function AccountMenu({ wide, leave }: { wide?: boolean; leave: () => void }) {
  const { s, d } = useContext(SessionContext)!, a = useAction(), [pin, setPin] = useState(false), [again, setAgain] = useState(false)
  const w = WORDS[d.me.role === 'staff' ? d.me.lang : 'en-IN']
  return <>
    <Menu.Root>
      <Menu.Trigger aria-label={`${d.me.name}, ${d.me.role_name}. Account`} className={cn('press flex items-center gap-3 rounded-2xl', wide ? 'w-full p-2 text-left hover:bg-well' : '-m-2 p-2')}>
        <Avatar name={d.me.name} className="bg-well-2" />{wide && <Two top={d.me.name} sub={d.me.role_name} />}
      </Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align={wide ? 'start' : 'end'} className="z-50"><Menu.Popup className={popup}>
        {d.me.sign_in && <><p className="px-3 pt-2 text-sm font-medium">{d.me.sign_in}</p><p className="px-3 pb-2 text-xs text-ink-2">{d.restaurant}</p><Menu.Separator className="mx-3 my-1 h-px bg-line" /></>}
        <Menu.Group><Menu.GroupLabel className="px-3 pt-2 pb-1 text-xs font-medium text-ink-2">{w.lang}</Menu.GroupLabel>
          <Options value={d.me.lang} options={(Object.keys(d.langs) as Lang[]).map(id => ({ id, name: d.langs[id] }))} onChange={lang => void s.post('lang', { lang }).catch(e => notify(e.message))} /></Menu.Group>
        {!FRAME && <><Menu.Separator className="mx-3 my-1 h-px bg-line" />
          {!ALONE && d.me.role !== 'staff' && <Menu.Item className={item} onClick={() => location.assign('/console')}>Back to Full ShiftVoice OS</Menu.Item>}
          {d.me.sign_in && !d.me.sample && <Menu.Item className={item} onClick={() => setPin(true)}>{w.changePin}</Menu.Item>}
          {d.me.sample && d.me.role === 'owner' && <Menu.Item className={item} onClick={() => setAgain(true)}>Start the sample again</Menu.Item>}
          <Menu.Item className={item} onClick={leave}>{w.signOut}</Menu.Item></>}
      </Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
    <ChangePin open={pin} onClose={() => setPin(false)} />
    <Confirm look="primary" open={again} onClose={() => setAgain(false)} title="Start the sample again?" note={`${d.restaurant} goes back to how it began, for everyone signed in to it.`} yes="Start again" busy={!!a.busy} error={a.error} onYes={() => void a.run('f', () => s.post('fresh', {})).then(ok => ok && setAgain(false))} />
  </>
}

export function Offline() {
  const { s } = useContext(SessionContext)!
  if (!useLive(s.live).offline) return null
  return <div role="status" className="enter flex items-center justify-center gap-2 bg-ink px-4 py-2 text-sm font-medium text-canvas"><WifiSlashIcon weight="bold" className="size-4" />No internet. Showing the last update.</div>
}

const Waiting = ({ n, className }: { n: number; className?: string }) => n > 0 && <span className={cn('grid h-5 min-w-5 place-items-center rounded-lg bg-ink px-1 text-xs font-medium text-canvas', className)}><span className="sr-only">Waiting: </span>{n}</span>
const TAB = 'press relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0 text-xs font-medium'
const Tab = ({ t, on, n }: { t: Page; on: boolean; n: number }) => (
  <Link href={t.to} aria-current={on ? 'page' : undefined} className={cn(TAB, on ? 'text-ink' : 'text-ink-2')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-6" />{t.name}<Waiting n={n} className="absolute top-1.5 left-[calc(50%+0.375rem)]" /></Link>
)

export function Shell({ children, leave }: { children: ReactNode; leave: () => void }) {
  const { d } = useLead(), [at, go] = useLocation(), talk = useTalk(), [more, setMore] = useState(false)
  const todo = d.covers.filter(c => c.state === 'manager').length + d.unreached.length + d.advances.length + d.notes.length + (d.me.role === 'owner' ? d.asks.length : 0)
  const out = d.kitchen.reduce((n, k) => n + k.out.length, 0), claims = d.kitchen.filter(k => k.claim).length
  const n = (t: Page) => t.to === '/' ? todo : t.to === '/kitchen' ? out : t.to === '/deliveries' ? claims : 0
  return (
    <div className="min-h-dvh lg:pl-60">
      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col bg-soft px-3 pt-[calc(0.75rem+var(--top))] pb-[calc(0.75rem+var(--bottom))] lg:flex">
        <OutletMenu />
        <nav aria-label="Main" className="mt-6 grid gap-1">{PAGES.map(t => { const on = at === t.to; return (
          <Link key={t.to} href={t.to} aria-current={on ? 'page' : undefined} className={cn('press flex h-10 items-center gap-3 rounded-xl px-4 text-sm font-medium', on ? 'bg-well-2' : 'text-ink-2 hover:bg-well hover:text-ink')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-5" /><span className="flex-1">{t.name}</span><Waiting n={n(t)} /></Link>) })}</nav>
        <div className="mt-auto grid gap-3"><Button look="primary" size="call" onClick={() => talk()} icon={<Voice className="-ml-2" />}>Talk</Button><AccountMenu wide leave={leave} /></div>
      </aside>
      <header className="pt-safe sticky top-0 z-20 border-b border-line bg-canvas lg:hidden"><div className="flex h-16 items-center justify-between gap-4 px-4"><OutletMenu /><AccountMenu leave={leave} /></div><Offline /></header>
      <div className="hidden lg:block"><Offline /></div>
      <main className="mx-auto w-full max-w-6xl px-4 pt-6 pb-[calc(7rem+var(--bottom))] lg:px-10 lg:pt-[calc(2.5rem+var(--top))] lg:pb-16">{children}</main>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-canvas pb-[var(--bottom)] lg:hidden"><div className="mx-auto flex h-18 max-w-lg items-stretch px-2">
        {BAR.slice(0, 2).map(t => <Tab key={t.to} t={t} on={at === t.to} n={n(t)} />)}
        <button type="button" onClick={() => talk()} aria-label="Talk to ShiftVoice" className="press mx-1 my-auto grid size-14 shrink-0 place-items-center rounded-xl bg-ink text-canvas"><Voice className="size-11 bar-4" /></button>
        <Tab t={BAR[2]} on={at === BAR[2].to} n={n(BAR[2])} />
        <button type="button" onClick={() => setMore(true)} aria-haspopup="dialog" className={cn(TAB, MORE.some(t => t.to === at) ? 'text-ink' : 'text-ink-2')}><DotsThreeOutlineIcon weight={MORE.some(t => t.to === at) ? 'fill' : 'regular'} className="size-6" />More<Waiting n={claims} className="absolute top-1.5 left-[calc(50%+0.375rem)]" /></button>
      </div></nav>
      <Sheet open={more} onClose={() => setMore(false)} title="More"><Panel>{MORE.map(t => <Row key={t.to} onClick={() => { setMore(false); go(t.to) }} lead={<t.Icon className="size-6" />} title={t.name}><Waiting n={n(t)} /></Row>)}</Panel></Sheet>
    </div>
  )
}
