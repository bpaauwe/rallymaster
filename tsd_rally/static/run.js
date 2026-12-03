// The team's run pages (run.py), from the photo-rally app: the offline-tolerant queue (marks, and a Q&A
// rally's answers and proof photos), saving the event for offline use, distance units, the Mark button
// on stop pages and the answer controls on question pages. A queued photo waits in IndexedDB (too big
// for localStorage); the queue item only says it has one.
(function () {
  'use strict';
  const cfg = document.getElementById('play-config');
  if (!cfg) return;
  const $ = id => document.getElementById(id);
  const MARK_URL = cfg.dataset.markUrl, ANSWER_URL = cfg.dataset.answerUrl, QKEY = 'run-queue-' + cfg.dataset.team;
  const target = x => String(x.spot || x.object_id || x.question);

  // ---------- Queue: marks are kept on the phone until the server confirms them ----------
  const readQ = () => { try { return JSON.parse(localStorage.getItem(QKEY) || '[]'); } catch (e) { return []; } };
  const writeQ = q => { try { localStorage.setItem(QKEY, JSON.stringify(q)); } catch (e) { /* storage full or blocked */ } };
  const MKEY = 'run-marked-' + cfg.dataset.team;
  const readMarked = () => { try { return new Set(JSON.parse(localStorage.getItem(MKEY) || '[]')); } catch (e) { return new Set(); } };
  const rememberMarked = id => { const m = readMarked(); m.add(String(id)); try { localStorage.setItem(MKEY, JSON.stringify([...m])); } catch (e) { /* ignore */ } };
  // ---------- Distance units: the event's setting, which each phone can switch for itself ----------
  const UKEY = 'run-units';
  let refreshReady = null;           // set by the Mark button below, to redraw its GPS line
  let units = cfg.dataset.units === 'metric' ? 'metric' : 'imperial';
  try { const u = localStorage.getItem(UKEY); if (u === 'metric' || u === 'imperial') units = u; } catch (e) { /* ignore */ }
  const dist = m => units === 'metric' ? Math.round(m) + ' m' : Math.round(m / 0.3048) + ' ft';
  const toggle = $('units-toggle');
  function paintUnits() {
    if (toggle) toggle.textContent = units === 'metric' ? 'meters (switch to feet)' : 'feet (switch to meters)';
  }
  if (toggle) toggle.addEventListener('click', () => {
    units = units === 'metric' ? 'imperial' : 'metric';
    try { localStorage.setItem(UKEY, units); } catch (e) { /* ignore */ }
    paintUnits();
    if (refreshReady) refreshReady();
  });
  paintUnits();

  // ---------- Proof photos waiting to send: IndexedDB, keyed by the answer's client_uuid ----------
  function idb() {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) { reject(new Error('no IndexedDB')); return; }
      const r = indexedDB.open('run-photos', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('p');
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  }
  async function photoOp(mode, fn) {
    const d = await idb();
    return new Promise((resolve, reject) => {
      const t = d.transaction('p', mode), req = fn(t.objectStore('p'));
      t.oncomplete = () => resolve(req && req.result);
      t.onerror = () => reject(t.error);
    });
  }
  const putPhoto = (k, v) => photoOp('readwrite', s => s.put(v, k));
  const getPhoto = k => photoOp('readonly', s => s.get(k)).catch(() => undefined);
  const dropPhoto = k => photoOp('readwrite', s => s.delete(k)).catch(() => {});

  const banner = $('queue-banner');
  let flushing = false, notice = '';

  function paint() {
    const q = readQ(), pend = new Set(q.map(target));
    document.querySelectorAll('[data-pending-for]').forEach(el => { el.hidden = !pend.has(el.dataset.pendingFor); });
    q.filter(x => x.question).forEach(x => {          // an answer still on the phone shows as given
      document.querySelectorAll('[data-answer-for="' + x.question + '"]').forEach(el => {
        const said = x.photo ? 'a photo' : x.text;
        if (said) { el.hidden = false; el.querySelector('b').textContent = said; } else el.hidden = true;
      });
    });
    const mine = readMarked();          // a saved page may predate a mark made on this phone
    document.querySelectorAll('[data-marked-for]').forEach(el => { if (mine.has(el.dataset.markedFor)) el.hidden = false; });
    document.querySelectorAll('[data-unmarked-for]').forEach(el => { if (mine.has(el.dataset.unmarkedFor)) el.hidden = true; });
    const parts = [];
    if (q.length) {
      const what = q.every(x => x.question) ? ['answer', 'answers'] : q.some(x => x.question) ? ['item', 'items'] : ['mark', 'marks'];
      parts.push(q.length + ' ' + (q.length === 1 ? what[0] + ' is' : what[1] + ' are') + ' saved on this phone and waiting to send.');
    }
    if (notice) parts.push(notice);
    banner.hidden = parts.length === 0;
    banner.textContent = parts.join(' ');
    if (q.length) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'link'; b.textContent = 'Send now';
      b.addEventListener('click', flush);
      banner.append(' ', b);
    }
  }

  async function flush() {
    if (flushing) return;
    flushing = true;
    try {
      for (let q = readQ(); q.length; q = readQ()) {
        const item = q[0];
        let body = item;
        if (item.photo === true) {                          // the photo itself waits in IndexedDB
          const data = await getPhoto(item.client_uuid);
          if (!data) {
            notice = 'A photo was lost from this phone before it could send. Take it again.';
            writeQ(readQ().filter(x => x.client_uuid !== item.client_uuid));
            continue;
          }
          body = Object.assign({}, item, { photo: data });
        }
        let res;
        try {
          res = await fetch(item.question ? ANSWER_URL : MARK_URL, { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        } catch (e) { break; }                              // no signal: try again later
        if (res.status === 401 || res.status >= 500) break; // not signed in / server trouble: keep it
        if (!res.ok && res.status !== 409) {
          let why = '';
          try { why = (await res.json()).error || ''; } catch (e) { /* not JSON */ }
          notice = res.status === 422 && why ? why       // the server says what to do (I'm here too far away)
            : (item.question ? 'An answer' : 'A mark') + ' was not accepted' + (why ? ': ' + why : ' (is the event still running?)');
        }
        if (res.ok && !item.question) {                     // a poker run's I'm here may deal a card
          let r = {};
          try { r = await res.clone().json(); } catch (e) { /* ignore */ }
          document.dispatchEvent(new CustomEvent('run-mark-sent', { detail: r }));
        }
        if (res.ok && item.photo) {
          let r = {};
          try { r = await res.clone().json(); } catch (e) { /* ignore */ }
          document.dispatchEvent(new CustomEvent('run-photo-sent', { detail: { question: item.question, url: r.photo_url } }));
        }
        if (item.photo === true) dropPhoto(item.client_uuid);
        writeQ(readQ().filter(x => x.client_uuid !== item.client_uuid));
      }
    } finally { flushing = false; paint(); }
  }

  function enqueue(item) {
    // a newer answer to the same question replaces one still waiting (and its photo); marks all go
    const old = readQ();
    old.filter(x => item.question && x.question === item.question && x.photo === true).forEach(x => dropPhoto(x.client_uuid));
    writeQ(old.filter(x => !(item.question && x.question === item.question)).concat([item]));
    if (!item.question) rememberMarked(item.spot || item.object_id);
    paint();
    return flush();
  }
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID()
    : 'm' + Date.now().toString(16) + Math.random().toString(16).slice(2) + Math.random().toString(16).slice(2));

  const switchForm = $('switch-form');
  if (switchForm) switchForm.addEventListener('submit', e => {
    const n = readQ().length;
    if (n && !confirm(n + (n === 1 ? ' mark is' : ' marks are') + ' still waiting to send from this phone. ' +
        'They stay saved, but only send when you join this team again. Switch team anyway?')) e.preventDefault();
  });

  window.addEventListener('online', flush);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) flush(); });
  paint();
  flush();

  // ---------- Offline: service worker, and saving the rally's pages and photos ----------
  const status = $('offline-status'), say2 = t => { if (status) status.textContent = t; };
  const TEAMKEY = 'run-offline-team', SAVEDKEY = 'run-offline-saved-' + cfg.dataset.team;
  const THROTTLE_MS = 5 * 60 * 1000;

  function onSwMessage(ev) {
    const m = ev.data || {};
    if (m.type === 'precache-progress') say2('Saving for offline use... ' + m.done + '/' + m.total);
    else if (m.type === 'precache-done') {
      if (m.failed === 0) {
        try { localStorage.setItem(SAVEDKEY, String(Date.now())); } catch (e) { /* ignore */ }
        say2('Saved for offline use \u2713');
      } else {
        say2('Saved most of it, but ' + m.failed + ' item' + (m.failed === 1 ? '' : 's') +
             ' could not be saved. Reload when you have a good connection to retry.');
      }
    }
  }

  async function saveForOffline(reg, reset) {
    if (!navigator.onLine) { say2('Offline. Showing pages saved on this phone.'); return; }
    let last = 0;
    try { last = parseInt(localStorage.getItem(SAVEDKEY) || '0', 10); } catch (e) { /* ignore */ }
    if (Date.now() - last < THROTTLE_MS) { say2('Saved for offline use \u2713'); return; }
    try {
      const res = await fetch(cfg.dataset.manifestUrl, { credentials: 'same-origin', cache: 'no-store' });
      if (!res.ok) return;
      const m = await res.json();
      say2('Saving for offline use...');
      reg.active.postMessage({ type: 'precache', reset: !!reset, pages: m.pages, media: m.media, assets: m.assets });
    } catch (e) { say2('Could not save for offline use yet. Will retry when online.'); }
  }

  async function setupOffline() {
    if (!('serviceWorker' in navigator) || !window.isSecureContext) {
      say2('Offline use needs a secure (https) connection.');
      return;
    }
    try {
      await navigator.serviceWorker.register(cfg.dataset.swUrl, { scope: cfg.dataset.scope });
      const reg = await navigator.serviceWorker.ready;
      navigator.serviceWorker.addEventListener('message', onSwMessage);
      let prevTeam = null;
      try { prevTeam = localStorage.getItem(TEAMKEY); localStorage.setItem(TEAMKEY, cfg.dataset.team); } catch (e) { /* ignore */ }
      const reset = !!prevTeam && prevTeam !== cfg.dataset.team;   // another team used this browser: drop its saved pages
      if (reset) { try { localStorage.removeItem(SAVEDKEY); } catch (e) { /* ignore */ } }
      saveForOffline(reg, reset);
      window.addEventListener('online', () => saveForOffline(reg));
    } catch (e) { say2('Offline use isn\'t available in this browser.'); }
  }
  setupOffline();

  // ---------- Answers (Q&A rally question pages) ----------
  const apanel = $('answer-panel');
  const clock = iso => {
    const d = new Date(String(iso).replace(' ', 'T') + (/[Zz+]/.test(String(iso).slice(10)) ? '' : 'Z'));
    return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  };
  document.querySelectorAll('[data-utc]').forEach(el => { if (el.dataset.utc) el.textContent = clock(el.dataset.utc); });

  if (apanel && apanel.dataset.photo && !apanel.dataset.closed) {
    const QTOKEN = apanel.dataset.question, status = $('answer-status');
    const img = $('proof-img'), empty = $('proof-empty'), takeLabel = $('proof-take-label');
    const MAX_SIDE = 1600;
    let shownUrl = null;
    const show = src => {
      if (shownUrl) { URL.revokeObjectURL(shownUrl); shownUrl = null; }
      img.src = src; img.hidden = false; empty.hidden = true;
      if (takeLabel) takeLabel.textContent = 'Retake photo';
    };
    const say = (okText, rest) => {
      status.innerHTML = '';
      if (okText) { const s = document.createElement('span'); s.className = 'ok'; s.textContent = okText; status.append(s, ' '); }
      if (rest) { const m = document.createElement('span'); m.className = 'muted'; m.textContent = rest; status.append(m); }
    };
    // a photo taken here but not sent yet is shown, not the one the server has
    const waiting = readQ().find(x => x.question === QTOKEN && x.photo);
    if (waiting) {
      (waiting.photo === true ? getPhoto(waiting.client_uuid) : Promise.resolve(waiting.photo)).then(d => { if (d) show(d); });
      say('', 'Saved on this phone. It sends when you have signal.');
    }
    function loadImage(file) {
      return new Promise((resolve, reject) => {
        const im = new Image(), url = URL.createObjectURL(file);
        im.onload = () => { URL.revokeObjectURL(url); resolve(im); };
        im.onerror = () => { URL.revokeObjectURL(url); reject(new Error('unreadable')); };
        im.src = url;
      });
    }
    // Drawn onto a canvas: smaller to send, and the copy carries no EXIF (no GPS, no camera details).
    async function shrink(file) {
      const im = await loadImage(file);
      const s = Math.min(1, MAX_SIDE / Math.max(im.naturalWidth, im.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(im.naturalWidth * s));
      c.height = Math.max(1, Math.round(im.naturalHeight * s));
      c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
      const data = c.toDataURL('image/jpeg', 0.85);
      if (!data.startsWith('data:image/jpeg')) throw new Error('encode failed');
      return data;
    }
    async function take(input) {
      const file = input.files && input.files[0];
      input.value = '';
      if (!file) return;
      say('', 'Preparing the photo...');
      let data;
      try { data = await shrink(file); } catch (e) {
        say('', 'That photo could not be read. Try taking it again.');
        return;
      }
      show(data);
      const item = { question: QTOKEN, photo: true, client_ts: new Date().toISOString(), client_uuid: uuid() };
      try { await putPhoto(item.client_uuid, data); } catch (e) { item.photo = data; }   // no IndexedDB: keep it in the item
      say('', 'Sending...');
      await enqueue(item);
      if (readQ().some(x => x.client_uuid === item.client_uuid)) say('', 'Saved on this phone. It sends when you have signal.');
    }
    document.addEventListener('run-photo-sent', ev => {
      if (ev.detail.question !== QTOKEN) return;
      say('Photo sent \u2713', clock(new Date().toISOString()));
    });
    ['proof-camera', 'proof-file'].forEach(id => { const el = $(id); if (el) el.addEventListener('change', () => take(el)); });
  } else if (apanel && !apanel.dataset.closed) {
    const QTOKEN = apanel.dataset.question, status = $('answer-status');
    const waiting = readQ().find(x => x.question === QTOKEN);       // an answer not sent yet wins
    const choices = apanel.querySelectorAll('[data-choice]'), form = $('answer-form'), input = $('answer-text');
    const showChoice = v => choices.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.choice === v)));
    if (waiting) { if (input) input.value = waiting.text; showChoice(waiting.text); }
    function give(text) {
      const item = { question: QTOKEN, text: text, client_ts: new Date().toISOString(), client_uuid: uuid() };
      status.innerHTML = '';
      const ok = document.createElement('span');
      ok.className = 'ok'; ok.textContent = text ? 'Saved \u2713' : 'Answer cleared';
      status.append(ok, ' ');
      const note = document.createElement('span');
      note.className = 'muted'; note.textContent = 'You can change it until scoring.';
      status.append(note);
      enqueue(item);
    }
    choices.forEach(b => b.addEventListener('click', () => {
      const v = b.getAttribute('aria-pressed') === 'true' ? '' : b.dataset.choice;   // tap again to clear
      showChoice(v);
      give(v);
    }));
    if (form) form.addEventListener('submit', ev => {
      ev.preventDefault();
      give(input.value.trim());
    });
  }

  // ---------- Mark button (photo spot pages) ----------
  const btn = $('mark-btn');
  if (!btn) return;
  const panel = $('mark-panel'), ready = $('gps-ready'), result = $('mark-result');
  const SPOT = panel.dataset.spot, CARD = panel.dataset.card === '1';   // a poker run's I'm here
  const MOVING_MS = 2.2;                 // about 5 mph
  const SAMPLE_S = 8, GIVE_UP_S = 20, MIN_FIXES = 3;
  let latest = null, sampling = false, sample = [], t0 = 0, ticker = null, wake = null;
  let marked = parseInt(panel.dataset.marks, 10) > 0;

  const say = (html, cls) => { result.className = cls || ''; result.textContent = html; };

  async function keepAwake() {
    try { if (navigator.wakeLock && !wake) { wake = await navigator.wakeLock.request('screen');
                                             wake.addEventListener('release', () => { wake = null; }); } }
    catch (e) { /* optional */ }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) keepAwake(); });

  function onFix(pos) {
    const c = pos.coords;
    latest = { lat: c.latitude, lon: c.longitude, acc: c.accuracy, speed: c.speed, t: Date.now() };
    if (sampling) sample.push(latest);
    else {
      ready.textContent = 'GPS ready (\u00b1' + dist(c.accuracy) + ').';
      btn.disabled = false;
    }
  }

  function onError(err) {
    if (err.code === 1) {
      ready.textContent = 'Location permission is off. Allow location for this site in your browser settings, then reload.';
      btn.disabled = true;
    } else if (!latest) ready.textContent = 'Waiting for a GPS signal...';
  }

  function tick() {
    const s = (Date.now() - t0) / 1000;
    ready.textContent = 'Hold still... ' + Math.max(0, Math.ceil(SAMPLE_S - s)) + ' s (' + sample.length + ' readings)';
    if ((s >= SAMPLE_S && sample.length >= MIN_FIXES) || s >= GIVE_UP_S) finishSample();
  }

  refreshReady = () => { if (!sampling && latest) ready.textContent = 'GPS ready (\u00b1' + dist(latest.acc) + ').'; };

  function stopSampling() {
    clearInterval(ticker);
    sampling = false;
    btn.disabled = false;
    ready.textContent = latest ? 'GPS ready (\u00b1' + dist(latest.acc) + ').' : 'Waiting for a GPS signal...';
  }

  async function finishSample() {
    const fixes = sample;
    stopSampling();
    if (fixes.length < MIN_FIXES) {
      say('Could not get a steady GPS position. Move to open sky and press Mark again.', 'warn');
      return;
    }
    const withSpeed = fixes.filter(f => f.speed !== null && !isNaN(f.speed));
    const r = RallyGPS.summarize(fixes);
    if ((withSpeed.length && withSpeed.filter(f => f.speed > MOVING_MS).length / withSpeed.length > 0.3) || r.spread > 30) {
      say('The car seems to be moving. Stop somewhere safe, then press Mark again.', 'warn');
      return;
    }
    const item = { spot: SPOT, lat: r.lat, lon: r.lon, accuracy_m: Math.round(r.acc * 10) / 10,
                   n_samples: r.n, client_ts: new Date().toISOString(), client_uuid: uuid() };
    marked = true;
    if (CARD) say('Checking you in\u2026', '');
    else {
      btn.textContent = 'Mark again';
      say('Marked \u2713 (\u00b1' + dist(r.acc) + ')' + (r.acc > 25 ? '. Weak GPS here. You can mark again from a spot with a clearer view of the sky.' : '.'), 'ok');
    }
    await enqueue(item);
    const stillWaiting = readQ().some(x => x.client_uuid === item.client_uuid);
    if (CARD && !stillWaiting) { say('', ''); return; }      // the card, or why not, shows from the reply
    result.append(' ', document.createTextNode(stillWaiting
      ? 'Saved on this phone. It will send when you have signal.' : 'Sent.'));
  }

  btn.addEventListener('click', () => {
    if (sampling) return;
    if (latest && latest.speed !== null && !isNaN(latest.speed) && latest.speed > MOVING_MS) {
      say('You seem to be moving. Stop somewhere safe, then press Mark.', 'warn');
      return;
    }
    sampling = true; sample = []; t0 = Date.now();
    btn.disabled = true;
    say('', '');
    ticker = setInterval(tick, 250);
    tick();
  });

  if (!navigator.geolocation) { ready.textContent = 'This browser has no GPS support.'; return; }
  if (!window.isSecureContext) { ready.textContent = 'GPS needs a secure (https) connection.'; return; }
  keepAwake();
  navigator.geolocation.watchPosition(onFix, onError, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
})();
