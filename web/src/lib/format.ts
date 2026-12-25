import { clsx, type ClassValue } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

const merge = extendTailwindMerge({ extend: { classGroups: { 'font-size': [{ text: ['xs', 'sm', 'base', 'lg', 'xl', '2xl', '3xl', '4xl'] }] } } })
export const cn = (...c: ClassValue[]) => merge(clsx(c))

export const rupees = (n: number) => (n < 0 ? '−₹' : '₹') + Math.abs(n).toLocaleString('en-IN')
const at = (t: number, o: Intl.DateTimeFormatOptions) => new Date(t * 1000).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', ...o })
export const clock = (t: number) => at(t, { hour: 'numeric', minute: '2-digit' })
export const stamp = (t: number) => at(t, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
export const mmss = (s: number) => { s = Math.max(0, Math.floor(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` }
export const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`

const noon = (day: string) => new Date(day + 'T12:00:00')
export const dayText = (day: string, o: Intl.DateTimeFormatOptions, lang = 'en-IN') => noon(day).toLocaleDateString(lang === 'en-IN' ? 'en-GB' : `${lang}-u-nu-latn`, o)
export const addDays = (day: string, n: number) => { const d = noon(day); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }
export const hour = (m: number) => `${(Math.floor(m / 60) + 11) % 12 + 1}${m % 60 ? ':' + String(m % 60).padStart(2, '0') : ''} ${m % 1440 < 720 ? 'am' : 'pm'}`
export const hours = (s: { start: number; end: number }) => `${hour(s.start)} – ${hour(s.end)}`

/** Minutes after midnight, to and from a time field. Midnight at the end of a day is 1440. */
export const toClock = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
export const fromClock = (t: string, end?: boolean) => { const [h, m] = t.split(':').map(Number), x = h * 60 + m; return end && x === 0 ? 1440 : x }
