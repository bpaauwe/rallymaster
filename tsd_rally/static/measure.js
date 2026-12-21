// Measure mode (drive_positions.measure, measuring.py): a measuring drive on a phone, for every route
// type but clue trails. The trip meter (static/tripmeter.js) adds up the distance driven, ignoring GPS
// wander while the car is stopped. The drive walks the route's lines in order, with the stops between
// them where they're placed: Here at a line saves the meter's reading (and, for a group drive, a TSD
// checkpoint or an out point, where it is); a stop's button saves where the stop is (and a marker's
// direction of travel). A photo spot takes a held capture instead: parked where the photo is taken,
// the phone averages its GPS readings for up to 30 s (gps.js), and the spot's photo can be taken there
// too. A stop that already has a position comes up by itself when the car is within NEAR_M of it, so
// a stop not placed after an instruction still gets asked for. A TSD checkpoint, out point or time
// check with a typed position (auto) is taken by itself as the car passes that position: its mileage
// there, its position kept (Here still takes it where the car is). A time check (nomile) is a position
// only, and doesn't start the trip meter. A line typed 0.00 after the start (restart) is 0.000 again. Stops... captures any stop out of order. Everything is kept in localStorage (photos in IndexedDB)
// (per route and version) until Save version, so it needs no signal on the road and survives the page
// being closed.
(function () {
  'use strict';
  const root = document.getElementById('measure');
  if (!root || !window.TripMeter) return;
  const TM = window.TripMeter;
  const walk = JSON.parse(root.dataset.walk);
  const allStops = JSON.parse(root.dataset.stops || '[]');
  const KEY = 'measure3:' + root.dataset.route + ':' + root.dataset.version;
  const M_PER_MI = 1609.344;
  const DIR_SPEED = 3.1;                 // m/s (7 mph): below it, the phone's own course isn't trusted
  const $ = id => document.getElementById(id);
  const firstLine = walk.findIndex(x => x.type === 'line');

  const NEAR_M = 300, AWAY_M = 400;      // a stop with a position comes up within NEAR_M, and goes again past AWAY_M
  const blank = () => ({ started: false, from: Math.max(0, firstLine), meter: TM.fresh(), offset: 0, taps: [], extra: {}, passed: {}, track: [] });
  let st = load() || blank();
  // taps (in walk order): [{key, where: "lat,lon" | null (skipped), mileage, offset, acc, dir, auto}]
  // extra (from Stops...): {key: {where, mileage, acc, dir}}
  let fix = null, wake = null, moving = false, lastTap = 0;

  function load() { try { const s = JSON.parse(localStorage.getItem(KEY)); return s && s.meter ? Object.assign({ extra: {}, passed: {} }, s) : null; } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* full: keep going in memory */ } }
  const miles = () => Math.max(0, (st.meter.meters - st.offset) / M_PER_MI);
  const isLine = x => x && x.type === 'line';
  // The route starts at the first Here on a line with a mileage: before that the phone may be at home,
  // miles away (a time check, a position only, doesn't start it)
  const started = () => st.taps.some(t => { const x = walk.find(y => y.key === t.key); return t.where && isLine(x) && !x.nomile; });
  const nextIndex = () => (st.from || 0) + st.taps.length;
  const mileageOf = r => { const v = parseFloat(String(r && r.mileage || '').replace(/^@/, '')); return isFinite(v) ? v : null; };
  // The first Here's mileage: the start line's own (0.000 at the route's start, or where a section is re-measured)
  const startMileage = r => r.restart || walk.indexOf(r) === firstLine ? 0 : (mileageOf(r) || 0);
  const here_ = () => fix.lat.toFixed(6) + ',' + fix.lon.toFixed(6);

  // The direction of travel, degrees from north: the phone's course when moving, else the last 30 m driven
  function bearing(a, b) {
    const r = Math.PI / 180, y = Math.sin((b[1] - a[1]) * r) * Math.cos(b[0] * r);
    const x = Math.cos(a[0] * r) * Math.sin(b[0] * r) - Math.sin(a[0] * r) * Math.cos(b[0] * r) * Math.cos((b[1] - a[1]) * r);
    return (Math.atan2(y, x) / r + 360) % 360;
  }
  function direction() {
    if (!fix) return null;
    if (typeof fix.heading === 'number' && isFinite(fix.heading) && (fix.speed || 0) >= DIR_SPEED) return Math.round(fix.heading) % 360;
    const me = [fix.lat, fix.lon];
    for (let i = st.track.length - 1; i >= 0; i--) {
      if (TM.dist(st.track[i], me) >= 30) return Math.round(bearing(st.track[i], me)) % 360;
    }
    return null;
  }
  const COMPASS = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest'];
  const compass = d => COMPASS[Math.round(d / 45) % 8];
  const ARROWS = ['\u2191', '\u2197', '\u2192', '\u2198', '\u2193', '\u2199', '\u2190', '\u2196'];

  function onFix(p) {
    const c = p.coords;
    const f = { lat: c.latitude, lon: c.longitude, acc: c.accuracy, speed: c.speed, heading: c.heading, t: p.timestamp || Date.now() };
    fix = f;
    if (cap && Date.now() - cap.start <= CAP_MS && c.accuracy <= 50) cap.fixes.push({ lat: c.latitude, lon: c.longitude, acc: c.accuracy });
    const added = TM.step(st.meter, f);
    moving = added > 0 || (typeof c.speed === 'number' && c.speed >= TM.WALK);
    if (st.started) passTyped(f);
    if (added > 0 && started()) {                      // the route's line starts at the start, not at home
      const last = st.track[st.track.length - 1], pt = [+f.lat.toFixed(6), +f.lon.toFixed(6)];
      if (!last || TM.dist(last, pt) >= 5) st.track.push(pt);
    }
    keep(); paint();
  }
  function onErr(e) {
    $('ms-gps').textContent = e.code === 1 ? 'Location off' : 'No GPS';
    $('ms-gps').className = 'gps bad';
    $('ms-status').textContent = e.code === 1 ? 'Turn on location for this site to measure.' : '';
  }
  async function awake() {
    try { if (navigator.wakeLock && !wake && !document.hidden) { wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null; }); } }
    catch (e) { /* not offered: the screen may sleep */ }
  }
  function begin() {
    if (!navigator.geolocation) { $('ms-status').textContent = "This phone can't share its location."; return; }
    navigator.geolocation.watchPosition(onFix, onErr, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    awake();
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && st.started) awake(); });

  // A stop with a position that hasn't been captured or skipped, close to the car: it comes up by itself
  let nearStop = null;
  function findNear() {
    if (!fix || !st.started) { nearStop = null; return; }
    const got = {};
    measured().forEach(m => { got[m.key] = 1; });
    const walkNext = walk[nextIndex()];
    if (nearStop && (got[nearStop.key] || st.passed[nearStop.key] || TM.dist([fix.lat, fix.lon], nearStop.where) > AWAY_M)) nearStop = null;
    if (nearStop) return;
    let best = null, bestD = NEAR_M;
    allStops.forEach(s => {
      if (!s.where || s.trap || got[s.key] || st.passed[s.key] || (walkNext && walkNext.key === s.key)) return;
      const d = TM.dist([fix.lat, fix.lon], s.where);
      if (d <= bestD) { best = s; bestD = d; }
    });
    nearStop = best;
  }

  // A stop already captured from Stops... is passed over when the drive comes to it
  function passCaptured() {
    let x = walk[nextIndex()];
    while (x && x.type === 'stop' && st.extra[x.key]) {
      st.taps.push({ key: x.key, where: null, mileage: null, offset: st.offset, auto: true });
      x = walk[nextIndex()];
    }
  }

  // A line with a typed position (auto): the closest the car comes to it, on the stretch between
  // readings, within AUTO_M; taken once the car is PAST_M farther away than that
  const AUTO_M = 75, PAST_M = 25;
  let typed = null;
  function closest(a, b, q) {          // the point on a-b nearest q: {t (0..1 along a-b), d (meters)}
    const kx = Math.cos(q[0] * Math.PI / 180) * 111320, ky = 110540;
    const ax = (a[1] - q[1]) * kx, ay = (a[0] - q[0]) * ky, bx = (b[1] - q[1]) * kx, by = (b[0] - q[0]) * ky;
    const vx = bx - ax, vy = by - ay, len = vx * vx + vy * vy;
    const t = len ? Math.max(0, Math.min(1, -(ax * vx + ay * vy) / len)) : 0;
    return { t, d: Math.hypot(ax + t * vx, ay + t * vy) };
  }
  function passTyped(f) {
    const x = walk[nextIndex()];
    if (nearStop || !isLine(x) || !x.auto || !x.where || !(f.acc <= TM.MAX_ACC)) { typed = null; return; }
    const p = [f.lat, f.lon], meters = st.meter.meters;
    if (!typed || typed.key !== x.key) typed = { key: x.key, best: null, prev: null };
    let d = TM.dist(p, x.where), m = meters;
    if (typed.prev) { const c = closest(typed.prev.pt, p, x.where); d = c.d; m = typed.prev.meters + c.t * (meters - typed.prev.meters); }
    typed.prev = { pt: p, meters };
    if (d <= AUTO_M && (!typed.best || d < typed.best.d)) typed.best = { d, meters: m };
    if (typed.best && TM.dist(p, x.where) > typed.best.d + PAST_M) {
      take(x, typed.best.meters, x.where[0].toFixed(6) + ',' + x.where[1].toFixed(6), true);
      typed = null;
      if (navigator.vibrate) { try { navigator.vibrate([60, 80, 60]); } catch (e) { /* fine */ } }
    }
  }
  // Record line x at the meter reading `at` (meters), at position `where`
  function take(x, at, where, auto) {
    if (x.nomile) { st.taps.push({ key: x.key, where, mileage: null, offset: st.offset, typed: auto }); return; }
    if (!started()) {                                // the start: the line's own mileage here, and the line starts here
      st.offset = at - startMileage(x) * M_PER_MI;
      st.track = [where.split(',').map(Number)];
    } else if (x.restart) st.offset = at;           // typed 0.00, or a later section: 0.000 again
    st.taps.push({ key: x.key, where, mileage: x.note ? null : +Math.max(0, (at - st.offset) / M_PER_MI).toFixed(3),
                   offset: st.offset, typed: auto });
  }

  function heading(x) {
    if (isLine(x)) {
      if (x.nomile) return 'Time check \u00b7 position only' + typedAway(x);
      // a checkpoint or out point has its tag (CP 1, Out point) beside this
      let h = x.tag ? (x.tag.startsWith('CP') ? 'Checkpoint \u00b7 ' : '') : (x.note ? 'Note' : 'Instruction ' + x.num) + ' \u00b7 ';
      if (!x.note) h += 'typed ' + (x.mileage || 'none');
      else h = 'Note';
      if (!started()) h += ' \u00b7 sets ' + startMileage(x).toFixed(3);
      else if (x.restart) h += ' \u00b7 restarts at 0.000';
      return h + typedAway(x);
    }
    let h = x.name + (x.kind === 'question' ? ' \u00b7 optional' : '');
    if (x.nearby && fix) h += ' \u00b7 ' + Math.round(TM.dist([fix.lat, fix.lon], x.where) * 3.28084 / 10) * 10 + ' ft away \u00b7 Skip if not now';
    else if (x.at != null) h += ' \u00b7 at ' + x.at.toFixed(2);
    return h;
  }
  function typedAway(x) {          // how far the typed position is
    if (!x.auto || !x.where || !fix) return '';
    const ft = TM.dist([fix.lat, fix.lon], x.where) * 3.28084;
    return ' \u00b7 typed spot ' + (ft >= 2640 ? (ft / 5280).toFixed(1) + ' mi' : Math.round(ft / 10) * 10 + ' ft') + ' away';
  }
  function paint() {
    passCaptured();
    findNear();
    $('ms-odo').textContent = started() ? miles().toFixed(3) : '-.---';
    $('ms-moving').textContent = started() ? (moving ? 'moving' : 'stopped') : 'starts at the first Here';
    if (fix) {
      $('ms-gps').textContent = 'GPS \u00b1' + Math.round(fix.acc * 3.28084) + ' ft';
      $('ms-gps').className = 'gps' + (fix.acc > TM.MAX_ACC ? ' bad' : '');
    } else if (!$('ms-gps').textContent) $('ms-gps').textContent = 'Waiting for GPS\u2026';
    const x = nearStop ? Object.assign({ type: 'stop', nearby: true }, nearStop) : walk[nextIndex()];
    const btn = $('ms-here'), box = $('ms-next');
    btn.disabled = !x || !fix;
    $('ms-skip').disabled = !x;
    $('ms-undo').disabled = !st.taps.some(t => !t.auto);
    const kind = !x ? '' : x.type === 'stop' ? 'stop' : x.tag ? 'cp' : '';
    box.className = 'ms-next' + (kind ? ' ' + kind : '');
    btn.className = 'ms-here' + (kind ? ' ' + kind : '');
    if (x) {
      const h = $('ms-next-h');
      h.replaceChildren();
      if (x.tag) { const t = document.createElement('span'); t.className = 'ms-tag'; t.textContent = x.tag; h.append(t); }
      h.append(heading(x));
      $('ms-next-t').textContent = x.type === 'stop' ? (x.title || x.stop) : x.text;
      $('ms-next-d').textContent = x.type === 'stop' ? x.details
        : x.auto ? 'Taken by itself as you pass the typed position, which is kept. Here takes it where you are instead.' : '';
      let label = x.label;
      if (x.kind === 'marker' && fix) { const d = direction(); if (d !== null) label += '\n' + 'heading ' + compass(d) + ', ' + d + '\u00b0'; }
      btn.textContent = label;
      btn.style.whiteSpace = 'pre-line';
    } else {
      $('ms-next-h').textContent = 'All done';
      $('ms-next-t').textContent = 'Everything is measured or skipped. Tap Done to save.';
      $('ms-next-d').textContent = '';
      btn.textContent = 'Here';
    }
    const n = measured().length;
    $('ms-open').textContent = n ? 'Done (' + n + ')\u2026' : 'Done\u2026';
    $('ms-save').disabled = !n;
    $('ms-save').textContent = n ? 'Save version (' + n + ' measured)' : 'Save version';
    paintDone();
    paintStops();
  }
  // What will be saved: [{key, where, mileage, acc, dir}], a stop captured twice keeps the last
  function measured() {
    const out = {};
    st.taps.forEach(t => { if (t.where) out[t.key] = t; });
    Object.keys(st.extra).forEach(k => { out[k] = st.extra[k]; });
    return Object.keys(out).map(k => Object.assign({ key: k }, out[k]));
  }
  function paintDone() {
    const done = $('ms-done');
    done.replaceChildren();
    const list = st.taps.filter(t => !t.auto).map(t => ({ t, x: walk.find(y => y.key === t.key) }))
      .concat(Object.keys(st.extra).map(k => ({ t: st.extra[k], x: allStops.find(y => y.key === k) })));
    if (!list.length) { const p = document.createElement('p'); p.style.color = 'var(--subtle)'; p.textContent = 'Nothing measured yet.'; done.append(p); }
    list.reverse().forEach(({ t, x }) => {
      if (!x) return;
      const d = document.createElement('div');
      d.className = 'done';
      const mark = document.createElement('span'); mark.className = t.where ? 'ok' : 'skip'; mark.textContent = t.where ? '\u2713' : '\u2013';
      const nb = document.createElement('b'); nb.textContent = isLine(x) ? (x.tag || x.num || '') : x.stop;
      const tt = document.createElement('span'); tt.className = 't'; tt.textContent = isLine(x) ? x.text : (x.title || x.name);
      const m = document.createElement('span');
      if (!t.where) m.textContent = 'skipped';
      else if (isLine(x)) m.textContent = (t.mileage == null ? 'position' : t.mileage.toFixed(3) + ' (' + (x.mileage || 'none') + ')') +
        (t.typed ? ' \u00b7 at typed spot' : '');
      else m.textContent = (t.dir != null ? ARROWS[Math.round(t.dir / 45) % 8] + ' ' : '') + (t.mileage != null ? t.mileage.toFixed(3) : 'position') +
        (t.samples > 1 ? ' \u00b7 \u00b1' + Math.round(t.acc) + ' m' : '') + (t.photo ? ' \u00b7 photo' : '');
      d.append(mark, nb, tt, m); done.append(d);
    });
  }
  function paintStops() {
    const box = $('ms-stop-rows');
    if (!box) return;
    const got = {};
    measured().forEach(m => { got[m.key] = m; });
    if (box.childElementCount !== allStops.length) {
      box.replaceChildren(...allStops.map(s => {
        const d = document.createElement('div'); d.className = 'stop';
        const k = document.createElement('span'); k.className = 'k'; k.textContent = s.stop;
        const t = document.createElement('span'); t.className = 't';
        const small = document.createElement('small');
        t.append(s.title || s.name, small);
        const b = document.createElement('button'); b.type = 'button'; b.textContent = 'Here';
        b.addEventListener('click', () => captureExtra(s));
        d.append(k, t, b);
        return d;
      }));
    }
    [...box.children].forEach((d, i) => {
      const s = allStops[i], g = got[s.key];
      d.querySelector('small').textContent = g ? '\u2713 captured' + (g.mileage != null ? ' at ' + g.mileage.toFixed(3) : '')
        : s.trap ? 'On a trap (' + s.key.replace(/^S:/, '') + '): off the course' : s.walk ? 'On the course' + (s.at != null ? ' at ' + s.at.toFixed(2) : '')
        : 'Not placed on the course';
      d.querySelector('button').disabled = !fix;
    });
  }

  function tapFeedback() {
    const b = $('ms-here'); b.classList.add('hit'); setTimeout(() => b.classList.remove('hit'), 180);
    if (navigator.vibrate) { try { navigator.vibrate(60); } catch (e) { /* fine */ } }
  }
  function here() {
    const now = Date.now();
    if (now - lastTap < 700) return;                   // one tap, however the finger lands
    if (nearStop && fix) { lastTap = now; const s = nearStop; captureExtra(s); if (s.kind !== 'photo') tapFeedback(); return; }
    const x = walk[nextIndex()];
    if (!x || !fix) return;
    lastTap = now;
    if (x.kind === 'photo' && $('ms-cap')) { openCapture(x, false); return; }
    if (isLine(x)) {
      typed = null;
      take(x, st.meter.meters, here_(), false);
    } else {
      st.taps.push({ key: x.key, where: here_(), mileage: started() ? +miles().toFixed(3) : null, offset: st.offset,
                     acc: Math.round(fix.acc * 10) / 10, dir: x.kind === 'marker' ? direction() : null });
    }
    keep(); paint(); tapFeedback();
  }
  function captureExtra(s) {
    if (!fix) return;
    if (s.kind === 'photo' && $('ms-cap')) { if ($('ms-stop-list') && $('ms-stop-list').open) $('ms-stop-list').close(); openCapture(s, true); return; }
    st.extra[s.key] = { where: here_(), mileage: started() ? +miles().toFixed(3) : null,
                        acc: Math.round(fix.acc * 10) / 10, dir: s.kind === 'marker' ? direction() : null };
    keep(); paint();
    if (navigator.vibrate) { try { navigator.vibrate(60); } catch (e) { /* fine */ } }
  }
  function skip() {
    if (nearStop) { st.passed[nearStop.key] = true; nearStop = null; keep(); paint(); return; }
    const x = walk[nextIndex()];
    if (!x) return;
    st.taps.push({ key: x.key, where: null, mileage: null, offset: st.offset });
    keep(); paint();
  }
  function undo() {
    while (st.taps.length && st.taps[st.taps.length - 1].auto) st.taps.pop();
    const gone = st.taps.pop();
    if (!gone) return;
    while (st.taps.length && st.taps[st.taps.length - 1].auto) st.taps.pop();   // and the stops passed over after it
    const prev = st.taps[st.taps.length - 1];
    st.offset = prev ? prev.offset : 0;
    if (!started()) st.track = [];
    keep(); paint();
  }

  // ---------- a photo spot's held capture, and its photo ----------
  const CAP_MS = 30000, MAX_SIDE = 1600;
  let cap = null, capTimer = null;
  function idb() {
    return new Promise((ok, no) => {
      if (!window.indexedDB) { no(new Error('no IndexedDB')); return; }
      const r = indexedDB.open('measure-photos', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('photos');
      r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
    });
  }
  async function photoDo(mode, key, value) {
    const db = await idb();
    return new Promise((ok, no) => {
      const tx = db.transaction('photos', mode === 'get' ? 'readonly' : 'readwrite'), os = tx.objectStore('photos');
      const r = mode === 'get' ? os.get(key) : mode === 'put' ? os.put(value, key) : os.delete(key);
      r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
    });
  }
  const photoKey = k => KEY + ':' + k;
  function openCapture(x, extra) {
    cap = { item: x, extra, fixes: [], start: Date.now(), mileage: started() ? +miles().toFixed(3) : null, photo: null };
    $('ms-cap-h').textContent = 'Capturing ' + x.stop + (x.title ? ': ' + x.title : '');
    $('ms-cap-img').hidden = true; $('ms-cap-ph').hidden = false; $('ms-cap-photo-t').textContent = 'Take the photo';
    $('ms-cap').showModal();
    clearInterval(capTimer); capTimer = setInterval(paintCap, 500); paintCap();
  }
  function paintCap() {
    if (!cap) return;
    const left = Math.max(0, CAP_MS - (Date.now() - cap.start));
    $('ms-cap-bar').style.width = Math.round(100 * (1 - left / CAP_MS)) + '%';
    const n = cap.fixes.length;
    if (n >= 3) $('ms-cap-acc').textContent = '\u00b1' + Math.round(RallyGPS.summarize(cap.fixes).acc) + ' m';
    else $('ms-cap-acc').textContent = n ? 'Getting readings\u2026' : 'Waiting for GPS\u2026';
    $('ms-cap-n').textContent = n + ' reading' + (n === 1 ? '' : 's') + ' \u00b7 ' + Math.round((CAP_MS - left) / 1000) + ' s' + (left ? '' : ' \u00b7 done');
    $('ms-cap-save').disabled = n < 3;
  }
  function closeCapture() { clearInterval(capTimer); cap = null; if ($('ms-cap').open) $('ms-cap').close(); }
  async function saveCapture() {
    if (!cap || cap.fixes.length < 3) return;
    const r = RallyGPS.summarize(cap.fixes), x = cap.item;
    const t = { where: r.lat.toFixed(7) + ',' + r.lon.toFixed(7), mileage: cap.mileage, acc: Math.round(r.acc * 10) / 10,
                samples: r.n, spread: Math.round(r.spread * 10) / 10, photo: !!cap.photo };
    if (cap.photo) {
      try { await photoDo('put', photoKey(x.key), cap.photo); }
      catch (e) { t.photo = false; $('ms-status').textContent = "The photo couldn't be kept on this phone: take it on the Photo spots page."; }
    }
    if (cap.extra) st.extra[x.key] = t;
    else st.taps.push(Object.assign({ key: x.key, offset: st.offset }, t));
    closeCapture(); keep(); paint(); tapFeedback();
  }
  async function shrink(file) {
    try {
      const url = URL.createObjectURL(file);
      const img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
      URL.revokeObjectURL(url);
      const k = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      return (await new Promise(r => c.toBlob(r, 'image/jpeg', 0.85))) || file;
    } catch (e) { return file; }
  }
  if ($('ms-cap')) {
    $('ms-cap-photo').addEventListener('click', () => $('ms-cap-file').click());
    $('ms-cap-file').addEventListener('change', async () => {
      const f = $('ms-cap-file').files[0];
      $('ms-cap-file').value = '';
      if (!f || !cap) return;
      $('ms-cap-photo-t').textContent = 'Preparing the photo\u2026';
      cap.photo = await shrink(f);
      const img = $('ms-cap-img'); img.src = URL.createObjectURL(cap.photo); img.hidden = false; $('ms-cap-ph').hidden = true;
      $('ms-cap-photo-t').textContent = 'Photo ready (' + Math.round(cap.photo.size / 1024) + ' KB) \u00b7 take again';
    });
    $('ms-cap-save').addEventListener('click', saveCapture);
    $('ms-cap-cancel').addEventListener('click', closeCapture);
    $('ms-cap').addEventListener('cancel', () => { clearInterval(capTimer); cap = null; });
  }
  async function uploadPhotos(taps, say) {
    for (const k of Object.keys(taps)) {
      if (!taps[k].photo) { delete taps[k].photo; continue; }
      const blob = await photoDo('get', photoKey(k)).catch(() => null);
      if (!blob) { delete taps[k].photo; continue; }
      say('Uploading the photo for ' + k.replace(/^S:/, '') + '\u2026');
      const fd = new FormData(); fd.append('photo', blob, 'photo.jpg');
      const res = await fetch(root.dataset.photoUrl, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRF-Token': root.dataset.csrf }, body: fd });
      const j = await res.json().catch(() => ({}));
      if (!res.ok || !j.ok) throw new Error(j.error || 'The photo for ' + k.replace(/^S:/, '') + " couldn't be uploaded (" + res.status + ').');
      taps[k].photo = j.name;
    }
  }
  async function forgetPhotos() {
    for (const m of measured()) if (m.photo) await photoDo('delete', photoKey(m.key)).catch(() => {});
  }

  async function save() {
    const taps = {};
    measured().forEach(m => { taps[m.key] = { where: m.where, mileage: m.mileage, acc: m.acc, dir: m.dir, samples: m.samples, spread: m.spread, photo: m.photo }; });
    const say = t => { $('ms-list-status').textContent = t; };
    $('ms-save').disabled = true;
    say('Saving\u2026');
    try {
      try { await uploadPhotos(taps, say); }
      catch (e) { if (e instanceof TypeError) throw e; say(e.message + ' Your measurements are kept on this phone.'); paint(); return; }
      const res = await fetch(root.dataset.saveUrl, { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf },
        body: JSON.stringify({ version: +root.dataset.version, taps, track: st.track,
                               from_start: (st.from || 0) <= firstLine && started() }) });
      const j = await res.json().catch(() => ({}));
      if (!res.ok || !j.ok) { say(j.error || 'It could not be saved (' + res.status + '). Your measurements are kept on this phone.'); paint(); return; }
      await forgetPhotos();
      localStorage.removeItem(KEY);
      location.href = j.next;
    } catch (e) {
      say('No signal: your measurements are kept on this phone. Save again when you have signal.');
      paint();
    }
  }

  // Here reacts as the finger touches it, so a tap in a moving car isn't lost to a slip of the finger
  $('ms-here').addEventListener('pointerdown', e => { e.preventDefault(); here(); });
  $('ms-here').addEventListener('click', e => { if (e.detail === 0) here(); });      // the keyboard
  // Start at: any instruction with a mileage, to measure a part of the route or re-measure one
  const pick = $('ms-from');
  walk.forEach((r, i) => {
    if (!isLine(r) || r.note || (i !== firstLine && !r.restart && mileageOf(r) === null)) return;
    const o = document.createElement('option');
    o.value = i;
    o.textContent = (r.tag || r.num) + '. ' + (i === firstLine || r.restart ? '0.00' : r.mileage) + ' \u00b7 ' + r.text;
    pick.append(o);
  });
  pick.value = String(st.from || Math.max(0, firstLine));
  $('ms-start').addEventListener('click', () => { st.from = +pick.value || 0; st.started = true; keep(); show(); });
  $('ms-skip').addEventListener('click', skip);
  $('ms-undo').addEventListener('click', undo);
  $('ms-open').addEventListener('click', () => { $('ms-list-status').textContent = ''; $('ms-list').showModal(); });
  $('ms-close').addEventListener('click', () => $('ms-list').close());
  if ($('ms-stops')) {
    $('ms-stops').addEventListener('click', () => $('ms-stop-list').showModal());
    $('ms-stops-close').addEventListener('click', () => $('ms-stop-list').close());
  }
  $('ms-save').addEventListener('click', save);
  $('ms-reset').addEventListener('click', () => {
    if (!confirm('Start again? The measurements on this phone are thrown away.')) return;
    forgetPhotos(); st = blank(); keep(); $('ms-list').close();
    pick.value = String(Math.max(0, firstLine)); $('ms-run').hidden = true; $('ms-intro').hidden = false;      // choose where to start again
  });
  let watching = false;
  function show() { $('ms-intro').hidden = true; $('ms-run').hidden = false; if (!watching) { watching = true; begin(); } paint(); }
  if (st.started) show();
})();
