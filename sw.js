// Tiene una copia dell'app per aprirla anche con poca rete. I percorsi richiedono comunque internet.
const COPIA = 'senza-ztl-1';
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open(COPIA).then(c => c.addAll(['./', 'manifest.webmanifest', 'icona-192.png']))); });
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== COPIA).map(x => caches.delete(x)))).then(() => clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  const salva = r => { if (r.ok) { const c = r.clone(); caches.open(COPIA).then(k => k.put(e.request, c)); } return r; };
  if (u.origin === location.origin) e.respondWith(fetch(e.request).then(salva).catch(() => caches.match(e.request, { ignoreSearch: true })));
  else if (/^(unpkg\.com|fonts\.(googleapis|gstatic)\.com)$/.test(u.hostname)) e.respondWith(caches.match(e.request).then(c => c || fetch(e.request).then(salva)));
});
