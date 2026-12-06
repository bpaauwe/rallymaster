// Automatic check-ins, the phone's part (run.py's /team/fixes, checkins_auto.py): while the event is
// running and the page is on screen, keep a fix every 20 m or 5 s and send them every 15 s. Fixes
// wait on the phone (localStorage) without signal and go later; the server judges them by their own
// time. A screen wake lock keeps the page on screen, and the tracking bar says what's happening.
// Nothing about where the stops are reaches the phone, but for the event area (the rectangle around
// them, widened by a margin): each reading is checked against it here, so the warning needs no signal.
(function () {
  'use strict';
  const cfg = document.getElementById('play-config'), bar = document.getElementById('track-bar');
  if (!cfg || !bar || !cfg.dataset.trackUrl || !navigator.geolocation) return;
  const URL_ = cfg.dataset.trackUrl, KEY = 'run-fixes-' + cfg.dataset.team;
  const MIN_M = 20, MIN_MS = 5000, SEND_MS = 15000, BATCH = 300, KEEP = 5000;
  const text = bar.querySelector('[data-track-text]');
  let last = null, sending = false, stopped = false, problem = '', watch = null, wake = null;

  const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; } };
  const write = q => { try { localStorage.setItem(KEY, JSON.stringify(q.slice(-KEEP))); } catch (e) { /* full */ } };

  // The live times are HH:MM on the event date, the event's own clock (this phone's, at the event)
  function at(hhmm) {
    if (!hhmm || !cfg.dataset.eventDate) return null;
    const d = new Date(cfg.dataset.eventDate + 'T' + hhmm + ':00');
    return isNaN(d) ? null : d;
  }
  const from = at(cfg.dataset.liveFrom), until = at(cfg.dataset.liveUntil);
  const hm = d => d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  function inWindow() {
    const now = new Date();
    return !(from && now < from) && !(until && now > until);
  }

  function metres(a, b) {
    const r = Math.PI / 180, x = (b.lon - a.lon) * r * Math.cos((a.lat + b.lat) / 2 * r), y = (b.lat - a.lat) * r;
    return Math.hypot(x, y) * 6371000;
  }

  function paint() {
    const waiting = read().length;
    let msg, on = false;
    if (stopped) msg = 'Tracking stopped: the event isn\'t taking positions now.';
    else if (problem) msg = problem;
    else if (from && new Date() < from) msg = 'Tracking starts at ' + hm(from) + '. Keep this page open.';
    else if (until && new Date() > until) msg = 'Tracking ended at ' + hm(until) + '.';
    else { on = true; msg = 'Tracking on · keep this screen on'; }
    if (on && waiting > 40) msg += ' · ' + waiting + ' positions waiting for signal';
    text.textContent = msg;
    bar.classList.toggle('off', !on);
    bar.hidden = false;
  }

  // The event area: two readings in a row outside show the warning, two back inside hide it
  // (area.py judges the board's flag the same way). The reading's accuracy counts in its favor, up to 20 m.
  const box = (cfg.dataset.area || '').split(',').map(Number), warn = document.getElementById('area-warn');
  const hasArea = box.length === 4 && box.every(v => !isNaN(v)) && warn;
  let outside = false, streak = 0;
  function pastEdge(lat, lon) {
    const r = Math.PI / 180, dy = Math.max(box[0] - lat, 0, lat - box[2]) * 111320,
      dx = Math.max(box[1] - lon, 0, lon - box[3]) * 111320 * Math.cos(lat * r);
    return Math.hypot(dx, dy);
  }
  function checkArea(c) {
    if (!hasArea) return;
    const o = pastEdge(c.latitude, c.longitude) > Math.min(20, c.accuracy || 0);
    streak = o === outside ? 0 : streak + 1;
    if (streak < 2) return;
    outside = o; streak = 0;
    warn.hidden = !outside;
    if (outside && navigator.vibrate) { try { navigator.vibrate([300, 150, 300]); } catch (e) { /* not allowed */ } }
  }

  function onFix(p) {
    problem = '';
    if (stopped || !inWindow()) { paint(); return; }
    checkArea(p.coords);
    const c = p.coords, f = { t: Math.round(p.timestamp || Date.now()), lat: c.latitude, lon: c.longitude,
      acc: c.accuracy, speed: c.speed === null ? undefined : c.speed, heading: c.heading === null || isNaN(c.heading) ? undefined : c.heading };
    if (last && f.t - last.t < MIN_MS && metres(last, f) < MIN_M) return;
    last = f;
    const q = read(); q.push(f); write(q);
    paint();
  }
  function onError(err) {
    problem = err && err.code === 1
      ? 'Location is off for this site. Allow it in the browser\'s settings, so stops count as you pass them.'
      : 'Waiting for GPS…';
    paint();
  }

  async function send() {
    if (sending || stopped) return;
    const q = read();
    if (!q.length) return;
    sending = true;
    const batch = q.slice(0, BATCH), sent = new Set(batch.map(f => f.t));
    try {
      const res = await fetch(URL_, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fixes: batch }) });
      if (res.ok || res.status === 400) write(read().filter(f => !sent.has(f.t)));   // 400: unusable, don't resend
      if (res.status === 403) { stopped = true; write([]); stop(); }
      if (res.ok) document.dispatchEvent(new CustomEvent('run-fixes-sent', { detail: await res.json().catch(() => ({})) }));
    } catch (e) { /* no signal: they wait */ }
    finally { sending = false; paint(); }
  }

  async function keepAwake() {
    try { if (navigator.wakeLock && !wake && !document.hidden) {
      wake = await navigator.wakeLock.request('screen');
      wake.addEventListener('release', () => { wake = null; });
    } } catch (e) { /* not allowed now (battery saver): the bar still asks */ }
  }
  function start() {
    if (watch === null) watch = navigator.geolocation.watchPosition(onFix, onError,
      { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
    keepAwake();
  }
  function stop() {
    if (watch !== null) navigator.geolocation.clearWatch(watch);
    watch = null;
    if (wake) wake.release().catch(() => {});
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    keepAwake();
    send();
  });
  window.addEventListener('online', send);
  setInterval(() => { paint(); send(); }, SEND_MS);
  paint();
  start();
  send();
})();
