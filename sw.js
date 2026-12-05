// Service worker: la pagina si apre anche senza rete e mostra l'ultimo dato salvato.
const NOME = 'portafoglio-v2';
const BASE = ['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png', './casa.html', './casa.webmanifest', './casa-192.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(NOME).then(c => c.addAll(BASE))); self.skipWaiting(); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== NOME).map(n => caches.delete(n)))));
  self.clients.claim();
});
// Prima la rete (dati sempre freschi), poi la copia salvata se manca la connessione.
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || new URL(r.url).origin !== location.origin) return;
  e.respondWith(fetch(r).then(res => {
    const copia = res.clone();
    caches.open(NOME).then(c => c.put(r, copia));
    return res;
  }).catch(() => caches.match(r).then(x => x || caches.match('./index.html'))));
});
