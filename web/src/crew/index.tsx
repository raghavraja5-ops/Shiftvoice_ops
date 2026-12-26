import type { ReactNode } from 'react'
import { Link, Route, Switch, useLocation } from 'wouter'
import { useTalk } from '@/call/screen'
import { cn } from '@/lib/format'
import { useCrew } from '@/lib/session'
import { WORDS } from '@/lib/words'
import { AccountMenu, Offline } from '@/lead/shell'
import { Button, Mark, Voice } from '@/ui/base'
import { MessagesPage } from './messages'
import { CrewPayPage } from './pay'
import { ShiftsPage } from './shifts'

/** Everything a staff member has: their shifts, their pay and their messages, in their own language. */
export default function Crew({ leave }: { leave: () => void }) {
  return <Shell leave={leave}><Switch><Route path="/pay" component={CrewPayPage} /><Route path="/messages" component={MessagesPage} /><Route component={ShiftsPage} /></Switch></Shell>
}

function Shell({ children, leave }: { children: ReactNode; leave: () => void }) {
  const { d } = useCrew(), w = WORDS[d.me.lang], talk = useTalk(), [at] = useLocation(), unread = d.news.filter(n => !n.seen).length + d.briefs.filter(b => !b.seen).length
  const tabs = [{ to: '/', name: w.shifts }, { to: '/pay', name: w.hisaab }, { to: '/messages', name: w.messages }], here = tabs.find(t => t.to === at)?.to ?? '/'
  return (
    <div lang={d.me.lang.slice(0, 2)} className="mx-auto min-h-dvh max-w-lg">
      <header className="pt-safe sticky top-0 z-20 border-b border-line bg-canvas"><div className="flex h-16 items-center justify-between gap-4 px-4"><span className="flex min-w-0 items-center gap-3"><Mark /><span className="min-w-0 text-sm"><span className="block truncate font-medium">{d.me.name}</span><span className="block truncate text-ink-2">{d.restaurant}</span></span></span><AccountMenu leave={leave} /></div>
        <nav className="flex px-2">{tabs.map(t => <Link key={t.to} href={t.to} aria-current={t.to === here ? 'page' : undefined} className={cn('press relative flex min-h-11 min-w-0 flex-1 items-center justify-center gap-2 px-2 text-sm font-medium', t.to === here ? 'text-ink after:absolute after:inset-x-2 after:bottom-0 after:h-0.5 after:bg-ink' : 'text-ink-2')}><span className="truncate">{t.name}</span>{t.to === '/messages' && unread > 0 && <span className="grid h-5 min-w-5 place-items-center rounded-lg bg-ink px-1 text-xs text-canvas">{unread}</span>}</Link>)}</nav><Offline /></header>
      <main className="grid grid-cols-[minmax(0,1fr)] gap-10 px-4 pt-6 pb-[calc(8rem+var(--bottom))]">{children}</main>
      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-canvas pb-safe"><div className="mx-auto max-w-lg px-4 pt-3"><Button look="primary" size="call" className="w-full" onClick={() => talk()} icon={<Voice className="-ml-2" />}>{w.talk}</Button></div></div>
    </div>
  )
}
