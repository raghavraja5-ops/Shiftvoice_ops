import { clsx, type ClassValue } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

const merge = extendTailwindMerge({ extend: { classGroups: { 'font-size': [{ text: ['xs', 'sm', 'base', 'lg', 'xl', '2xl', '3xl'] }] } } })
export const cn = (...c: ClassValue[]) => merge(clsx(c))

export const rupees = (n: number) => '₹' + n.toLocaleString('en-IN')
export const clock = (t: number) => new Date(t * 1000).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' })
export const mmss = (s: number) => { s = Math.max(0, Math.floor(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` }
export const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`
/** How long someone has been waiting, in words short enough for a badge. */
export const waited = (s: number) => s < 60 ? `${Math.max(1, Math.floor(s))} sec` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} hr ${Math.floor(s / 60) % 60} min`
export const list = (xs: string[]) => new Intl.ListFormat('en-IN', { type: 'conjunction' }).format(xs)
