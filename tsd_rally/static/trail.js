// A clue trail team's page (run.py trail_page, trail_play.py): Start, We've found it (a few seconds
// of GPS, then the server decides: found, the check question, or "Not here yet"), the way to the
// finish, and the organizers' "head to the finish" time. A claim made without signal is kept on the
// phone and sent when signal returns; the next clue appears then. The finish's position is on the
// page from the start, so the way there works without signal.
(function () {
  'use strict';
  const box = document.getElementById('trail');
  if (!box) return;
  const $ = id => document.getElementById(id), d = box.dataset;
  const PKEY = 'trail-claim-' + d.team, LKEY = 'trail-lost-' + d.team;
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + '-' + Math.random().toString(16).slice(2));
  const read = k => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  const write = (k, v) => { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ignore */ } };

  // times in this phone's clock
  document.querySelectorAll('#trail time[datetime]').forEach(t => {
    const x = new Date(t.dateTime.replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(t.dateTime) ? '' : 'Z'));
    if (!isNaN(x)) t.textContent = 'Found ' + x.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  });

  // the way to the finish
  const finishUrl = d.finishLat ? 'https://www.google.com/maps/dir/?api=1&destination=' + d.finishLat + ',' + d.finishLon : '';
  document.querySelectorAll('[data-finish-link]').forEach(a => { if (finishUrl) a.href = finishUrl; else a.hidden = true; });
  if (d.headAt && d.eventDate) {
    const at = new Date(d.eventDate + 'T' + d.headAt + ':00');
    const check = () => { if (!isNaN(at) && Date.now() >= at.getTime()) $('head-banner').hidden = false; };
    check(); setInterval(check, 30000);
  }

  async function post(url, body) {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
                                 body: JSON.stringify(body || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.error || 'Something went wrong.'); e.server = true; throw e; }
    return j;
  }
  const msg = $('trail-msg');
  function say(text, cls) { if (!msg) return; msg.hidden = !text; msg.className = 'tr-box ' + (cls || ''); msg.textContent = text; }

  // Start
  const startBtn = $('trail-start');
  if (startBtn) startBtn.addEventListener('click', async () => {
    startBtn.disabled = true;
    try { await post(d.startUrl); location.reload(); }
    catch (e) { startBtn.disabled = false; alertBox(e.server ? e.message : 'No signal: try again in a moment.'); }
  });
  function alertBox(text) {
    let p = $('trail-start-msg');
    if (!p) { p = document.createElement('p'); p.id = 'trail-start-msg'; p.className = 'small'; startBtn.after(p); }
    p.textContent = text;
  }

  // GPS
  let latest = null, watching = false;
  const gpsLine = $('trail-gps');
  function watch() {
    if (watching || !navigator.geolocation) return;
    watching = true;
    navigator.geolocation.watchPosition(p => {
      latest = { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, t: Date.now() };
      if (gpsLine) gpsLine.textContent = 'GPS ready (±' + Math.round(latest.acc * 3.28084) + ' ft).';
    }, err => {
      if (gpsLine) gpsLine.textContent = err.code === 1
        ? 'Location is off. Allow location for this site in your browser settings, then reload.' : 'Waiting for a GPS signal...';
    }, { enableHighAccuracy: true, maximumAge: 2000 });
  }

  // a few seconds of readings, the best kept (gps.js)
  function sample(seconds) {
    return new Promise(resolve => {
      const got = [], t0 = Date.now();
      const id = navigator.geolocation.watchPosition(p => got.push({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy }),
                                                     () => {}, { enableHighAccuracy: true, maximumAge: 0 });
      const tick = setInterval(() => {
        const s = (Date.now() - t0) / 1000;
        if (gpsLine) gpsLine.textContent = 'Checking where you are... ' + Math.max(0, Math.ceil(seconds - s)) + ' s';
        const fresh = latest && Date.now() - latest.t < 15000;   // a phone standing still may send no new reading
        if ((s >= seconds && (got.length >= 1 || fresh)) || s >= seconds * 2) {
          clearInterval(tick); navigator.geolocation.clearWatch(id);
          if (got.length) { const r = RallyGPS.summarize(got.length >= 3 ? got : got.concat(got)); resolve({ lat: r.lat, lon: r.lon, acc: r.acc }); }
          else resolve(latest ? { lat: latest.lat, lon: latest.lon, acc: latest.acc } : null);
        }
      }, 250);
    });
  }

  const qBox = $('trail-question'), qForm = $('trail-answer'), foundBtn = $('trail-found');
  async function send(claim) {
    try {
      const j = await post(d.foundUrl, claim);
      write(PKEY, null);
      if (j.status === 'found' || j.status === 'none') { location.reload(); return; }
      if (j.status === 'question' || j.status === 'wrong') {
        write(PKEY, Object.assign({}, claim, { asked: true }));       // keep the position for the answer
        qBox.hidden = false;
        qBox.querySelector('[data-q]').textContent = j.question;
        say(j.status === 'wrong' ? "That's not it. Look again." : '', j.status === 'wrong' ? 'tr-bad' : '');
        if (j.status === 'question') qForm.answer.focus();
        return;
      }
      say('Not here yet. Keep looking.', 'tr-bad');
    } catch (e) {
      if (e.server) { write(PKEY, null); say(e.message, 'tr-bad'); return; }
      write(PKEY, claim);
      say('No signal here. Your find is saved on this phone and will be checked when you have signal; your next clue appears then.', 'tr-warn');
    } finally { if (foundBtn) foundBtn.disabled = false; if (gpsLine && latest) gpsLine.textContent = 'GPS ready.'; }
  }
  if (foundBtn) {
    watch();
    foundBtn.addEventListener('click', async () => {
      foundBtn.disabled = true; say('', '');
      const at = await sample(5);
      if (!at) { foundBtn.disabled = false; say('No GPS position yet. Move to open sky and try again.', 'tr-bad'); return; }
      send({ key: d.key, lat: at.lat, lon: at.lon, accuracy_m: Math.round(at.acc * 10) / 10, client_uuid: uuid(),
             client_ts: new Date().toISOString() });
    });
  }
  if (qForm) qForm.addEventListener('submit', ev => {
    ev.preventDefault();
    const claim = read(PKEY);
    if (!claim) { qBox.hidden = true; return; }
    send(Object.assign({}, claim, { answer: qForm.answer.value, client_uuid: uuid() }));
  });

  // a claim saved without signal: send it when there's signal
  const pending = read(PKEY);
  if (pending && pending.key === d.key) {
    if (pending.asked) { qBox.hidden = false; send(pending); }
    else say('Your find is saved on this phone and will be checked when you have signal.', 'tr-warn');
  } else if (pending) write(PKEY, null);
  const retry = () => { const p = read(PKEY); if (p && !p.asked && p.key === d.key) send(p); };
  window.addEventListener('online', retry);
  setInterval(retry, 20000);
  if (pending && !pending.asked) retry();

  // an automatic place found from the track (track.js)
  document.addEventListener('run-fixes-sent', e => {
    if (((e.detail && e.detail.dealt) || []).some(x => x.kind === 'place')) location.reload();
  });

  // Help: the hint, or the place on a map (a second tap confirms; it costs points when found)
  document.querySelectorAll('[data-help]').forEach(b => {
    const label = b.textContent;
    b.addEventListener('click', async () => {
      if (!b.classList.contains('armed')) {
        document.querySelectorAll('[data-help].armed').forEach(x => { x.classList.remove('armed'); x.textContent = x.dataset.label; });
        b.dataset.label = label; b.classList.add('armed'); b.textContent = b.dataset.confirm;
        return;
      }
      b.disabled = true;
      try { await post(d.helpUrl, { kind: b.dataset.help }); location.reload(); }
      catch (e) { b.disabled = false; b.classList.remove('armed'); b.textContent = label;
                  say(e.server ? e.message : 'No signal: help needs signal. Try again in a moment.', 'tr-bad'); }
    });
  });

  // Lost? Show us the way to the finish
  const lostOpen = $('lost-open'), lostBox = $('lost-confirm');
  if (lostOpen) {
    lostOpen.addEventListener('click', () => { lostBox.hidden = false; });
    $('lost-no').addEventListener('click', () => { lostBox.hidden = true; });
    $('lost-yes').addEventListener('click', async () => {
      $('lost-yes').disabled = true;
      if (finishUrl) window.open(finishUrl, '_blank', 'noopener');
      try { await post(d.lostUrl); location.reload(); }
      catch (e) { write(LKEY, 1); lostBox.querySelector('p').textContent = 'No signal: the organizers will hear when you have signal. Head for ' + (d.finishName || 'the finish') + '.'; }
    });
  }
  const lostLater = read(LKEY);
  if (lostLater) post(d.lostUrl).then(() => { write(LKEY, null); location.reload(); }).catch(() => {});
})();
