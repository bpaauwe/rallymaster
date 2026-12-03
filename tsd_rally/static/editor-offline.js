// The stop editors without signal (with editor-sw.js): registers the service worker, keeps this
// route's editor pages on the phone, says what's waiting on the phone, and asks for it to be sent
// when the page opens and when the phone comes back online.
(function () {
  'use strict';
  const box = document.getElementById('se-offline');
  if (!box || !('serviceWorker' in navigator) || !window.isSecureContext) return;
  const CACHE = 'stop-editor-v1';
  const rid = box.dataset.route, kind = box.dataset.kind;
  const listPath = '/routes/' + rid + '/' + kind;
  const params = new URLSearchParams(location.search);
  const say = (html, cls) => { box.innerHTML = html; box.className = 'se-offline ' + (cls || ''); box.hidden = !html; };

  // ---------- what's waiting on this phone ----------
  function queued() {
    return new Promise(resolve => {
      const r = indexedDB.open('stop-editor-queue', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('q', { keyPath: 'id', autoIncrement: true });
      r.onerror = () => resolve([]);
      r.onsuccess = () => {
        try {
          const g = r.result.transaction('q', 'readonly').objectStore('q').getAll();
          g.onsuccess = () => resolve((g.result || []).filter(x => String(x.rid) === String(rid)));
          g.onerror = () => resolve([]);
        } catch (e) { resolve([]); }
      };
    });
  }
  async function show(extra) {
    const items = await queued();
    document.querySelectorAll('.se-list .tag.phone').forEach(t => t.remove());
    items.forEach(x => {
      const li = x.key && document.getElementById(x.key);
      if (li && !li.querySelector('.tag.phone')) {
        const t = document.createElement('span');
        t.className = 'tag phone';
        t.textContent = 'On this phone';
        li.querySelector('.q').after(' ', t);
      }
    });
    const n = items.length;
    let html = extra || '';
    if (n) html += '<b>' + n + ' change' + (n === 1 ? '' : 's') + ' saved on this phone.</b> ' +
      (navigator.onLine ? 'Sending...' : 'They\'re sent when there\'s signal.') +
      (items.some(x => x.key === 'NEW') ? ' New ones appear in the list once they\'re sent.' : '');
    say(html, n ? 'waiting' : (extra ? 'note' : ''));
    return n;
  }
  let note = '';
  if (params.get('queued')) note = 'No signal: your change was saved on this phone. ';
  if (params.get('needs_signal')) note = '<b>Save version needs signal.</b> Your changes are kept; save the version when you have signal. ';
  if (params.has('queued') || params.has('needs_signal')) {
    params.delete('queued'); params.delete('needs_signal');
    history.replaceState(null, '', location.pathname + (params.toString() ? '?' + params : '') + location.hash);
  }

  // ---------- keep this route's editor pages on the phone ----------
  async function keepPages() {
    if (!navigator.onLine || !window.caches) return;
    const urls = new Set([listPath, listPath + (kind === 'questions' ? '?q=new' : '/new')]);
    document.querySelectorAll('.se-list a.body, a.se-add').forEach(a => urls.add(a.getAttribute('href')));
    document.querySelectorAll('link[rel=stylesheet][href], script[src], img[src]').forEach(el => {
      const u = el.getAttribute('href') || el.getAttribute('src');
      if (u && !u.startsWith('data:') && !u.startsWith('blob:')) urls.add(u);
    });
    (box.dataset.keep || '').split(' ').filter(Boolean).forEach(u => urls.add(u));
    const c = await caches.open(CACHE);
    for (const u of urls) {
      try {
        const cross = /^https?:/.test(u) && !u.startsWith(location.origin);
        const res = await fetch(u, cross ? { mode: 'no-cors' } : { credentials: 'same-origin' });
        if (res.ok || res.type === 'opaque') await c.put(u, res);
      } catch (e) { return; }                               // lost signal: stop for now
    }
  }

  // ---------- sending ----------
  function flush() {
    const sw = navigator.serviceWorker.controller;
    if (sw && navigator.onLine) sw.postMessage({ type: 'flush' });
  }
  navigator.serviceWorker.addEventListener('message', async ev => {
    const m = ev.data || {};
    if (m.type !== 'flushed') return;
    let html = '';
    if (m.failed && m.failed.length) {
      html += '<b>Not saved:</b> ' + m.failed.map(f => (f.key ? f.key + ': ' : '') + f.why.replace(/</g, '&lt;')).join(' ') + ' ';
    }
    if (m.signin) html += '<b>Sign in again</b> to send the changes kept on this phone. <a href="/login?next=' +
      encodeURIComponent(location.pathname) + '">Sign in</a> ';
    if (m.sent && !html) {                                 // show what the server has now
      location.replace(location.pathname + location.search + location.hash);
      return;
    }
    await show(html || note);
    if (pendingSave && !m.left) pendingSave.requestSubmit(pendingSaveBtn);
    pendingSave = null;
  });
  window.addEventListener('online', () => { show(note); flush(); keepPages(); });
  window.addEventListener('offline', () => show(note));

  // Save version waits until what's on the phone has been sent
  let pendingSave = null, pendingSaveBtn = null;
  const bar = document.querySelector('.se-savebar');
  if (bar) bar.addEventListener('submit', async e => {
    const btn = e.submitter;
    if (btn && btn.value === 'discard') return;
    if ((await queued()).length === 0 || bar.dataset.flushed) return;
    e.preventDefault();
    if (!navigator.onLine) { show('<b>Save version needs signal.</b> '); return; }
    pendingSave = bar; pendingSaveBtn = btn; bar.dataset.flushed = '1';
    say('Sending the changes kept on this phone first...', 'waiting');
    flush();
  });

  navigator.serviceWorker.register('/routes/editor-sw.js', { scope: '/routes/' }).then(() => navigator.serviceWorker.ready)
    .then(() => { show(note); flush(); keepPages(); })
    .catch(() => show(note));
})();
