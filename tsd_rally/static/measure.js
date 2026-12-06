// Measure mode (drive_positions.measure): a measuring drive on a phone. A GPS trip meter adds up the
// distance driven; Here at each instruction saves where it is and the meter's reading. Everything is
// kept in localStorage (per route and version) until Save version, so it needs no signal on the road
// and survives the page being closed.
(function () {
  'use strict';
  const root = document.getElementById('measure');
  if (!root) return;
  const rows = JSON.parse(root.dataset.rows);
  const KEY = 'measure:' + root.dataset.route + ':' + root.dataset.version;
  const M_PER_MI = 1609.344;
  const MAX_ACC = 30;          // readings less accurate than this (m) are ignored
  const MIN_STEP = 4;          // and so are moves shorter than this (m): standing still doesn't add up
  const MAX_SPEED = 70;        // m/s: a jump faster than this is a bad reading
  const $ = id => document.getElementById(id);

  let st = load() || { started: false, meter: 0, offset: 0, last: null, taps: [], track: [] };
  // taps: [{line, where: "lat,lon" | null (skipped), mileage: number | null, at}]
  let fix = null, watch = null, wake = null;

  function load() { try { return JSON.parse(localStorage.getItem(KEY)); } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* full: keep going in memory */ } }
  function dist(a, b) {
    const r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) ** 2;
    return 2 * 6371000 * Math.asin(Math.sqrt(h));
  }
  const miles = () => Math.max(0, (st.meter - st.offset) / M_PER_MI);
  const nextIndex = () => st.taps.length;          // rows are measured in order

  function onFix(p) {
    const c = p.coords, pt = [c.latitude, c.longitude], t = p.timestamp || Date.now();
    fix = { pt, acc: c.accuracy, t };
    if (c.accuracy <= MAX_ACC) {
      if (st.last) {
        const d = dist(st.last.pt, pt), dt = Math.max(0.5, (t - st.last.t) / 1000);
        if (d / dt > MAX_SPEED) { paint(); return; }
        if (d >= MIN_STEP) { st.meter += d; st.last = { pt, t }; st.track.push([+pt[0].toFixed(6), +pt[1].toFixed(6)]); keep(); }
      } else { st.last = { pt, t }; st.track.push([+pt[0].toFixed(6), +pt[1].toFixed(6)]); keep(); }
    }
    paint();
  }
  function onErr(e) { $('ms-gps').textContent = e.code === 1 ? 'Location is off for this site: turn it on to measure.' : 'No GPS yet…'; $('ms-gps').className = 'gps bad'; }

  async function awake() {
    try { if (navigator.wakeLock && !wake && !document.hidden) { wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null; }); } }
    catch (e) { /* not offered: the screen may sleep */ }
  }
  function begin() {
    if (!navigator.geolocation) { $('ms-gps').textContent = "This phone can't share its location."; return; }
    watch = navigator.geolocation.watchPosition(onFix, onErr, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    awake();
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && st.started) awake(); });

  function paint() {
    $('ms-odo').textContent = miles().toFixed(3);
    if (fix) {
      const ft = Math.round(fix.acc * 3.28084);
      $('ms-gps').textContent = 'GPS ±' + ft + ' ft';
      $('ms-gps').className = 'gps' + (fix.acc > MAX_ACC ? ' bad' : '');
    }
    const i = nextIndex(), r = rows[i];
    $('ms-here').disabled = !r || !fix;
    $('ms-skip').disabled = !r;
    $('ms-undo').disabled = !st.taps.length;
    if (r) {
      $('ms-next-h').textContent = 'Next: ' + (r.note ? 'note' : 'instruction ' + r.num) +
        (r.note ? '' : ' · typed ' + (r.mileage || 'none')) + (r.restart ? ' · the trip meter starts again from zero here' : '');
      $('ms-next-t').textContent = r.text;
    } else { $('ms-next-h').textContent = 'All done'; $('ms-next-t').textContent = 'Every line is measured or skipped. Save version below.'; }
    const done = $('ms-done');
    done.replaceChildren();
    if (!st.taps.length) { const p = document.createElement('p'); p.className = 'small muted'; p.textContent = 'Nothing yet.'; done.append(p); }
    st.taps.slice().reverse().forEach(tp => {
      const row = rows.find(x => x.line === tp.line), d = document.createElement('div');
      d.className = 'done';
      const mark = document.createElement('span'); mark.className = tp.where ? 'ok' : 'skip'; mark.textContent = tp.where ? '✓' : '–';
      const n = document.createElement('b'); n.textContent = row.num || '';
      const t = document.createElement('span'); t.className = 't'; t.textContent = row.text;
      const m = document.createElement('span'); m.className = 'small';
      m.textContent = tp.where ? (tp.mileage == null ? 'position' : tp.mileage.toFixed(3) + ' (' + (row.mileage || 'none') + ')') : 'skipped';
      d.append(mark, n, t, m); done.append(d);
    });
    const n = st.taps.filter(x => x.where).length;
    $('ms-save').disabled = !n;
    $('ms-save').textContent = n ? 'Save version (' + n + ' measured)' : 'Save version';
  }

  function here() {
    const r = rows[nextIndex()];
    if (!r || !fix) return;
    if (r.restart) st.offset = st.meter;               // a later [ROUTE] section starts from zero
    const where = fix.pt[0].toFixed(6) + ',' + fix.pt[1].toFixed(6);
    st.taps.push({ line: r.line, where, mileage: r.note ? null : +miles().toFixed(3), at: Date.now(), offset: st.offset });
    keep(); paint();
    if (navigator.vibrate) { try { navigator.vibrate(60); } catch (e) { /* fine */ } }
  }
  function skip() { const r = rows[nextIndex()]; if (!r) return; st.taps.push({ line: r.line, where: null, mileage: null, at: Date.now(), offset: st.offset }); keep(); paint(); }
  function undo() {
    const tp = st.taps.pop();
    if (!tp) return;
    const prev = st.taps[st.taps.length - 1];
    st.offset = prev ? prev.offset : 0;
    keep(); paint();
  }

  async function save() {
    const taps = {};
    st.taps.forEach(tp => { if (tp.where) taps[tp.line] = { where: tp.where, mileage: tp.mileage }; });
    $('ms-save').disabled = true;
    $('ms-status').textContent = 'Saving…';
    try {
      const res = await fetch(root.dataset.saveUrl, { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf },
        body: JSON.stringify({ version: +root.dataset.version, taps, track: st.track }) });
      const j = await res.json().catch(() => ({}));
      if (!res.ok || !j.ok) { $('ms-status').textContent = j.error || 'It could not be saved (' + res.status + '). Your measurements are kept on this phone.'; paint(); return; }
      localStorage.removeItem(KEY);
      location.href = j.next;
    } catch (e) {
      $('ms-status').textContent = 'No signal: your measurements are kept on this phone. Save again when you have signal.';
      paint();
    }
  }

  $('ms-start').addEventListener('click', () => { st.started = true; keep(); show(); });
  $('ms-here').addEventListener('click', here);
  $('ms-skip').addEventListener('click', skip);
  $('ms-undo').addEventListener('click', undo);
  $('ms-save').addEventListener('click', save);
  $('ms-reset').addEventListener('click', () => {
    if (!confirm('Start again? The measurements on this phone are thrown away.')) return;
    localStorage.removeItem(KEY);
    st = { started: true, meter: 0, offset: 0, last: null, taps: [], track: [] }; keep(); paint();
  });
  function show() { $('ms-intro').hidden = true; $('ms-run').hidden = false; begin(); paint(); }
  if (st.started) show();
})();
