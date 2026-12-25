import { Menu } from '@base-ui/react/menu'
import { CalendarDotsIcon, CaretUpDownIcon, CheckIcon, HouseIcon, PhoneIcon, SlidersHorizontalIcon, UsersThreeIcon, WalletIcon, WifiSlashIcon } from '@phosphor-icons/react'
import { useContext, type ReactNode } from 'react'
import { Link, useLocation } from 'wouter'
import { useTalk } from '@/call/screen'
import { cn } from '@/lib/format'
import { useLive } from '@/lib/live'
import { SessionContext, useLead } from '@/lib/session'
import type { Lang } from '@/lib/types'
import { Avatar, Mark, notify } from '@/ui/base'

const NAV = [
  { to: '/', name: 'Home', Icon: HouseIcon }, { to: '/schedule', name: 'Schedule', Icon: CalendarDotsIcon }, { to: '/pay', name: 'Pay', Icon: WalletIcon },
  { to: '/calls', name: 'Calls', Icon: PhoneIcon }, { to: '/team', name: 'Team', Icon: UsersThreeIcon }, { to: '/limits', name: 'Limits', Icon: SlidersHorizontalIcon },
]
const PHONE = ['/', '/schedule', '/pay', '/team']

export const popup = 'z-50 max-h-(--available-height) min-w-56 origin-(--transform-origin) overflow-y-auto rounded-3xl bg-surface p-2 shadow-float outline-none transition-[opacity,scale] duration-150 ease-out data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0'
export const item = 'flex min-h-11 cursor-default items-center gap-3 rounded-2xl px-3 text-sm font-medium outline-none select-none data-highlighted:bg-well'
export function Options<T extends string>({ value, options, onChange }: { value: T; options: { id: T; name: string }[]; onChange: (v: T) => void }) {
  return <Menu.RadioGroup value={value} onValueChange={onChange}>{options.map(o => <Menu.RadioItem key={o.id} value={o.id} closeOnClick className={item}><span className="flex-1">{o.name}</span><Menu.RadioItemIndicator><CheckIcon weight="bold" className="size-4" /></Menu.RadioItemIndicator></Menu.RadioItem>)}</Menu.RadioGroup>
}

export function OutletMenu() {
  const { s, d } = useLead()
  const name = d.outlets.find(o => o.id === d.outlet)?.name ?? 'All outlets'
  const text = <span className="min-w-0 flex-1 leading-tight"><span className="block truncate text-sm font-medium">{d.restaurant}</span><span className="block truncate text-sm text-ink-2">{name}</span></span>
  if (d.outlets.length < 2) return <div className="flex min-w-0 items-center gap-3 p-1.5"><Mark className="size-10 shrink-0" />{text}</div>
  return (
    <Menu.Root>
      <Menu.Trigger className="press flex min-w-0 items-center gap-3 rounded-2xl p-1.5 pr-3 text-left hover:bg-well"><Mark className="size-10 shrink-0" />{text}<CaretUpDownIcon weight="bold" className="size-4 shrink-0 text-ink-2" /></Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align="start" className="z-50"><Menu.Popup className={popup}><Options value={d.outlet} options={[{ id: 'all', name: 'All outlets' }, ...d.outlets]} onChange={v => void s.pick(v)} /></Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

export function AccountMenu({ wide, leave, label = 'Language', out = 'Switch person' }: { wide?: boolean; leave: () => void; label?: string; out?: string }) {
  const { s, d } = useContext(SessionContext)!
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={`${d.me.name}, ${d.me.role_name}. Account`} className={cn('press flex min-h-11 items-center gap-3 rounded-2xl', wide && 'w-full p-1.5 text-left hover:bg-well')}>
        <Avatar name={d.me.name} className="bg-sky" />
        {wide && <span className="min-w-0 leading-tight"><span className="block truncate text-sm font-medium">{d.me.name}</span><span className="block truncate text-sm text-ink-2">{d.me.role_name}</span></span>}
      </Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align={wide ? 'start' : 'end'} className="z-50"><Menu.Popup className={popup}>
        <Menu.Group><Menu.GroupLabel className="px-3 pt-2 pb-1 text-xs font-medium text-ink-2">{label}</Menu.GroupLabel>
          <Options value={d.me.lang} options={(Object.keys(d.langs) as Lang[]).map(id => ({ id, name: d.langs[id] }))} onChange={lang => void s.post('lang', { lang }).catch(e => notify(e.message))} /></Menu.Group>
        <Menu.Separator className="mx-3 my-1.5 h-px bg-line" />
        <Menu.Item className={item} onClick={leave}>{out}</Menu.Item>
      </Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

export function Offline() {
  const { s } = useContext(SessionContext)!
  if (!useLive(s.live).offline) return null
  return <div role="status" className="enter flex items-center justify-center gap-2 bg-ink px-4 py-2 text-sm font-medium text-canvas"><WifiSlashIcon weight="bold" className="size-4" />No internet. Showing the last update.</div>
}

export const Bars = ({ className }: { className?: string }) => <svg viewBox="0 0 24 24" aria-hidden className={cn('size-5', className)} stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M4 10v4M9.300 6v12M14.700 8.500v7M20 10.500v3" /></svg>

export function Shell({ children, leave }: { children: ReactNode; leave: () => void }) {
  const { d } = useLead()
  const [at] = useLocation(), talk = useTalk()
  const todo = d.covers.filter(c => c.state === 'manager').length + d.unreached.length + d.advances.length + d.notes.length
  const dot = (to: string) => to === '/' && todo > 0 && <span className="grid h-5 min-w-5 place-items-center rounded-full bg-ink px-1.5 text-xs font-medium text-canvas tabular-nums"><span className="sr-only">Waiting: </span>{todo}</span>
  const phone = NAV.filter(t => PHONE.includes(t.to))
  const Tab = ({ t }: { t: typeof NAV[number] }) => { const on = at === t.to; return (
    <Link href={t.to} aria-current={on ? 'page' : undefined} className={cn('press relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 text-xs font-medium text-ink-2', on && 'text-ink')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-6" />{t.name}<span className="absolute top-1 left-[calc(50%+0.4rem)]">{dot(t.to)}</span></Link>) }
  return (
    <div className="min-h-dvh lg:pl-64">
      <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col bg-stone p-3 lg:flex">
        <OutletMenu />
        <nav aria-label="Main" className="mt-6 grid gap-0.5">{NAV.map(t => { const on = at === t.to; return (
          <Link key={t.to} href={t.to} aria-current={on ? 'page' : undefined} className={cn('press flex h-11 items-center gap-3 rounded-2xl px-3.5 text-sm font-medium hover:bg-well', on && 'bg-well-2')}><t.Icon className="size-5" /><span className="flex-1">{t.name}</span>{dot(t.to)}</Link>) })}</nav>
        <div className="mt-auto grid gap-3"><button type="button" onClick={talk} className="press flex h-13 items-center justify-center gap-2.5 rounded-[1.25rem] bg-ink font-medium text-canvas hover:bg-ink-hover"><Bars />Talk</button><AccountMenu wide leave={leave} /></div>
      </aside>
      <header className="pt-safe sticky top-0 z-20 bg-canvas lg:hidden"><div className="flex h-16 items-center justify-between gap-3 px-3"><OutletMenu /><AccountMenu leave={leave} /></div><Offline /></header>
      <div className="hidden lg:block"><Offline /></div>
      <main className="mx-auto w-full max-w-6xl px-4 pt-2 pb-[calc(8rem+env(safe-area-inset-bottom))] lg:px-10 lg:pt-8 lg:pb-16">{children}</main>
      <nav aria-label="Main" className="fixed inset-x-3 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-20 mx-auto flex h-18 max-w-md items-stretch rounded-[2.25rem] bg-surface px-2 shadow-float lg:hidden">
        <Tab t={phone[0]} /><Tab t={phone[1]} />
        <button type="button" onClick={talk} aria-label="Talk to ShiftVoice" className="press mx-1 my-auto grid size-14 shrink-0 place-items-center rounded-full bg-ink text-canvas"><Bars className="size-6" /></button>
        <Tab t={phone[2]} /><Tab t={phone[3]} />
      </nav>
    </div>
  )
}
