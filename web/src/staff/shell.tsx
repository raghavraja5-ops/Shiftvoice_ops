import { Menu } from '@base-ui/react/menu'
import { CaretUpDownIcon, ChatCircleIcon, CheckIcon, ForkKnifeIcon, HouseIcon, UsersIcon, WifiSlashIcon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { Link, useLocation } from 'wouter'
import { cn } from '@/lib/format'
import { useLive } from '@/lib/live'
import { useSession } from '@/lib/session'
import type { Lang } from '@/lib/types'
import { notify } from '@/ui/base'

const TABS = [{ to: '/', name: 'Today', Icon: HouseIcon }, { to: '/stock', name: 'Menu', Icon: ForkKnifeIcon }, { to: '/ask', name: 'Ask', Icon: ChatCircleIcon }, { to: '/team', name: 'Team', Icon: UsersIcon, need: 'team.manage' }]

export const Mark = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 64 64" aria-hidden className={cn('size-8', className)}><rect width="64" height="64" rx="16" className="fill-brand" /><g className="stroke-on-brand" strokeWidth="5" strokeLinecap="round"><path d="M16 28v8" /><path d="M26.700 20v24" /><path d="M37.300 25v14" /><path d="M48 29v6" /></g></svg>
)
export const PageTitle = ({ title, note, children }: { title: string; note?: string; children?: ReactNode }) => (
  <div className="mb-5 flex items-end justify-between gap-4 px-1"><div><h1 className="text-2xl font-semibold">{title}</h1>{note && <p className="text-sm text-ink-2 first-letter:uppercase">{note}</p>}</div>{children}</div>
)

const popup = 'z-50 max-h-(--available-height) min-w-56 origin-(--transform-origin) overflow-y-auto rounded-2xl bg-raised p-1.5 shadow-float outline-none transition-[opacity,scale] duration-150 ease-out data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0'
const item = 'flex min-h-11 cursor-default items-center gap-3 rounded-xl px-3 text-sm font-medium outline-none select-none data-highlighted:bg-fill'
function Options<T extends string>({ value, options, onChange }: { value: T; options: { id: T; name: string }[]; onChange: (v: T) => void }) {
  return <Menu.RadioGroup value={value} onValueChange={onChange}>{options.map(o => <Menu.RadioItem key={o.id} value={o.id} closeOnClick className={item}><span className="flex-1">{o.name}</span><Menu.RadioItemIndicator><CheckIcon weight="bold" className="size-4 text-brand-ink" /></Menu.RadioItemIndicator></Menu.RadioItem>)}</Menu.RadioGroup>
}

export function OutletMenu({ className }: { className?: string }) {
  const { s, d } = useSession()
  const name = d.outlets.find(o => o.id === d.outlet)?.name ?? 'All outlets'
  if (d.outlets.length < 2) return <div className={cn('min-w-0 px-2 leading-tight', className)}><p className="truncate font-semibold">{name}</p><p className="truncate text-xs text-ink-2">{d.restaurant}</p></div>
  return (
    <Menu.Root>
      <Menu.Trigger className={cn('press flex min-h-11 min-w-0 items-center gap-2 rounded-xl px-2 text-left leading-tight hover:bg-fill', className)}><span className="min-w-0 flex-1"><span className="block truncate font-semibold">{name}</span><span className="block truncate text-xs text-ink-2">{d.restaurant}</span></span><CaretUpDownIcon weight="bold" className="size-4 shrink-0 text-ink-3" /></Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align="start" className="z-50"><Menu.Popup className={popup}><Options value={d.outlet} options={[{ id: 'all', name: 'All outlets' }, ...d.outlets]} onChange={v => void s.pick(v)} /></Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

const FULL: Record<Lang, string> = { 'en-IN': 'English', 'hi-IN': 'हिन्दी', 'ta-IN': 'தமிழ்', 'kn-IN': 'ಕನ್ನಡ' }
export function AccountMenu({ wide, leave }: { wide?: boolean; leave: () => void }) {
  const { s, d } = useSession()
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={`${d.me.name}, ${d.me.role_name}. Account`} className={cn('press flex min-h-11 items-center gap-3 rounded-full', wide && 'w-full rounded-xl px-2 text-left hover:bg-fill')}>
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-fill-strong text-sm font-semibold">{d.me.name[0]}</span>
        {wide && <span className="min-w-0 leading-tight"><span className="block truncate text-sm font-semibold">{d.me.name}</span><span className="block truncate text-xs text-ink-2">{d.me.role_name}</span></span>}
      </Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align={wide ? 'start' : 'end'} className="z-50"><Menu.Popup className={popup}>
        <Menu.Group><Menu.GroupLabel className="px-3 pt-2 pb-1 text-xs font-semibold text-ink-2">Language</Menu.GroupLabel>
          <Options value={d.me.lang} options={(Object.keys(d.langs) as Lang[]).map(id => ({ id, name: FULL[id] }))} onChange={lang => void s.post('lang', { lang }).catch(e => notify(e.message))} /></Menu.Group>
        <Menu.Separator className="mx-3 my-1.5 h-px bg-line" />
        <Menu.Item className={item} onClick={leave}>Switch person</Menu.Item>
      </Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

export function Offline() {
  const { s } = useSession()
  if (!useLive(s.live).offline) return null
  return <div role="status" className="enter flex items-center justify-center gap-2 bg-warn-soft px-4 py-2 text-sm font-medium text-warn"><WifiSlashIcon weight="bold" className="size-4" />No internet. Showing the last update.</div>
}

export function Shell({ children, leave }: { children: ReactNode; leave: () => void }) {
  const { d } = useSession()
  const [at] = useLocation()
  const tabs = TABS.filter(t => !t.need || d.can.includes(t.need))
  const waiting = d.todo.length, chat = at === '/ask'
  const count = (t: { to: string }) => t.to === '/' && waiting > 0
  return (
    <div className="min-h-dvh lg:pl-64">
      <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col gap-1 border-r border-line p-3 lg:flex">
        <div className="mb-3 flex items-center gap-2.5 px-2 pt-2"><Mark className="size-7" /><span className="font-semibold">ShiftVoice</span></div>
        <OutletMenu className="mb-3 w-full" />
        <nav aria-label="Main" className="grid gap-1">{tabs.map(t => { const on = at === t.to; return (
          <Link key={t.to} href={t.to} aria-current={on ? 'page' : undefined} className={cn('press flex h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-ink-2 hover:bg-fill', on && 'bg-fill text-ink')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-5.5" /><span className="flex-1">{t.name}</span>{count(t) && <span className="grid h-5.5 min-w-5.5 place-items-center rounded-full bg-bad-solid px-1.5 text-xs font-semibold text-surface tabular-nums">{waiting}</span>}</Link>) })}</nav>
        <div className="mt-auto"><AccountMenu wide leave={leave} /></div>
      </aside>
      <header className="pt-safe sticky top-0 z-20 bg-canvas lg:hidden"><div className="flex h-15 items-center justify-between gap-3 px-3"><OutletMenu /><AccountMenu leave={leave} /></div><Offline /></header>
      <div className="hidden lg:block"><Offline /></div>
      <main className={cn('mx-auto w-full max-w-5xl px-4 pt-2 lg:px-10 lg:pt-10', chat ? '' : 'pb-[calc(6rem+env(safe-area-inset-bottom))] lg:pb-16')}>{children}</main>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"><div className="mx-auto flex h-16 max-w-md">{tabs.map(t => { const on = at === t.to; return (
        <Link key={t.to} href={t.to} aria-current={on ? 'page' : undefined} className={cn('press relative flex flex-1 flex-col items-center justify-center gap-0.5 text-xs font-semibold text-ink-2', on && 'text-brand-ink')}><span className="relative"><t.Icon weight={on ? 'fill' : 'regular'} className="size-6.5" />{count(t) && <span className="absolute -top-1 left-4 grid h-4.5 min-w-4.5 place-items-center rounded-full bg-bad-solid px-1 text-[0.6875rem] leading-none font-bold text-surface tabular-nums"><span className="sr-only">To do: </span>{waiting}</span>}</span>{t.name}</Link>) })}</div></nav>
    </div>
  )
}
