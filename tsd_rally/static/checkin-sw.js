// Check-in's service worker (scope /checkin/; served at /checkin/sw.js by checkin.py).
// It keeps the check-in pages and the files they use, so a phone that loses signal at the start can still
// open check-in: network first (fresh when there's signal), the kept copy when there isn't. The changes
// themselves wait in the page's own storage (static/checkin.js), not here.
'use strict';
const CACHE = 'checkin-v1';
const PAGE = /^\/checkin\/\d+$/;
const DATA = /^\/checkin\/\d+\/data$/;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('checkin-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim())));

function withTimeout(p, ms) {
  return Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('timeout')), ms))]);
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  const page = PAGE.test(url.pathname) || DATA.test(url.pathname);
  const asset = url.pathname.startsWith('/static/');
  if (!page && !asset) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const res = await withTimeout(fetch(req), 8000);
      if (res.ok && (page || asset)) cache.put(req, res.clone());
      return res;
    } catch (err) {
      const kept = await cache.match(req, { ignoreSearch: asset });
      if (kept) return kept;
      return new Response('No signal, and check-in hasn\'t been opened on this phone with signal yet.',
        { status: 503, headers: { 'Content-Type': 'text/plain' } });
    }
  })());
});
