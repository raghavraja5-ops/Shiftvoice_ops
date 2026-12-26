import { Menu } from '@base-ui/react/menu'
import { ALONE } from '@/lib/base'
import { CalendarDotsIcon, CaretUpDownIcon, CheckIcon, CookingPotIcon, HouseIcon, NotePencilIcon, PhoneIcon, SlidersHorizontalIcon, TruckIcon, UsersThreeIcon, WalletIcon, WifiSlashIcon, type Icon } from '@phosphor-icons/react'
import { useContext, type ReactNode } from 'react'
import { Link, useLocation } from 'wouter'
import { useTalk } from '@/call/screen'
import { cn } from '@/lib/format'
import { useLive } from '@/lib/live'
import { FRAME, SessionContext, useLead } from '@/lib/session'
import type { Lang } from '@/lib/types'
import { Avatar, Button, Mark, notify, Voice } from '@/ui/base'

interface Place { to: string; name: string; Icon: Icon }
const NAV: Place[] = [
  { to: '/', name: 'Home', Icon: HouseIcon }, { to: '/schedule', name: 'Schedule', Icon: CalendarDotsIcon },
  { to: '/kitchen', name: 'Kitchen', Icon: CookingPotIcon }, { to: '/deliveries', name: 'Deliveries', Icon: TruckIcon }, { to: '/handover', name: 'Handover', Icon: NotePencilIcon }, { to: '/pay', name: 'Pay', Icon: WalletIcon },
  { to: '/calls', name: 'Calls', Icon: PhoneIcon }, { to: '/team', name: 'Team', Icon: UsersThreeIcon }, { to: '/limits', name: 'Limits', Icon: SlidersHorizontalIcon },
]
const PHONE = ['/', '/schedule', '/pay', '/team'].map(to => NAV.find(t => t.to === to)!)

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

export function AccountMenu({ wide, leave, label = 'Language', out = 'Switch person' }: { wide?: boolean; leave: () => void; label?: string; out?: string }) {
  const { s, d } = useContext(SessionContext)!
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={`${d.me.name}, ${d.me.role_name}. Account`} className={cn('press flex items-center gap-3 rounded-2xl', wide ? 'w-full p-2 text-left hover:bg-well' : '-m-2 p-2')}>
        <Avatar name={d.me.name} className="bg-well-2" />{wide && <Two top={d.me.name} sub={d.me.role_name} />}
      </Menu.Trigger>
      <Menu.Portal><Menu.Positioner sideOffset={6} align={wide ? 'start' : 'end'} className="z-50"><Menu.Popup className={popup}>
        <Menu.Group><Menu.GroupLabel className="px-3 pt-2 pb-1 text-xs font-medium text-ink-2">{label}</Menu.GroupLabel>
          <Options value={d.me.lang} options={(Object.keys(d.langs) as Lang[]).map(id => ({ id, name: d.langs[id] }))} onChange={lang => void s.post('lang', { lang }).catch(e => notify(e.message))} /></Menu.Group>
        {!FRAME && <><Menu.Separator className="mx-3 my-1 h-px bg-line" />{!ALONE && <Menu.Item className={item} onClick={() => location.assign('/console')}>Back to Full ShiftVoice OS</Menu.Item>}<Menu.Item className={item} onClick={leave}>{out}</Menu.Item></>}
      </Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.Root>
  )
}

export function Offline() {
  const { s } = useContext(SessionContext)!
  if (!useLive(s.live).offline) return null
  return <div role="status" className="enter flex items-center justify-center gap-2 bg-ink px-4 py-2 text-sm font-medium text-canvas"><WifiSlashIcon weight="bold" className="size-4" />No internet. Showing the last update.</div>
}

const Waiting = ({ n, className }: { n: number; className?: string }) => n > 0 && <span className={cn('grid h-5 min-w-5 place-items-center rounded-lg bg-ink px-1 text-xs font-medium text-canvas', className)}><span className="sr-only">Waiting: </span>{n}</span>
const Tab = ({ t, on, n }: { t: Place; on: boolean; n: number }) => (
  <Link href={t.to} aria-current={on ? 'page' : undefined} className={cn('press relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0 text-xs font-medium', on ? 'text-ink' : 'text-ink-2')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-6" />{t.name}<Waiting n={n} className="absolute top-1.5 left-[calc(50%+0.375rem)]" /></Link>
)

export function Shell({ children, leave }: { children: ReactNode; leave: () => void }) {
  const { d } = useLead(), [at] = useLocation(), talk = useTalk()
  const todo = d.covers.filter(c => c.state === 'manager').length + d.unreached.length + d.advances.length + d.notes.length + (d.me.role === 'owner' ? d.asks.length : 0)
  const out = d.kitchen.reduce((n, k) => n + k.out.length, 0), claims = d.kitchen.filter(k => k.claim).length
  const n = (t: Place) => t.to === '/' ? todo : t.to === '/kitchen' ? out : t.to === '/deliveries' ? claims : 0
  return (
    <div className="min-h-dvh lg:pl-60">
      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col bg-soft px-3 pt-[calc(0.75rem+var(--top))] pb-[calc(0.75rem+var(--bottom))] lg:flex">
        <OutletMenu />
        <nav aria-label="Main" className="mt-6 grid gap-1">{NAV.map(t => { const on = at === t.to; return (
          <Link key={t.to} href={t.to} aria-current={on ? 'page' : undefined} className={cn('press flex h-10 items-center gap-3 rounded-xl px-4 text-sm font-medium', on ? 'bg-well-2' : 'text-ink-2 hover:bg-well hover:text-ink')}><t.Icon weight={on ? 'fill' : 'regular'} className="size-5" /><span className="flex-1">{t.name}</span><Waiting n={n(t)} /></Link>) })}</nav>
        <div className="mt-auto grid gap-3"><Button look="primary" size="call" onClick={() => talk()} icon={<Voice className="-ml-2" />}>Talk</Button><AccountMenu wide leave={leave} /></div>
      </aside>
      <header className="pt-safe sticky top-0 z-20 border-b border-line bg-canvas lg:hidden"><div className="flex h-16 items-center justify-between gap-4 px-4"><OutletMenu /><AccountMenu leave={leave} /></div><Offline /></header>
      <div className="hidden lg:block"><Offline /></div>
      <main className="mx-auto w-full max-w-6xl px-4 pt-6 pb-[calc(7rem+var(--bottom))] lg:px-10 lg:pt-[calc(2.5rem+var(--top))] lg:pb-16">{children}</main>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-canvas pb-[var(--bottom)] lg:hidden"><div className="mx-auto flex h-18 max-w-lg items-stretch px-2">
        <Tab t={PHONE[0]} on={at === PHONE[0].to} n={todo} /><Tab t={PHONE[1]} on={at === PHONE[1].to} n={0} />
        <button type="button" onClick={() => talk()} aria-label="Talk to ShiftVoice" className="press mx-1 my-auto grid size-14 shrink-0 place-items-center rounded-xl bg-ink text-canvas"><Voice className="size-11 bar-4" /></button>
        <Tab t={PHONE[2]} on={at === PHONE[2].to} n={0} /><Tab t={PHONE[3]} on={at === PHONE[3].to} n={0} />
      </div></nav>
    </div>
  )
}
