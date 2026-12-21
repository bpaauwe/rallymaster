// The stop editors' service worker (scope /routes/; served at /routes/editor-sw.js by stop_editor.py).
//
// It lets an organizer keep working on a route's questions, photo spots, card stops or markers where there's no signal:
//  - Editor pages (the list and each stop's form), their app files and photos are kept in a cache
//    and served from it when the network can't be reached (network first, so they're fresh online).
//  - A Save, Delete or move that can't reach the server is kept here, in IndexedDB (photos too), and
//    the page goes back to the list saying so. The page asks for them to be sent ('flush') when it
//    opens and when the phone comes back online; they're sent in order, as they were made.
//  - Save version needs signal: it isn't kept, the list just says so.
// Every other page under /routes/ is left to the network as if this worker weren't here.
'use strict';
const CACHE = 'stop-editor-v2';
const DB = 'stop-editor-queue';
const EDITOR = /^\/routes\/(\d+)\/(questions|photo-spots|card-stops|markers|places)(?:\/([^/]+))?$/;   // pages (GET) and saves (POST)
const ORDER = /^\/routes\/(\d+)\/stops\/order$/;
const SAVE = /^\/routes\/(\d+)\/stops\/save$/;
const SAVE_SPOTS = /^\/routes\/(\d+)\/photo-spots\/save$/;
const POST_TIMEOUT = 45000;          // a photo on a weak signal is slow, but not this slow
const GET_TIMEOUT = 8000;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

// ---------- IndexedDB: the changes waiting to be sent ----------
function db() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore('q', { keyPath: 'id', autoIncrement: true });
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}
async function tx(mode, fn) {
  const d = await db();
  return new Promise((resolve, reject) => {
    const t = d.transaction('q', mode), req = fn(t.objectStore('q'));
    t.oncomplete = () => resolve(req && req.result);
    t.onerror = () => reject(t.error);
  });
}
const all = () => tx('readonly', s => s.getAll());
const put = item => tx('readwrite', s => s.put(item));
const drop = id => tx('readwrite', s => s.delete(id));

function timeout(ms, p) {
  return Promise.race([p, new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms))]);
}

// ---------- fetch ----------
self.addEventListener('fetch', event => {
  const req = event.request, url = new URL(req.url);
  if (req.method === 'POST' && url.origin === location.origin) {
    if (SAVE.test(url.pathname) || SAVE_SPOTS.test(url.pathname)) { event.respondWith(saveVersion(req, url)); return; }
    if (EDITOR.test(url.pathname) || ORDER.test(url.pathname)) { event.respondWith(post(req, url)); return; }
    return;
  }
  if (req.method !== 'GET') return;
  if (url.origin === location.origin && EDITOR.test(url.pathname)) { event.respondWith(page(req, url)); return; }
  // what the editor pages use: app files, photos, the map library
  const mine = url.origin === location.origin && /^\/(static|photos)\//.test(url.pathname);
  if (mine || url.hostname === 'unpkg.com') event.respondWith(asset(req));
});

async function page(req, url) {
  try {
    const res = await timeout(GET_TIMEOUT, fetch(req));
    if (res.ok && !res.redirected) (await caches.open(CACHE)).put(req, res.clone());
    return res;
  } catch (e) {
    const c = await caches.open(CACHE);
    const hit = await c.match(req) || await c.match(stripped(url));
    return hit || offlinePage();
  }
}

function stripped(url) {                   // the list as cached, without ?queued=1 and the like
  const u = new URL(url);
  ['queued', 'needs_signal'].forEach(k => u.searchParams.delete(k));
  return u.toString();
}

async function asset(req) {
  const c = await caches.open(CACHE);
  const hit = await c.match(req);
  const fresh = fetch(req).then(res => {
    if (res.ok || res.type === 'opaque') c.put(req, res.clone());
    return res;
  });
  if (hit) { fresh.catch(() => {}); return hit; }
  return fresh.catch(() => new Response('', { status: 504 }));
}

function offlinePage() {
  return new Response('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<title>No signal</title><body style="font:17px system-ui;padding:24px"><h1>No signal</h1>' +
    '<p>This page wasn\'t saved on this phone. Open the course\'s Questions, Photo spots, Card stops or Markers page once with ' +
    'signal and its pages are kept for working offline.</p><p><a href="javascript:history.back()">Back</a></p>',
    { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}

function listUrl(url) {
  const m = url.pathname.match(EDITOR) || url.pathname.match(ORDER);
  const kind = EDITOR.test(url.pathname) ? m[2] : null;
  return { rid: m[1], kind: kind };
}

async function post(req, url) {
  const copy = req.clone();
  try {
    return await timeout(POST_TIMEOUT, fetch(req));
  } catch (e) {
    // No signal: keep the change here and go back to the list (or on to the next stop)
    const form = await copy.formData();
    const fields = [];
    for (const [k, v] of form.entries()) fields.push([k, v]);
    const where = listUrl(url);
    const key = ORDER.test(url.pathname) ? (form.get('key') || '') : (url.pathname.split('/')[4] || '');
    const kind = where.kind || form.get('_kind') || 'questions';
    const item = { url: url.pathname, rid: where.rid, kind: kind, key: key.toUpperCase(),
                   order: ORDER.test(url.pathname), fields: fields, at: Date.now() };
    // a newer save of the same stop replaces one still waiting (deletes and moves all go)
    if (!item.order && form.get('action') !== 'delete' && key.toLowerCase() !== 'new') {
      for (const old of await all()) {
        if (old.url === item.url && !old.order && !old.fields.some(f => f[0] === 'action' && f[1] === 'delete')) await drop(old.id);
      }
    }
    await put(item);
    if (req.headers.get('Accept') === 'application/json') {
      return new Response(JSON.stringify({ ok: true, queued: true }), { headers: { 'Content-Type': 'application/json' } });
    }
    const next = form.get('then') === 'next' && form.get('_offline_next');
    const back = next ? new URL(next, url) : new URL('/routes/' + item.rid + '/' + kind, url);
    if (!next) back.searchParams.set('queued', '1');
    return Response.redirect(back.toString(), 303);
  }
}

async function saveVersion(req, url) {
  const copy = req.clone();                 // the body can only be read once: keep a copy before sending
  try {
    return await timeout(POST_TIMEOUT, fetch(req));
  } catch (e) {
    const rid = url.pathname.split('/')[2];
    let kind = 'photo-spots';
    if (!SAVE_SPOTS.test(url.pathname)) {
      try { kind = (await copy.formData()).get('_kind') || 'questions'; } catch (err) { kind = 'questions'; }
    }
    return Response.redirect(new URL('/routes/' + rid + '/' + kind + '?needs_signal=1', url).toString(), 303);
  }
}

// ---------- sending what was kept ----------
let flushing = null;
self.addEventListener('message', event => {
  if (event.data && event.data.type === 'flush') event.waitUntil(flush());
});

async function tell(msg) {
  for (const c of await self.clients.matchAll({ type: 'window' })) c.postMessage(msg);
}

function flush() {
  if (!flushing) flushing = doFlush().finally(() => { flushing = null; });
  return flushing;
}

async function doFlush() {
  const items = (await all()).sort((a, b) => a.id - b.id);
  let sent = 0, signin = false;
  const failed = [];
  for (const item of items) {
    const body = new FormData();
    for (const [k, v] of item.fields) if (k !== '_offline_next') body.append(k, v);
    let res;
    try {
      res = await timeout(POST_TIMEOUT, fetch(item.url, { method: 'POST', body: body, credentials: 'same-origin',
        headers: item.order ? { 'Accept': 'application/json' } : {} }));
    } catch (e) { break; }                                    // still no signal: try again later
    if (res.redirected && /\/login/.test(new URL(res.url).pathname) || res.status === 401) { signin = true; break; }
    if (res.status === 400 || res.status === 403 || res.status === 404) {
      let why = '';
      try {
        const html = await res.text();
        why = Array.from(html.matchAll(/<li>([^<]{1,200})<\/li>/g)).map(m => m[1]).slice(0, 3).join(' ');
      } catch (e) { /* ignore */ }
      failed.push({ key: item.key, why: why || 'It was refused (' + res.status + ').' });
      await drop(item.id);
      continue;
    }
    if (!res.ok) break;                                     // the server is having trouble: later
    await drop(item.id);
    sent++;
  }
  const left = (await all()).length;
  await tell({ type: 'flushed', sent: sent, failed: failed, signin: signin, left: left });
}
