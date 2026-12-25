// Keeps the app shell available when the kitchen's internet drops. Data and voice always come from the network.
const V = 'sv-1', SHELL = ['/', '/style.css', '/chars.js', '/app.js', '/icon-192.png'];
addEventListener('install', e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => skipWaiting())));
addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => clients.claim())));
addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api/')) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok && SHELL.includes(u.pathname)) { const c = r.clone(); caches.open(V).then(x => x.put(u.pathname, c)); } return r; }).catch(() => caches.match(u.pathname).then(r => r || caches.match('/'))));
});
