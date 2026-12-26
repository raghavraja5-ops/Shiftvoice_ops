// Keeps the app opening when the internet drops. Data and voice always come from the network.
const CACHE = 'shiftvoice-6', ROOT = new URL(registration.scope).pathname
addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.add(ROOT)).then(() => skipWaiting())))
addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('shiftvoice-') && k !== CACHE).map(k => caches.delete(k)))).then(() => clients.claim())))
addEventListener('fetch', e => {
  const u = new URL(e.request.url)
  if (e.request.method !== 'GET' || u.origin !== location.origin || !u.pathname.startsWith(ROOT) || u.pathname.startsWith(ROOT + 'api/')) return
  const key = e.request.mode === 'navigate' ? ROOT : u.pathname
  const save = r => { if (r.status === 200) { const c = r.clone(); caches.open(CACHE).then(x => x.put(key, c)) } return r }
  if (u.pathname.startsWith(ROOT + 'assets/')) e.respondWith(caches.match(key).then(hit => hit || fetch(e.request).then(save)))
  else e.respondWith(fetch(e.request).then(save).catch(() => caches.match(key)))
})

// A call or a message from ShiftVoice while the app is closed. Everything on it was written by the server.
addEventListener('push', e => {
  let d = {}
  try { d = e.data.json() } catch { return }
  e.waitUntil(clients.matchAll({ type: 'window' }).then(cs => {
    const open = cs.some(c => c.visibilityState === 'visible')
    return registration.showNotification(d.title || 'ShiftVoice', {
      body: d.body, tag: d.tag, renotify: !!d.tag && !d.quiet && !open, silent: open || !!d.quiet, requireInteraction: !!d.ring,
      ...(d.ring && !open ? { vibrate: [600, 300, 600, 300, 600] } : {}), icon: ROOT + 'icon-192.png',
    })
  }))
})
addEventListener('notificationclick', e => {
  e.notification.close()
  e.waitUntil(clients.matchAll({ type: 'window' }).then(cs => { const c = cs.find(c => new URL(c.url).pathname !== ROOT + 'demo'); return c ? c.focus() : clients.openWindow(ROOT) }))
})
