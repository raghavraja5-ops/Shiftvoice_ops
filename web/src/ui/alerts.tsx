import { BellRingingIcon } from '@phosphor-icons/react'
import { useContext, useEffect, useState } from 'react'
import { useAction } from '@/lib/live'
import { ringHere, ringState } from '@/lib/push'
import { SessionContext } from '@/lib/session'
import type { Lang } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Panel, Problem } from './base'

/** Asks once for permission to ring this phone when the app is closed. */
export function Alerts({ lang }: { lang: Lang }) {
  const { s } = useContext(SessionContext)!, a = useAction(), w = WORDS[lang], [at, setAt] = useState(ringState)
  useEffect(() => { if (at === 'on') void ringHere(s.token).catch(() => {}) }, [at, s])
  if (at === 'on' || at === 'none') return null
  const ask = () => a.run('on', async () => { if (await Notification.requestPermission() === 'granted') await ringHere(s.token); setAt(ringState()) })
  return <Panel><div className="flex min-h-16 items-center gap-4 px-5 py-3"><BellRingingIcon className="size-5 shrink-0" /><div className="min-w-0 flex-1"><p className="font-medium">{w.alerts}</p>{at !== 'off' && <p className="text-sm text-ink-2">{at === 'install' ? w.ios : w.blocked}</p>}<Problem>{a.error}</Problem></div>{at === 'off' && <Button size="sm" look="primary" busy={!!a.busy} onClick={ask}>{w.on}</Button>}</div></Panel>
}
