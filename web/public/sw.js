// Keeps the app opening when the kitchen's internet drops. Data and voice always come from the network.
const CACHE = 'shiftvoice-2'
addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.add('/')).then(() => skipWaiting())))
addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => clients.claim())))
addEventListener('fetch', e => {
  const u = new URL(e.request.url)
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api/')) return
  const key = e.request.mode === 'navigate' ? '/' : u.pathname
  const save = r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(key, c)) } return r }
  if (u.pathname.startsWith('/assets/')) e.respondWith(caches.match(key).then(hit => hit || fetch(e.request).then(save)))
  else e.respondWith(fetch(e.request).then(save).catch(() => caches.match(key)))
})
