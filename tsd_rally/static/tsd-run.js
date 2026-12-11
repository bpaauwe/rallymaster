// A TSD rally team's phone (tsd_live.py; docs/design/live-events.md, Phase 9): the rally time (this phone's
// clock corrected by the server's), each out point's out time as the car comes to it, and each checkpoint
// timed by GPS, at the moment the car was closest to it between two readings, with its result and message.
// Everything is kept in localStorage and sent when there's signal; a time once taken never changes, and a
// checkpoint passed again is ignored. track.js, loaded too, sends positions for the live board.
(function () {
  'use strict';
  const el = document.getElementById('tsd-data');
  if (!el) return;
  const D = JSON.parse(el.dataset.data), SC = D.scoring;
  const KEY = 'tsd:' + el.dataset.team;
  const R_M = 60;            // a checkpoint is passed within this of its position, unless it has its own radius
  const DIR_TOL = 60;        // a checkpoint with a direction counts only for a car heading within this of it
  const LEAVE_M = 25;        // ...and timed once the car is this much further from it than its closest
  const NEAR_OUT_M = 400;    // an out point's card shows within this
  const MAX_ACC = 30, MAX_GAP_MS = 60000;
  const DWELL_MS = 8000;     // an untimed time check (at the start) counts after this long near it: teams wait there
  const OUT_DWELL_MS = 5000; // ...and an out point after this long: the car has arrived and is waiting for its minute
  const OUT_LEAD_S = 10;     // a NEXTMIN out time is at least this far ahead of when the phone sees the arrival
  const $ = id => document.getElementById(id);

  // ---------- what's kept on the phone ----------
  let st = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })();
  st.times = st.times || {};       // line: {at, sent, ev}
  st.outs = st.outs || {};         // line: {out, src, sent}
  st.offset = st.offset || 0;      // server ms - phone ms
  Object.keys(D.times).forEach(l => { if (!st.times[l]) st.times[l] = { at: D.times[l], sent: true }; else st.times[l].sent = true; });
  Object.keys(D.outs).forEach(l => { st.outs[l] = { out: D.outs[l], src: 'server', sent: true }; });
  // a pre-run team's test run (D.test): it starts when it's ready, and every TOD/CZT out time moves by its
  // shift. The server's shift wins; one set here without signal waits in st.shift until it's sent.
  const T = D.test;
  if (T && T.shift != null) st.shift = { v: T.shift, sent: true };
  if (!T || (T.shift == null && st.shift && st.shift.sent)) delete st.shift;   // cleared (Start again elsewhere)
  const shift = () => (st.shift ? st.shift.v : 0);
  const waiting = () => !!T && !st.shift;           // a test run not started yet
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* full */ } };
  keep();

  // ---------- the rally time ----------
  const nowMs = () => Date.now() + st.offset;
  function clockOf(ms) { const d = new Date(ms); return d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds() + d.getMilliseconds() / 1000; }
  const pad = n => String(n).padStart(2, '0');
  function hms(sec) { const s = Math.floor(sec + 1e-6); return pad(Math.floor(s / 3600) % 24) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60); }
  async function sync() {
    try {
      const t0 = Date.now(), r = await fetch(el.dataset.timeUrl, { cache: 'no-store', credentials: 'same-origin' }), t1 = Date.now();
      const j = await r.json();
      if (j.ok && t1 - t0 < 3000) { st.offset = j.ms - (t0 + t1) / 2; st.synced = Date.now(); keep(); }
    } catch (e) { /* no signal: keep the last correction */ }
    const off = Math.round(st.offset / 1000);
    $('tsd-sync').textContent = !st.synced ? "Couldn't check the time yet: using this phone's clock."
      : Math.abs(off) >= 1 ? "Your phone's clock is corrected by " + Math.abs(off) + ' s.' : "Your phone's clock is right.";
  }

  // ---------- the route, and when this car is due ----------
  const secs = D.sections;
  const controls = [];
  secs.forEach((s, i) => s.controls.forEach(c => controls.push(Object.assign({ sec: i }, c))));
  const tagOf = line => { const c = controls.find(x => x.line === +line); return c ? c.tag : 'Out'; };
  function outClock(i, prevEnd) {
    const o = secs[i].out;
    if (!o) return prevEnd;
    if (o.kind === 'nextmin') return st.outs[o.line] ? st.outs[o.line].out : null;
    if (o.kind === 'rel') return prevEnd == null ? null : prevEnd + o.rel;
    if (waiting()) return null;                     // a test run: no out time until it starts
    return o.clock == null ? null : o.clock + shift();
  }
  // {line: due clock seconds}, as tsd_timing.due_times: from the last checkpoint, chained from this car's own times
  function dues() {
    const due = {};
    let prevEnd = null;
    secs.forEach((s, i) => {
      if (s.untimed) { s.controls.forEach(c => { due[c.line] = null; }); return; }   // keeps prevEnd as it was
      const base = outClock(i, prevEnd);
      let last = base;
      s.controls.forEach(c => {
        if (base == null || c.kind === 'off' || c.cp_sec == null) { due[c.line] = null; return; }
        const d = c.kind === 'out' ? base + c.elapsed : last + c.cp_sec;
        due[c.line] = d;
        last = st.times[c.line] ? st.times[c.line].at : d;
      });
      prevEnd = base != null && s.end != null ? base + s.end : null;
    });
    return due;
  }
  const pointsFor = diff => Math.min(SC.cap, Math.floor(Math.abs(diff) / SC.unit_s * SC.points + 0.5));
  // Which section the car is in: the last whose out point it has arrived at, or whose TOD out time has come
  function section() {
    let cur = 0;
    secs.forEach((s, i) => {
      if (!i || !s.out) return;
      if (st.times[s.out.line] || ((s.out.kind === 'tod' || s.out.kind === 'czt') && !waiting() && clockOf(nowMs()) >= s.out.clock + shift())) cur = i;
    });
    return cur;
  }
  // Is this checkpoint's result shown yet? At the checkpoint, or once the car reaches the next out point
  function shown(c) {
    if (SC.show === 'cp') return true;
    if (SC.show !== 'out') return false;
    return secs.some((s, i) => i > c.sec && s.out && st.times[s.out.line]);
  }
  function result(c, at) {
    if (c.kind === 'off') return { cls: 'tsd-off', text: 'off course', pts: SC.off_course };
    const due = dues()[c.line];
    if (due == null || !shown(c)) return null;
    const diff = at - due, pts = pointsFor(diff), s = Math.abs(diff);
    const t = s >= 60 ? Math.floor(s / 60) + ' min ' + Math.round(s % 60) + ' s' : Math.round(s) + ' s';
    return { cls: pts === 0 ? 'tsd-ontime' : diff < 0 ? 'tsd-early' : 'tsd-late', text: pts === 0 ? 'on time' : t + (diff < 0 ? ' early' : ' late'),
             pts: c.kind === 'check' ? null : pts, due };
  }

  // ---------- GPS: the moment the car passed each checkpoint and out point ----------
  const M_LAT = 111320;
  function local(a, ref) { return [(a[1] - ref[1]) * M_LAT * Math.cos(ref[0] * Math.PI / 180), (a[0] - ref[0]) * M_LAT]; }
  function dist(a, b) { const p = local(a, b); return Math.hypot(p[0], p[1]); }
  function bearing(a, b) { const p = local(b, a); return (Math.atan2(p[0], p[1]) * 180 / Math.PI + 360) % 360; }
  const turn = (a, b) => { const d = Math.abs(a - b) % 360; return d > 180 ? 360 - d : d; };
  // closest approach to point p on the line from fix a to fix b: {d (m), f (0..1 along it)}
  function closest(a, b, p) {
    const A = local([a.lat, a.lon], p), B = local([b.lat, b.lon], p);
    const dx = B[0] - A[0], dy = B[1] - A[1], L = dx * dx + dy * dy;
    const f = L ? Math.max(0, Math.min(1, -(A[0] * dx + A[1] * dy) / L)) : 0;
    return { d: Math.hypot(A[0] + f * dx, A[1] + f * dy), f };
  }
  const best = {};                 // line: {d, ms, ev}: the closest so far, until the car leaves it
  let prev = null;
  function targets() {
    const cur = section(), out = [];
    controls.forEach(c => { if (c.where && c.sec <= cur && !st.times[c.line]) out.push({ line: c.line, where: c.where, c, dwell: !!secs[c.sec].untimed, r: c.radius_m || R_M, dir: c.dir }); });
    secs.forEach((s, i) => { if (s.out && s.out.where && i <= cur + 1 && !st.times[s.out.line]) out.push({ line: s.out.line, where: s.out.where, out: s.out, sec: i, dwell: true, dwellMs: OUT_DWELL_MS, r: s.out.radius_m || R_M }); });
    return out;
  }
  let gps = null;                  // the last reading's accuracy, for the GPS line
  function onFix(p) {
    // the reading's own time, unless it's far from the phone's clock (some phones' are odd)
    const t = p.timestamp && Math.abs(p.timestamp - Date.now()) < 10000 ? p.timestamp : Date.now();
    const f = { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, ms: t + st.offset };
    gps = f.acc;
    if (f.acc > MAX_ACC) { paint(); return; }
    // the direction of travel since the last reading, once the car has moved far enough to tell
    const moved = prev && f.ms - prev.ms <= MAX_GAP_MS ? dist([f.lat, f.lon], [prev.lat, prev.lon]) : 0;
    const heading = moved >= 4 ? bearing([prev.lat, prev.lon], [f.lat, f.lon]) : null;
    targets().forEach(t => {
      const here = dist([f.lat, f.lon], t.where);
      let c = null;
      if (prev && f.ms - prev.ms <= MAX_GAP_MS) {
        const a = closest(prev, f, t.where);
        c = { d: a.d, ms: prev.ms + a.f * (f.ms - prev.ms), ev: [[prev.lat, prev.lon, Math.round(prev.ms)], [f.lat, f.lon, Math.round(f.ms)]] };
      } else c = { d: here, ms: f.ms, ev: [[f.lat, f.lon, Math.round(f.ms)]] };
      // a new closest (by a metre or more: a parked car's readings wander), or the first time in range
      // with a direction, only while heading that way (give or take DIR_TOL): a car on the road the other
      // way, or turning round, doesn't count
      const wrongWay = t.dir != null && (heading === null || turn(heading, t.dir) > DIR_TOL);
      if (c.d <= t.r && !wrongWay && (!best[t.line] || c.d < best[t.line].d - 1)) best[t.line] = Object.assign(c, { since: f.ms });
      const b = best[t.line];
      if (!b) return;
      // passed: out of range, or well past its closest; an untimed time check also once the car has
      // waited near it (at the start, before leaving)
      if (here > t.r || here > b.d + LEAVE_M || (t.dwell && here <= t.r && f.ms - b.since >= (t.dwellMs || DWELL_MS))) {
        delete best[t.line]; passed(t, b);
      }
    });
    prev = f;
    paint();
  }
  function passed(t, b) {
    if (st.times[t.line]) return;                       // once only
    const at = Math.round(clockOf(b.ms) * 100) / 100;
    st.times[t.line] = { at, sent: false, ev: b.ev };
    keep();
    if (t.out) { arrived(t.out, at); return; }
    show(t.c, at);
    send();
  }
  // A NEXTMIN out point: the server gives the out time (no two cars the same); without signal in 5 s,
  // the phone works it out. Shown once, it never changes.
  async function arrived(o, at) {
    if (o.kind !== 'nextmin') { send(); paint(); return; }
    let out = null;
    try {
      const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 5000);
      const r = await fetch(el.dataset.outUrl, { method: 'POST', credentials: 'same-origin', signal: ctl.signal,
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ line: o.line, arrived: at, now: clockOf(nowMs()) }) });
      clearTimeout(timer);
      const j = await r.json();
      if (j.ok) { out = j.out; st.outs[o.line] = { out, src: 'server', sent: true }; st.times[o.line].sent = true; }
    } catch (e) { /* no signal */ }
    if (out == null && !st.outs[o.line]) {
      out = Math.ceil(Math.max(at + SC.min_wait, clockOf(nowMs()) + OUT_LEAD_S) / 60) * 60;
      st.outs[o.line] = { out, src: 'phone', sent: false };
    }
    keep(); send(); paint();
    beep();
  }

  // ---------- sending ----------
  let sending = false;
  async function sendStart() {
    if (!T || !st.shift || st.shift.sent) return;
    try {
      const r = await fetch(T.start_url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ out: st.shift.out }) });
      const j = await r.json();
      if (j.ok && j.shift != null) { st.shift = { v: j.shift, sent: true }; keep(); }
    } catch (e) { /* later */ }
  }
  function startNow() {
    // the next whole minute is this car's out time at the first out point
    const now = clockOf(nowMs()), out = (Math.floor(now / 60) + 1) * 60;
    const o = secs.map(x => x.out).find(x => x && x.line === T.line);
    st.shift = { v: out - o.clock, out, sent: false };
    keep(); paint(); sendStart();
  }
  async function startAgain() {
    if (!window.confirm('Start again? This clears this test run: its checkpoint times and out times.')) return;
    try {
      const r = await fetch(T.restart_url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error);
      st = { times: {}, outs: {}, offset: st.offset, synced: st.synced }; keep();
      location.reload();
    } catch (e) { window.alert("Start again needs signal: try again when the phone has it."); }
  }
  async function send() {
    await sendStart();
    if (sending) return;
    const list = Object.keys(st.times).filter(l => !st.times[l].sent).map(l => {
      const t = { line: +l, at: st.times[l].at, evidence: st.times[l].ev || [] };
      if (st.outs[l] && st.outs[l].src === 'phone') t.out = st.outs[l].out;
      return t;
    });
    if (!list.length) return;
    sending = true;
    try {
      const r = await fetch(el.dataset.timesUrl, { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ times: list }) });
      const j = await r.json();
      if (j.ok) { list.forEach(t => { st.times[t.line].sent = true; if (st.outs[t.line]) st.outs[t.line].sent = true; }); keep(); }
    } catch (e) { /* later */ }
    sending = false;
    paint();
  }

  // ---------- the screen ----------
  function beep() {
    try {
      const a = new (window.AudioContext || window.webkitAudioContext)(), o = a.createOscillator(), g = a.createGain();
      o.frequency.value = 880; o.connect(g); g.connect(a.destination); g.gain.value = 0.2;
      o.start(); o.stop(a.currentTime + 0.25);
    } catch (e) { /* no sound */ }
    if (navigator.vibrate) { try { navigator.vibrate([120, 60, 120]); } catch (e) { /* fine */ } }
  }
  function show(c, at) {
    const r = result(c, at), box = $('tsd-hit-in'), dlg = $('tsd-hit');
    const bg = !r ? 'var(--surface-2)' : c.kind === 'off' ? 'var(--attn-bg)' : c.kind === 'check' ? 'var(--surface-2)' : r.cls === 'tsd-late' ? 'var(--danger-bg)' : r.cls === 'tsd-early' ? 'var(--accent-bg)' : 'var(--ok-bg-soft)';
    box.style.background = bg;
    box.replaceChildren();
    const add = (tag, cls, text) => { const x = document.createElement(tag); if (cls) x.className = cls; x.textContent = text; box.append(x); return x; };
    add('div', 'eyebrow', c.kind === 'off' ? 'Off-course checkpoint' : c.kind === 'check' ? 'Time check' : 'Checkpoint');
    add('div', 'tag', c.kind === 'check' ? c.tag.replace(/^TC/, 'TC') : c.tag);
    if (r) {
      const x = add('div', 'res ' + r.cls, c.kind === 'off' ? r.pts + ' points' : r.text);
      if (c.kind === 'check') add('div', '', 'not scored');
      else if (c.kind !== 'off') add('div', '', r.pts + ' point' + (r.pts === 1 ? '' : 's'));
      void x;
    }
    if (!r && c.kind === 'check') add('div', '', 'not scored \u00b7 the phone is timing');
    add('div', '', 'Passed at ' + hms(at) + (r && r.due != null ? ' · due ' + hms(r.due) : ''));
    if (c.message) add('div', 'msg', c.message);
    const ok = document.createElement('button'); ok.type = 'button'; ok.textContent = 'OK';
    ok.addEventListener('click', () => dlg.close());
    box.append(ok);
    if (!dlg.open) dlg.showModal();
    beep();
  }
  function paint() {
    const now = clockOf(nowMs());
    $('tsd-clock').firstChild.nodeValue = hms(now);
    const g = $('tsd-gps');
    if (gps == null) { g.textContent = 'Waiting for GPS\u2026'; g.className = 'small muted'; }
    else if (gps > MAX_ACC) { g.textContent = 'GPS too rough to time (\u00b1' + Math.round(gps) + ' m): the phone needs to see the sky.'; g.className = 'small tsd-off'; }
    else { g.textContent = 'GPS \u00b1' + Math.round(gps) + ' m'; g.className = 'small muted'; }
    const cur = section(), s = secs[cur];
    $('tsd-sec').textContent = s ? s.label : '';
    const base = s ? outClock(cur, null) : null;
    const next = secs.slice(cur + 1).find(x => x.out);
    // an untimed time check (at the start) isn't scored, so how far it is gives nothing away: it helps
    // a team see the phone is about to find it
    const tc = s && s.untimed ? s.controls.find(c => c.where && !st.times[c.line]) : null;
    if (tc) {
      const d = prev ? Math.round(dist([prev.lat, prev.lon], tc.where)) : null;
      $('tsd-sec-d').textContent = tc.tag + ': ' + (d == null ? 'waiting for GPS' : d <= R_M ? d + ' m away: wait a few seconds, or drive past it'
        : d + ' m away: come within ' + R_M + ' m');
      return paintRest(now, cur);
    }
    $('tsd-sec-d').textContent = (s && s.out ? s.out.name + (base != null ? ' \u00b7 out at ' + hms(base) : '') : '') +
      (next ? (s && s.out ? ' \u00b7 ' : '') + 'Next out point: ' + next.out.name + (next.out.kind === 'nextmin' ? ' (NEXTMIN)' : '') : '');
    paintRest(now, cur);
  }
  function paintRest(now, cur) {
    // the out card: an out point close by, or one the car is at and hasn't left yet. Out points are on the
    // sheets, so how far one is gives nothing away.
    let card = null;
    if (waiting()) {                                // a test run: the start card until it starts
      const i = secs.findIndex(x => x.out && x.out.line === T.line);
      const o = secs[i].out;
      card = { o, oc: null, i, d: prev && o.where ? dist([prev.lat, prev.lon], o.where) : null, arr: st.times[o.line], test: true };
    }
    secs.forEach((x, i) => {
      if (!x.out || card) return;
      const o = x.out, oc = outClock(i, null), arr = st.times[o.line];
      const d = prev && o.where ? dist([prev.lat, prev.lon], o.where) : null;
      const gone = oc != null && now >= oc + 30;
      if (!gone && (arr || (d != null && d <= NEAR_OUT_M))) card = { o, oc, i, d, arr };
    });
    const oc = $('tsd-out');
    if (card) {
      oc.hidden = false;
      const o = card.o;
      const isTest = T && o.line === T.line;
      $('tsd-out-h').textContent = (isTest ? 'Test run \u00b7 ' : 'Out point \u00b7 ') + o.name + (card.arr ? '' : card.d != null ? ' \u00b7 ' + Math.round(card.d) + ' m' : '');
      const body = $('tsd-out-body'); body.replaceChildren();
      const line = t => { const d = document.createElement('div'); d.style.fontSize = '15px'; d.textContent = t; body.append(d); return d; };
      if (card.test) {
        line("You're a pre-run team, so you start when you're ready: your out time is the next whole minute after you press Start. Every out time and checkpoint after it moves with it.");
        const b = document.createElement('button'); b.type = 'button'; b.className = 'btn primary tall'; b.textContent = 'Start when ready';
        b.style.cssText = 'width:100%;margin-top:12px'; b.addEventListener('click', startNow); body.append(b);
        line("The event's own time for car " + D.car + ' is ' + hms(o.clock) + '.').className = 'small muted';
        paintLog();
        return;
      }
      if (card.arr) line("You're at the out point: arrived " + hms(card.arr.at) + '.').style.fontWeight = '700';
      else line(o.kind === 'nextmin' ? 'Stop at the out point. Your out time is given when you arrive: the next minute at least '
                                       + SC.min_wait + ' s after.' : 'Stop at the out point.');
      if (card.oc != null) {
        line(o.kind === 'tod' || o.kind === 'czt' ? 'Your out time (car ' + D.car + '):' : 'Your out time:');
        const big = document.createElement('div'); big.className = 'tsd-big'; big.textContent = hms(card.oc); body.append(big);
        const left = card.oc - now;
        line(left > 0 ? 'Leave in ' + Math.floor(left / 60) + ':' + pad(Math.floor(left % 60)) : 'Go!').style.fontWeight = '700';
        if (o.kind === 'nextmin' && st.outs[o.line] && st.outs[o.line].src === 'phone') line('Worked out on this phone (no signal).').className = 'small muted';
        if (isTest) testLine(body);
      } else if (card.arr && o.kind === 'nextmin') line('Getting your out time\u2026');
      else if (o.kind !== 'nextmin') line('Your out time follows from the last section.');
      if (o.message) line(o.message);
    } else oc.hidden = true;
    paintLog();
  }
  // a started test run: how far it's moved, and Start again
  function testLine(where) {
    const p = document.createElement('div'); p.className = 'small muted'; p.style.marginTop = '8px';
    const m = Math.round(Math.abs(shift()) / 60);
    p.textContent = 'Test run: ' + (m >= 60 ? Math.floor(m / 60) + ' h ' + (m % 60) + ' min' : m + ' min') + ' ' +
      (shift() >= 0 ? 'after' : 'before') + " the event's time for car " + D.car + ': every out time and checkpoint is moved by that much. ';
    const a = document.createElement('button'); a.type = 'button'; a.textContent = 'Start again';
    a.style.cssText = 'background:none;border:0;padding:0;color:var(--link);text-decoration:underline;font:inherit;cursor:pointer';
    a.addEventListener('click', startAgain); p.append(a);
    where.append(p);
  }
  function paintLog() {
    const oc = $('tsd-out');
    if (T && st.shift && oc.hidden) {             // started, the out card gone: Start again stays at hand
      const box = $('tsd-test'); box.hidden = false; box.replaceChildren(); testLine(box);
    } else if ($('tsd-test')) $('tsd-test').hidden = true;
    // the log
    const rows = controls.filter(c => st.times[c.line]).sort((a, b) => st.times[b.line].at - st.times[a.line].at);
    const scored = controls.filter(c => c.kind !== 'check' && c.kind !== 'off');
    $('tsd-log-h').textContent = 'Checkpoints · ' + scored.filter(c => st.times[c.line]).length + ' of ' + scored.length;
    const tbl = $('tsd-log'); tbl.replaceChildren();
    let total = 0, all = true;
    rows.forEach(c => {
      const at = st.times[c.line].at, r = result(c, at);
      const tr = document.createElement('tr');
      const td = (cls, text) => { const x = document.createElement('td'); if (cls) x.className = cls; x.textContent = text; tr.append(x); return x; };
      td('n', c.tag); td('', hms(at));
      const cell = td('r', '');
      if (r) {
        const sp = document.createElement('span'); sp.className = r.cls; sp.textContent = r.text; cell.append(sp);
        if (r.pts != null) { cell.append(' · ' + r.pts); total += r.pts; }
        else if (c.kind === 'check') cell.append(' · not scored');
      } else if (c.kind === 'check') cell.textContent = 'not scored' + (st.times[c.line].sent ? '' : ' \u00b7 not sent yet');
      else { cell.textContent = st.times[c.line].sent ? '' : 'not sent yet'; all = false; }
      tbl.append(tr);
    });
    if (!rows.length) { const tr = document.createElement('tr'), x = document.createElement('td'); x.className = 'muted'; x.textContent = 'None yet.'; tr.append(x); tbl.append(tr); }
    $('tsd-total').textContent = rows.length && all && SC.show !== 'after' ? 'Total so far: ' + total + ' point' + (total === 1 ? '' : 's') : '';
  }

  // ---------- start ----------
  sync(); setInterval(sync, 60000);
  setInterval(paint, 250);
  setInterval(send, 10000);
  window.addEventListener('online', send);
  if (navigator.geolocation) navigator.geolocation.watchPosition(onFix, () => {}, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
  let wake = null;
  async function awake() { try { if (navigator.wakeLock && !wake && !document.hidden) { wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null; }); } } catch (e) { /* not offered */ } }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { awake(); sync(); } });
  awake(); paint(); send();
  window.TsdRun = { closest, pointsFor, dues: () => dues(), state: () => st, startNow };     // for tests
})();
