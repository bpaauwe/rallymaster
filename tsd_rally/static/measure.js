// Measure mode (drive_positions.measure): a measuring drive on a phone. The trip meter
// (static/tripmeter.js) adds up the distance driven, ignoring GPS wander while the car is stopped;
// Here at each instruction saves where it is and the meter's reading. Everything is kept in
// localStorage (per route and version) until Save version, so it needs no signal on the road and
// survives the page being closed.
(function () {
  'use strict';
  const root = document.getElementById('measure');
  if (!root || !window.TripMeter) return;
  const TM = window.TripMeter;
  const rows = JSON.parse(root.dataset.rows);
  const KEY = 'measure2:' + root.dataset.route + ':' + root.dataset.version;
  const M_PER_MI = 1609.344;
  const $ = id => document.getElementById(id);

  const blank = () => ({ started: false, from: 0, meter: TM.fresh(), offset: 0, taps: [], track: [] });
  let st = load() || blank();
  // taps: [{line, where: "lat,lon" | null (skipped), mileage: number | null, offset}]
  let fix = null, wake = null, moving = false, lastTap = 0;

  function load() { try { const s = JSON.parse(localStorage.getItem(KEY)); return s && s.meter ? s : null; } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* full: keep going in memory */ } }
  const miles = () => Math.max(0, (st.meter.meters - st.offset) / M_PER_MI);
  const started = () => st.taps.some(t => t.where);   // the route starts at the first Here
  const nextIndex = () => (st.from || 0) + st.taps.length;     // lines are measured in order, from the chosen one
  // A line's mileage as a number (the typed or last measured one), or null
  const mileageOf = r => { const v = parseFloat(String(r && r.mileage || '').replace(/^@/, '')); return isFinite(v) ? v : null; };
  // The first Here's mileage: the start line's own (0.000 at the route's start, or where a section is re-measured)
  const startMileage = r => r.restart || rows.indexOf(r) === 0 ? 0 : (mileageOf(r) || 0);

  function onFix(p) {
    const c = p.coords;
    const f = { lat: c.latitude, lon: c.longitude, acc: c.accuracy, speed: c.speed, t: p.timestamp || Date.now() };
    fix = f;
    const added = TM.step(st.meter, f);
    moving = added > 0 || (typeof c.speed === 'number' && c.speed >= TM.WALK);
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

  function paint() {
    // Before the first Here, the phone may be at home, miles from the start: no mileage yet
    $('ms-odo').textContent = started() ? miles().toFixed(3) : '-.---';
    $('ms-moving').textContent = started() ? (moving ? 'moving' : 'stopped') : 'starts at the first Here';
    if (fix) {
      $('ms-gps').textContent = 'GPS ±' + Math.round(fix.acc * 3.28084) + ' ft';
      $('ms-gps').className = 'gps' + (fix.acc > TM.MAX_ACC ? ' bad' : '');
    } else if (!$('ms-gps').textContent) $('ms-gps').textContent = 'Waiting for GPS…';
    const i = nextIndex(), r = rows[i];
    $('ms-here').disabled = !r || !fix;
    $('ms-skip').disabled = !r;
    $('ms-undo').disabled = !st.taps.length;
    if (r) {
      $('ms-next-h').textContent = (r.note ? 'Note' : 'Instruction ' + r.num) + (r.note ? '' : ' · typed ' + (r.mileage || 'none')) +
        (!started() ? ' · sets ' + startMileage(r).toFixed(3) : r.restart ? ' · restarts at 0.000' : '');
      $('ms-next-t').textContent = r.text;
    } else {
      $('ms-next-h').textContent = 'All done';
      $('ms-next-t').textContent = 'Every line is measured or skipped. Tap Done to save.';
    }
    const n = st.taps.filter(x => x.where).length;
    $('ms-open').textContent = n ? 'Done (' + n + ')…' : 'Done…';
    $('ms-save').disabled = !n;
    $('ms-save').textContent = n ? 'Save version (' + n + ' measured)' : 'Save version';
    const done = $('ms-done');
    done.replaceChildren();
    if (!st.taps.length) { const p = document.createElement('p'); p.style.color = '#64748b'; p.textContent = 'Nothing measured yet.'; done.append(p); }
    st.taps.slice().reverse().forEach(tp => {
      const row = rows.find(x => x.line === tp.line), d = document.createElement('div');
      d.className = 'done';
      const mark = document.createElement('span'); mark.className = tp.where ? 'ok' : 'skip'; mark.textContent = tp.where ? '✓' : '–';
      const nb = document.createElement('b'); nb.textContent = row.num || '';
      const t = document.createElement('span'); t.className = 't'; t.textContent = row.text;
      const m = document.createElement('span');
      m.textContent = tp.where ? (tp.mileage == null ? 'position' : tp.mileage.toFixed(3) + ' (' + (row.mileage || 'none') + ')') : 'skipped';
      d.append(mark, nb, t, m); done.append(d);
    });
  }

  function here() {
    const now = Date.now();
    if (now - lastTap < 700) return;                   // one tap, however the finger lands
    const r = rows[nextIndex()];
    if (!r || !fix) return;
    lastTap = now;
    if (!started()) {                                  // the start: the line's own mileage here, and the line starts here
      st.offset = st.meter.meters - startMileage(r) * M_PER_MI;
      st.track = [[+fix.lat.toFixed(6), +fix.lon.toFixed(6)]];
    } else if (r.restart) st.offset = st.meter.meters; // a later section: 0.000 again
    st.taps.push({ line: r.line, where: fix.lat.toFixed(6) + ',' + fix.lon.toFixed(6),
                   mileage: r.note ? null : +miles().toFixed(3), offset: st.offset });
    keep(); paint();
    const b = $('ms-here'); b.classList.add('hit'); setTimeout(() => b.classList.remove('hit'), 180);
    if (navigator.vibrate) { try { navigator.vibrate(60); } catch (e) { /* fine */ } }
  }
  function skip() {
    const r = rows[nextIndex()];
    if (!r) return;
    st.taps.push({ line: r.line, where: null, mileage: null, offset: st.offset });
    keep(); paint();
  }
  function undo() {
    if (!st.taps.pop()) return;
    const prev = st.taps[st.taps.length - 1];
    st.offset = prev ? prev.offset : 0;
    if (!started()) st.track = [];
    keep(); paint();
  }

  async function save() {
    const taps = {};
    st.taps.forEach(tp => { if (tp.where) taps[tp.line] = { where: tp.where, mileage: tp.mileage }; });
    const say = t => { $('ms-list-status').textContent = t; };
    $('ms-save').disabled = true;
    say('Saving…');
    try {
      const res = await fetch(root.dataset.saveUrl, { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf },
        body: JSON.stringify({ version: +root.dataset.version, taps, track: st.track,
                               from_start: !(st.from || 0) && !!(st.taps[0] && st.taps[0].where) }) });
      const j = await res.json().catch(() => ({}));
      if (!res.ok || !j.ok) { say(j.error || 'It could not be saved (' + res.status + '). Your measurements are kept on this phone.'); paint(); return; }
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
  rows.forEach((r, i) => {
    if (r.note || (i > 0 && !r.restart && mileageOf(r) === null)) return;
    const o = document.createElement('option');
    o.value = i;
    o.textContent = r.num + '. ' + (i === 0 || r.restart ? '0.00' : r.mileage) + ' \u00b7 ' + r.text;
    pick.append(o);
  });
  pick.value = String(st.from || 0);
  $('ms-start').addEventListener('click', () => { st.from = +pick.value || 0; st.started = true; keep(); show(); });
  $('ms-skip').addEventListener('click', skip);
  $('ms-undo').addEventListener('click', undo);
  $('ms-open').addEventListener('click', () => { $('ms-list-status').textContent = ''; $('ms-list').showModal(); });
  $('ms-close').addEventListener('click', () => $('ms-list').close());
  $('ms-save').addEventListener('click', save);
  $('ms-reset').addEventListener('click', () => {
    if (!confirm('Start again? The measurements on this phone are thrown away.')) return;
    st = blank(); keep(); $('ms-list').close();
    pick.value = '0'; $('ms-run').hidden = true; $('ms-intro').hidden = false;      // choose where to start again
  });
  let watching = false;
  function show() { $('ms-intro').hidden = true; $('ms-run').hidden = false; if (!watching) { watching = true; begin(); } paint(); }
  if (st.started) show();
})();
