import { useEffect, useState } from 'react'
import { Link } from 'wouter'
import { ALONE, BASE } from '@/lib/base'
import { api, ApiError, saved } from '@/lib/api'
import { useAction } from '@/lib/live'
import type { Lang, Role } from '@/lib/types'
import { WORDS } from '@/lib/words'
import { Button, Field, inputClass, Mark, Problem, Select } from '@/ui/base'
import { AREAS, type Welcome } from './auth'

const LANGS: [Lang, string][] = [['en-IN', 'English'], ['ta-IN', 'தமிழ்'], ['hi-IN', 'हिन्दी'], ['te-IN', 'తెలుగు'], ['kn-IN', 'ಕನ್ನಡ']]
const phoneLang = () => LANGS.find(([id]) => navigator.language.startsWith(id.slice(0, 2)))?.[0] ?? 'en-IN'
const TITLE: Record<Role, string> = { owner: 'Owner sign-in', manager: 'Manager sign-in', staff: 'Staff sign-in' }
const DEMO_X = 'https://x.com/raghav_raja_/status/2137418679490887813'
const DEMO_DRIVE = 'https://drive.google.com/file/d/1yAIhB6Y5JCiaETviiuDvtIQw1nV174dO/view'

/** Digits only, never shown, and the phone's own number keys. */
export const Pin = ({ label, value, onChange, fresh }: { label: string; value: string; onChange: (v: string) => void; fresh?: boolean }) => (
  <Field label={label}><input className={inputClass} type="password" inputMode="numeric" autoComplete={fresh ? 'new-password' : 'current-password'} name="pin" value={value} onChange={e => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))} /></Field>
)

/** One form for all three areas. Whoever signs in lands in their own area, whichever address they opened. */
export function SignIn({ role, note, enter }: { role?: Role; note?: string | null; enter: (w: Welcome) => void }) {
  const [given] = useState(() => { const s = history.state as { name?: string; pin?: string } | null; return { name: s?.name ?? new URLSearchParams(location.search).get('name') ?? '', pin: s?.pin ?? '' } })
  const [name, setName] = useState(given.name), [pin, setPin] = useState(given.pin), a = useAction(), [lang, setLang] = useState<Lang>(() => saved.get<Lang>('sv.lang') ?? phoneLang())
  const w = WORDS[role === 'staff' ? lang : 'en-IN'], other = AREAS.filter(x => x.id !== role)
  useEffect(() => { document.title = role ? `${TITLE[role]} · ShiftVoice` : 'Sign in · ShiftVoice' }, [role])
  const go = () => a.run('in', async () => {
    try { enter((await api<Welcome>('sign-in', { name, pin }))!) } catch (e) { setPin(''); throw e instanceof ApiError && e.status === 401 ? new Error(w.wrong) : e }
  })
  return (
    <main lang={role === 'staff' ? lang.slice(0, 2) : undefined} className={`mx-auto flex min-h-dvh ${role ? 'max-w-sm' : 'max-w-md'} flex-col px-5 pt-[calc(1.5rem+var(--top))] pb-[calc(1.5rem+var(--bottom))]`}>
      <div className="flex min-h-12 items-center justify-between gap-4"><a href={ALONE ? BASE : '/'} className="press flex items-center gap-3 rounded-xl font-medium"><Mark />ShiftVoice</a>
        {role === 'staff' && <label><span className="sr-only">{w.lang}</span><Select className="w-36" value={lang} onChange={e => { const v = e.target.value as Lang; setLang(v); saved.set('sv.lang', v); a.clear() }}>{LANGS.map(([id, n]) => <option key={id} value={id}>{n}</option>)}</Select></label>}</div>
      {!role && <section className="mt-6 grid gap-3 rounded-2xl bg-soft p-5">
        <p className="text-ink-2">When someone can't come, ShiftVoice calls the team, finds cover and keeps the pay record.</p>
        <div className="flex flex-wrap gap-3">
          <Button look="primary" nativeButton={false} render={<a href={DEMO_X} target="_blank" rel="noreferrer" />}>Watch 88.5s Live Demo</Button>
          <Button nativeButton={false} render={<a href={DEMO_DRIVE} target="_blank" rel="noreferrer" />}>Direct MP4 Mirror</Button>
        </div>
      </section>}
      <form className="my-auto grid gap-5 py-10" onSubmit={e => { e.preventDefault(); void go() }}>
        <h1 className="mb-1 text-2xl">{role === 'staff' ? w.signIn : role ? TITLE[role] : 'Sign in'}</h1>
        {note && <p role="status" className="text-ink-2">{note}</p>}
        <Field label={w.signName}><input className={inputClass} name="username" autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={role === 'staff' ? 'ramesh.erode' : role === 'manager' ? 'karthik.erode' : 'vijay.erode'} value={name} onChange={e => setName(e.target.value)} /></Field>
        <Pin label="PIN" value={pin} onChange={setPin} />
        <Problem>{a.error}</Problem>
        <Button type="submit" look="primary" busy={!!a.busy} disabled={!name.trim() || pin.length < 5}>{w.signIn}</Button>
        <p className="text-sm text-ink-2">{role === 'staff' ? w.forgot : role === 'manager' ? 'Forgot your PIN? The owner can send you a new link from Team.' : 'Everyone gets their sign-in link from Team. The link lets them choose a PIN.'}</p>
      </form>
      <nav aria-label="Other sign-ins" className="flex flex-wrap items-center gap-x-5 border-t border-line pt-3 text-sm font-medium text-ink-2">
        {other.map(x => <Link key={x.id} href={`~${BASE}${x.id}`} className="press inline-flex min-h-11 items-center hover:text-ink">{x.name}</Link>)}
        <Link href={`~${BASE}judges`} className="press ml-auto inline-flex min-h-11 items-center hover:text-ink">Sample sign-ins</Link>
      </nav>
    </main>
  )
}
