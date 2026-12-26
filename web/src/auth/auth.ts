import { saved } from '@/lib/api'
import type { Role } from '@/lib/types'

/** The three areas of the app. Each keeps its own sign-in, so one browser can hold an owner, a manager and a cook at once. */
export const AREAS: { id: Role; name: string }[] = [{ id: 'owner', name: 'Owner' }, { id: 'manager', name: 'Manager' }, { id: 'staff', name: 'Staff' }]
export interface Welcome { token: string; name: string; role: Role }
interface Kept { last?: Role; tokens: Partial<Record<Role, string>> }

const KEY = 'sv.auth', all = () => saved.get<Kept>(KEY) ?? { tokens: {} }
export const auth = {
  get: (role: Role) => all().tokens[role] ?? null,
  enter: (w: Welcome) => saved.set(KEY, { last: w.role, tokens: { ...all().tokens, [w.role]: w.token } }),
  leave: (role: Role) => { const k = all(); saved.set(KEY, { ...k, last: k.last === role ? undefined : k.last, tokens: { ...k.tokens, [role]: undefined } }) },
  /** The area this browser was in last, if someone is still signed in there. */
  last: (): Role | null => { const k = all(); return k.last && k.tokens[k.last] ? k.last : AREAS.find(a => k.tokens[a.id])?.id ?? null },
}
