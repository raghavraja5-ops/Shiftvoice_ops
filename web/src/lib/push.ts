import { api } from './api'

/** Whether this phone can ring when the app is closed. 'install' is an iPhone where the app isn't on the home screen yet. */
export type Ring = 'on' | 'off' | 'blocked' | 'install' | 'none'
const framed = window.parent !== window
export function ringState(): Ring {
  if (framed || !('serviceWorker' in navigator)) return 'none'
  if (!('PushManager' in window) || !('Notification' in window)) return /iPhone|iPad/.test(navigator.userAgent) ? 'install' : 'none'
  return Notification.permission === 'granted' ? 'on' : Notification.permission === 'denied' ? 'blocked' : 'off'
}

const bytes = (s: string) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))

/** Ties this phone to the person who is signed in. */
export async function ringHere(token: string) {
  const reg = await navigator.serviceWorker.ready, { key } = (await api<{ key: string }>('push', undefined, { token }))!, want = bytes(key)
  let sub = await reg.pushManager.getSubscription()
  const has = sub?.options.applicationServerKey && new Uint8Array(sub.options.applicationServerKey)
  if (sub && !(has && has.length === want.length && has.every((x, i) => x === want[i]))) { await sub.unsubscribe(); sub = null }
  sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: want })
  await api('push', sub.toJSON(), { token })
}

/** Stops this phone ringing for someone who signs out. */
export async function ringElsewhere(token: string) {
  if (ringState() !== 'on') return
  const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()
  if (sub) await api('push', { off: sub.endpoint }, { token })
}
