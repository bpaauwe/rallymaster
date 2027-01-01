// Drive & Measure (drive_positions.measure, measuring.py): a measuring drive on a phone, for every route
// type but clue trails. The trip meter (static/tripmeter.js) adds up the distance driven, ignoring GPS
// wander while the car is stopped. The drive walks the route's lines in order, with the stops between
// them where they're placed: Here at a line saves the meter's reading (and, for a group drive, a TSD
// checkpoint or an out point, where it is); a stop's button saves where the stop is (and a marker's
// direction of travel). A photo spot takes a held capture instead: parked where the photo is taken,
// the phone averages its GPS readings for up to 30 s (gps.js), and the spot's photo can be taken there
// too. A stop that already has a position comes up by itself when the car is within NEAR_M of it, so
// a stop not placed after an instruction still gets asked for. A TSD checkpoint, out point or time
// check that already has a position (auto) says how far away it is; Here replaces it with where the car
// is (1.8.1: it used to be taken by itself, keeping its position, which couldn't be corrected on the
// road). A time check (nomile) is a position only, and doesn't start the trip meter. A line typed 0.00 after the start (restart) is 0.000 again.
// Stops... captures any stop out of order.
//
// Stuff happens on the road (1.8.1), so the drive needn't go in order or all at once:
//   Go to...     jump to any instruction: the next Here there sets the meter to its mileage (or keep the
//                meter running, to pass over a few)
//   Pause        the meter stops counting (a break, or looking for another road) until Resume, which
//                says how far the car is from where it paused
//   Add ... here a TSD checkpoint, an instruction (a speed change, say) or a stop, at the car's position
//                and mileage, put before the instruction shown
//   Delete       the instruction shown: it isn't on the road
//   Speed        a TSD rally's speed in effect, changed on the instruction that set it
//   Set the starting mileage   before the meter is set (at the start, or after Go to): what the next
//                Here sets it to, in place of a typed mileage that's wrong
//   Reset to 0   the meter starts again from 0.000: the instructions after it get mileages from here (on
//                a group drive or live-event course, a new [ROUTE] section starts there)
// Each of these is an entry in st.log, with the cursor as it was before it (snap), so Undo takes back the
// last one, whatever it was. Everything is kept in localStorage (photos in IndexedDB), per route and
// version, until Save version, so it needs no signal on the road and survives the page being closed.
(function () {
  'use strict';
  const root = document.getElementById('measure');
  if (!root || !window.TripMeter) return;
  const TM = window.TripMeter;
  const base = JSON.parse(root.dataset.walk);
  const allStops = JSON.parse(root.dataset.stops || '[]');
  const KIND = root.dataset.kind;
  const TSD = KIND === 'tsd';
  const STOP_KIND = { photo: 'photo', poker: 'card', hunt: 'question', markers: 'marker' }[KIND] || '';
  const STOP_NAME = { photo: 'photo spot', card: 'card stop', question: 'question', marker: 'marker' }[STOP_KIND] || '';
  const KEY = 'measure4:' + root.dataset.route + ':' + root.dataset.version;
  const M_PER_MI = 1609.344;
  const DIR_SPEED = 3.1;                 // m/s (7 mph): below it, the phone's own course isn't trusted
  const RESUME_FAR_M = 150;              // Resume farther than this from where it paused asks first
  const $ = id => document.getElementById(id);
  const firstLineKey = (base.find(x => x.type === 'line') || {}).key || null;
  // The course's start, at 0.000: its first line with a mileage (not a time check, which is a position
  // only, or a note before it)
  const zeroKey = (base.find(x => x.type === 'line' && !x.nomile && !x.note) || {}).key || null;

  const NEAR_M = 300, AWAY_M = 400;      // a stop with a position comes up within NEAR_M, and goes again past AWAY_M
  const cursor = (next, restarted) => ({ next, offset: 0, anchor: true, restarted: !!restarted, section: false, startAt: null });
  const blank = () => ({ started: false, from: firstLineKey, jumped: false, meter: TM.fresh(), pausedM: 0, pause: null,
                         cur: cursor(firstLineKey), log: [], extra: {}, passed: {}, track: [], n: 0 });
  let st = load() || blank();
  // log entries: {type: tap | skip | add | del | speed | reset | jump, key, snap, ...}
  //   tap: where ("lat,lon"), mileage, drv (driven meters), acc, dir, typed, section, samples, spread, photo
  //   add: id, kind (line | cp | stop), before (the walk key it goes before), mileage, where, drv, instruction,
  //        speed, note, title, acc, dir, section, restarted
  //   speed: key (the line or added line), speed
  // extra (from Stops...): {key: {where, mileage, acc, dir}}
  let fix = null, wake = null, moving = false, lastTap = 0, blurred = 0;
  const BLURRED_M = 500;
  const BLURRED_SAY = "This phone is only giving an approximate location, so nothing can be measured. Turn on Precise " +
    "Location for your browser: on an iPhone, Settings \u203a Privacy & Security \u203a Location Services \u203a " +
    "Safari Websites (or Chrome) \u203a Precise Location; on Android, the site's location permission \u203a Use precise location.";

  function load() { try { const s = JSON.parse(localStorage.getItem(KEY)); return s && s.meter && s.cur ? s : null; } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* full: keep going in memory */ } }

  // ---------- the walk as it is now: the course's, with lines added on the road ----------
  function walkNow() {
    const w = base.slice();
    st.log.forEach(e => {
      if (e.type !== 'add') return;
      const item = addItem(e);
      const i = e.before ? w.findIndex(x => x.key === e.before) : -1;
      if (i < 0) w.push(item); else w.splice(i, 0, item);
    });
    return w;
  }
  function addItem(e) {
    const stop = e.kind === 'stop';
    return { key: e.id, type: stop ? 'stop' : 'line', added: true, kind: stop ? STOP_KIND : '', num: 'New',
             text: e.kind === 'cp' ? (e.note ? 'Checkpoint: ' + e.note : 'Checkpoint') : stop ? (e.title || 'New ' + STOP_NAME) : e.instruction,
             title: e.title, name: stop ? 'New ' + STOP_NAME : '', stop: stop ? 'New' : '', tag: e.kind === 'cp' ? 'New CP' : '',
             mileage: e.mileage == null ? '' : e.mileage.toFixed(3), speed: e.speed || '' };
  }
  let walk = walkNow();
  const refresh = () => { walk = walkNow(); };
  const deleted = () => { const d = {}; st.log.forEach(e => { if (e.type === 'del') d[e.key] = 1; }); return d; };
  const speedOf = x => { let s = x.speed || ''; st.log.forEach(e => { if (e.type === 'speed' && e.key === x.key) s = e.speed; }); return s; };
  const lastTapOf = key => { let t = null; st.log.forEach(e => { if (e.type === 'tap' && e.key === key) t = e; }); return t; };
  const addOf = key => st.log.find(e => e.type === 'add' && e.id === key);

  // The next item the drive asks for: from the cursor, past deleted lines and stops already captured
  function nextIdx() {
    if (st.cur.next === null) return -1;
    let i = walk.findIndex(x => x.key === st.cur.next);
    const dels = deleted();
    while (i >= 0 && i < walk.length && (dels[walk[i].key] || (walk[i].type === 'stop' && st.extra[walk[i].key]))) i++;
    return i >= walk.length ? -1 : i;
  }
  const nextItem = () => { const i = nextIdx(); return i < 0 ? null : walk[i]; };
  function advance(idx) { st.cur.next = idx + 1 < walk.length ? walk[idx + 1].key : null; }
  function push(entry) { entry.snap = JSON.parse(JSON.stringify(st.cur)); st.log.push(entry); }

  // ---------- the meter ----------
  // Driven meters: the trip meter's, less what it counted while paused
  const drv = () => st.meter.meters - st.pausedM - (st.pause ? st.meter.meters - st.pause.at : 0);
  // Driven meters at the moment of a touch (ms, the readings' clock): the last reading can be a second
  // old, so the meter is carried on from it at the speed then (TripMeter.at)
  const drvAt = t => (st.pause ? drv() : TM.at(st.meter, t) - st.pausedM);
  const touchTime = e => (e && e.timeStamp && performance.timeOrigin ? performance.timeOrigin + e.timeStamp : Date.now());
  const miles = () => Math.max(0, (drv() - st.cur.offset) / M_PER_MI);
  const counting = () => !st.cur.anchor;                // the meter is set: a line has been taken since the start or a Go to
  const isLine = x => x && x.type === 'line';
  const mileageOf = r => { const v = parseFloat(String(r && r.mileage || '').replace(/^@/, '')); return isFinite(v) ? v : null; };
  // A line's mileage as known now: measured on this drive, else typed (0.000 at the course's start or a restart)
  function knownMileage(x) {
    const t = lastTapOf(x.key);
    if (t && t.mileage != null) return t.mileage;
    if (x.key === zeroKey || x.restart) return 0;
    return mileageOf(x);
  }
  // What the next Here sets the meter to: the starting mileage set in More, else the line's own
  const startsAt = x => (st.cur.startAt != null ? st.cur.startAt : (knownMileage(x) || 0));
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
    // readings far rougher than GPS, again and again: the phone is blurring the position (Precise Location off)
    blurred = c.accuracy > BLURRED_M ? blurred + 1 : 0;
    $('ms-status').textContent = blurred >= 3 ? BLURRED_SAY : ($('ms-status').textContent === BLURRED_SAY ? '' : $('ms-status').textContent);
    if (cap && Date.now() - cap.start <= CAP_MS && c.accuracy <= 50) cap.fixes.push({ lat: c.latitude, lon: c.longitude, acc: c.accuracy });
    const added = TM.step(st.meter, f);
    moving = added > 0 || (typeof c.speed === 'number' && c.speed >= TM.WALK);
    if (added > 0 && counting() && !st.pause) {        // the course's line: from the start, not from home or a break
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
    if (!fix || !st.started || st.pause) { nearStop = null; return; }
    const got = {};
    measured().forEach(m => { got[m.key] = 1; });
    const walkNext = nextItem();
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

  // Record line x at the driven reading `at` (meters), at position `where`
  function take(x, at, where, auto) {
    const idx = walk.indexOf(x);
    if (x.nomile) { push({ type: 'tap', key: x.key, where, mileage: null, drv: at, typed: auto }); advance(idx); return; }
    push({ type: 'tap', key: x.key, where, mileage: null, drv: at, typed: auto });
    const e = st.log[st.log.length - 1];
    if (st.cur.anchor) {                             // the start, or after Go to: the line's own mileage here
      st.cur.offset = at - startsAt(x) * M_PER_MI;     // (or the one set with Set the starting mileage)
      st.cur.anchor = false;
      st.cur.startAt = null;
      if (!st.track.length) st.track = [where.split(',').map(Number)];
    } else if (x.restart) { st.cur.offset = at; st.cur.restarted = true; }     // typed 0.00, or a later section: 0.000 again
    if (st.cur.section && !x.note) { e.section = true; st.cur.section = false; }
    e.mileage = x.note ? null : +Math.max(0, (at - st.cur.offset) / M_PER_MI).toFixed(3);
    advance(idx);
  }

  // ---------- painting ----------
  function heading(x) {
    if (isLine(x)) {
      if (x.nomile) return 'Time check \u00b7 position only' + typedAway(x);
      let h = x.tag ? (x.tag.startsWith('CP') ? 'Checkpoint \u00b7 ' : '') : (x.note ? 'Note' : 'Instruction ' + x.num) + ' \u00b7 ';
      if (!x.note) h += 'typed ' + (x.mileage || 'none');
      else h = 'Note';
      if (TSD && speedOf(x)) h += ' \u00b7 ' + speedOf(x) + ' mph';
      if (st.cur.anchor) h += ' \u00b7 sets ' + startsAt(x).toFixed(3);
      else if (x.restart) h += ' \u00b7 restarts at 0.000';
      return h + typedAway(x);
    }
    let h = x.name + (x.kind === 'question' ? ' \u00b7 optional' : '');
    if (x.nearby && fix) h += ' \u00b7 ' + Math.round(TM.dist([fix.lat, fix.lon], x.where) * 3.28084 / 10) * 10 + ' ft away \u00b7 Skip if not now';
    else if (x.at != null) h += ' \u00b7 at ' + x.at.toFixed(2);
    return h;
  }
  const feet = m => { const ft = m * 3.28084; return ft >= 2640 ? (ft / 5280).toFixed(1) + ' mi' : Math.round(ft / 10) * 10 + ' ft'; };
  function typedAway(x) {          // how far the typed position is
    if (!x.auto || !x.where || !fix) return '';
    return ' \u00b7 its position ' + feet(TM.dist([fix.lat, fix.lon], x.where)) + ' away';
  }
  function paint() {
    findNear();
    $('ms-odo').textContent = counting() ? miles().toFixed(3) : '-.---';
    $('ms-moving').textContent = st.pause ? 'paused' : counting() ? (moving ? 'moving' : 'stopped') : 'set at the next Here';
    if (fix) {
      $('ms-gps').textContent = 'GPS \u00b1' + Math.round(fix.acc * 3.28084) + ' ft';
      $('ms-gps').className = 'gps' + (fix.acc > TM.MAX_ACC ? ' bad' : '');
    } else if (!$('ms-gps').textContent) $('ms-gps').textContent = 'Waiting for GPS\u2026';
    const btn = $('ms-here'), box = $('ms-next');
    $('ms-pause').textContent = st.pause ? 'Resume' : 'Pause';
    $('ms-undo').disabled = !st.log.length;
    if (st.pause) {
      box.className = 'ms-next paused';
      btn.className = 'ms-here resume';
      $('ms-next-h').textContent = 'Paused at ' + (counting() ? ((st.pause.at - st.pausedM - st.cur.offset) / M_PER_MI).toFixed(3) : 'the start');
      $('ms-next-t').textContent = fix && st.pause.where ? "You're " + feet(TM.dist([fix.lat, fix.lon], st.pause.where)) + ' from where you paused' : 'The trip meter isn\u2019t counting.';
      $('ms-next-d').textContent = 'Drive back there and tap Resume: the meter carries on from there.';
      btn.textContent = 'Resume';
      btn.disabled = false;
      $('ms-skip').disabled = true;
      paintTail();
      return;
    }
    const x = nearStop ? Object.assign({ type: 'stop', nearby: true }, nearStop) : nextItem();
    btn.disabled = !x || !fix;
    $('ms-skip').disabled = !x;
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
        : x.auto ? 'It has a position: Here replaces it with where you are. Skip keeps it.' : '';
      let label = x.label;
      if (x.kind === 'marker' && fix) { const d = direction(); if (d !== null) label += '\n' + 'heading ' + compass(d) + ', ' + d + '\u00b0'; }
      btn.textContent = label;
      btn.style.whiteSpace = 'pre-line';
    } else {
      $('ms-next-h').textContent = 'All done';
      $('ms-next-t').textContent = 'Everything is measured or skipped. Tap Done to save, or Go to\u2026 to measure a part again.';
      $('ms-next-d').textContent = '';
      btn.textContent = 'Here';
    }
    paintTail();
  }
  function paintTail() {
    const n = changes();
    $('ms-open').classList.toggle('has', !!n);
    $('ms-save').disabled = !n;
    $('ms-save').textContent = n ? 'Save version (' + n + ' change' + (n === 1 ? '' : 's') + ')' : 'Save version';
    paintDone();
    paintStops();
  }
  // What will be saved: [{key, where, mileage, acc, dir}], a line or stop taken twice keeps the last
  function measured() {
    const out = {}, dels = deleted();
    st.log.forEach(e => { if (e.type === 'tap' && e.where && !dels[e.key] && !addOf(e.key)) out[e.key] = e; });
    Object.keys(st.extra).forEach(k => { out[k] = st.extra[k]; });
    return Object.keys(out).map(k => Object.assign({}, out[k], { key: k }));
  }
  function changes() {
    const speeds = {};
    st.log.forEach(e => { if (e.type === 'speed') speeds[e.key] = 1; });
    return measured().length + st.log.filter(e => e.type === 'add' || e.type === 'del').length + Object.keys(speeds).length;
  }
  function describe(e) {
    const x = walk.find(y => y.key === e.key) || {};
    const num = (x.tag === 'Out point' ? 'Out' : x.tag) || x.num || x.stop || '';
    switch (e.type) {
      case 'tap': return { mark: '\u2713', ok: true, num, text: isLine(x) ? x.text : (x.title || x.name),
        info: isLine(x) ? (e.mileage == null ? 'position' : e.mileage.toFixed(3) + ' (' + (x.mileage || 'none') + ')') + ''
          : (e.dir != null ? ARROWS[Math.round(e.dir / 45) % 8] + ' ' : '') + (e.mileage != null ? e.mileage.toFixed(3) : 'position') +
            (e.samples > 1 ? ' \u00b7 \u00b1' + Math.round(e.acc) + ' m' : '') + (e.photo ? ' \u00b7 photo' : '') };
      case 'skip': return { mark: '\u2013', num, text: isLine(x) ? x.text : (x.title || x.name), info: 'skipped' };
      case 'add': { const a = addItem(e); return { mark: '+', ok: true, num: e.kind === 'cp' ? 'CP' : 'New', text: a.text,
        info: 'added' + (e.mileage != null ? ' at ' + e.mileage.toFixed(3) : '') + (e.speed ? ' \u00b7 ' + e.speed + ' mph' : '') }; }
      case 'del': return { mark: '\u00d7', num, text: x.text, info: 'deleted' };
      case 'speed': return { mark: '\u2192', ok: true, num, text: x.text, info: 'speed ' + (e.from || 'none') + ' \u2192 ' + e.speed };
      case 'startat': return { mark: '0', ok: true, num: '', text: 'Starting mileage set to ' + e.value.toFixed(3), info: '' };
      case 'reset': return { mark: '0', ok: true, num: '', text: 'Trip meter reset to 0.000', info: '' };
      case 'jump': return { mark: '\u21aa', num: '', text: 'Went to ' + (x.num || '') + '. ' + (x.text || ''), info: e.keepMeter ? 'meter kept' : '' };
    }
    return null;
  }
  function paintDone() {
    const done = $('ms-done');
    done.replaceChildren();
    const rows = st.log.map(describe).filter(Boolean)
      .concat(Object.keys(st.extra).map(k => { const s = allStops.find(y => y.key === k) || {}; const t = st.extra[k];
        return { mark: '\u2713', ok: true, num: s.stop, text: s.title || s.name, info: (t.mileage != null ? t.mileage.toFixed(3) : 'position') + ' \u00b7 from Stops\u2026' }; }));
    if (!rows.length) { const p = document.createElement('p'); p.style.color = 'var(--subtle)'; p.textContent = 'Nothing measured yet.'; done.append(p); }
    rows.reverse().forEach(r => {
      const d = document.createElement('div');
      d.className = 'done';
      const mark = document.createElement('span'); mark.className = r.ok ? 'ok' : 'skip'; mark.textContent = r.mark;
      const nb = document.createElement('b'); nb.textContent = r.num;
      const tt = document.createElement('span'); tt.className = 't'; tt.textContent = r.text;
      const m = document.createElement('span'); m.textContent = r.info;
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
  function here(ev) {
    const now = Date.now(), touched = touchTime(ev);
    if (now - lastTap < 700) return;                   // one tap, however the finger lands
    if (st.pause) { lastTap = now; resume(); return; }
    if (nearStop && fix) { lastTap = now; const s = nearStop; captureExtra(s); if (s.kind !== 'photo') tapFeedback(); return; }
    const x = nextItem();
    if (!x || !fix) return;
    lastTap = now;
    if (x.kind === 'photo' && $('ms-cap')) { openCapture(x, false); return; }
    if (isLine(x)) {
      take(x, drvAt(touched), here_(), false);
    } else {
      const at = drvAt(touched);
      push({ type: 'tap', key: x.key, where: here_(), mileage: counting() ? +Math.max(0, (at - st.cur.offset) / M_PER_MI).toFixed(3) : null, drv: at,
             acc: Math.round(fix.acc * 10) / 10, dir: x.kind === 'marker' ? direction() : null });
      advance(walk.indexOf(x));
    }
    keep(); paint(); tapFeedback();
  }
  function captureExtra(s) {
    if (!fix) return;
    if (s.kind === 'photo' && $('ms-cap')) { if ($('ms-stop-list') && $('ms-stop-list').open) $('ms-stop-list').close(); openCapture(s, true); return; }
    st.extra[s.key] = { where: here_(), mileage: counting() ? +miles().toFixed(3) : null,
                        acc: Math.round(fix.acc * 10) / 10, dir: s.kind === 'marker' ? direction() : null };
    keep(); paint();
    if (navigator.vibrate) { try { navigator.vibrate(60); } catch (e) { /* fine */ } }
  }
  function skip() {
    if (nearStop) { st.passed[nearStop.key] = true; nearStop = null; keep(); paint(); return; }
    const x = nextItem();
    if (!x) return;
    push({ type: 'skip', key: x.key });
    advance(walk.indexOf(x));
    keep(); paint();
  }
  function undo() {
    const gone = st.log.pop();
    if (!gone) return;
    st.cur = gone.snap;
    if (gone.type === 'add') refresh();
    if (gone.type === 'tap' && !st.log.some(e => e.type === 'tap' && e.mileage != null)) st.track = [];
    keep(); paint();
  }

  // ---------- pause ----------
  function pause() {
    if (st.pause) { resume(); return; }
    st.pause = { at: st.meter.meters, where: fix ? [fix.lat, fix.lon] : null };
    keep(); paint();
  }
  function resume() {
    if (!st.pause) return;
    const far = fix && st.pause.where ? TM.dist([fix.lat, fix.lon], st.pause.where) : 0;
    if (far > RESUME_FAR_M && !confirm("You're " + feet(far) + ' from where you paused. Resume the trip meter here anyway? ' +
                                     'It carries on from where it was, as if you were back there.')) return;
    st.pausedM += st.meter.meters - st.pause.at;
    st.pause = null;
    keep(); paint(); tapFeedback();
  }

  // ---------- More: add, delete, speed, reset, go to ----------
  const sheet = $('ms-more');
  function openMore() {
    const x = nextItem();
    const can = !!fix && !st.pause;
    $('ms-add-cp').hidden = !TSD;
    $('ms-add-stop').hidden = !STOP_KIND;
    $('ms-add-stop').textContent = 'Add a ' + STOP_NAME + ' here';
    [$('ms-add-cp'), $('ms-add-line')].forEach(b => { b.disabled = !can || !counting(); });
    $('ms-add-stop').disabled = !can;
    const delOk = isLine(x) && !x.added && !x.anchors;
    $('ms-del').disabled = !delOk;
    $('ms-del').textContent = isLine(x) ? 'Delete ' + (x.tag || (x.note ? 'the note' : 'instruction ' + x.num)) : 'Delete the instruction';
    $('ms-del-why').textContent = isLine(x) && x.anchors ? 'A stop is placed from this instruction, so it stays: move the stop first on the stops page.' : '';
    $('ms-speed').hidden = !TSD;
    $('ms-speed').disabled = !speedLine();
    $('ms-reset0').hidden = !counting();
    $('ms-reset0').disabled = !!st.pause;
    $('ms-startmi').hidden = counting() || !isLine(x) || x.nomile || x.note;
    $('ms-more-why').textContent = !fix ? 'Waiting for GPS.' : st.pause ? 'Paused: Resume first to add here.' : !counting() ? 'The trip meter starts at the next Here: until then a checkpoint or instruction would have no mileage.' : '';
    sheet.showModal();
  }
  // The line whose speed is in effect at the cursor: the last line before it, in its timed leg, with a speed
  function speedLine() {
    let i = nextIdx();
    if (i < 0) i = walk.length;
    const dels = deleted();
    for (let j = i - 1; j >= 0; j--) {
      const x = walk[j];
      if (!isLine(x) || dels[x.key]) continue;
      if (speedOf(x)) return x;
      if (x.out) return null;
    }
    const x = walk[i];
    return x && isLine(x) && speedOf(x) ? x : null;
  }

  // One form for every kind of add
  let adding = null;
  function openAdd(kind) {
    sheet.close();
    if (!fix) return;
    adding = { kind, where: here_(), drv: drv(), mileage: counting() ? +miles().toFixed(3) : null, acc: Math.round(fix.acc * 10) / 10,
               dir: kind === 'stop' && STOP_KIND === 'marker' ? direction() : null };
    $('ms-add-h').textContent = kind === 'cp' ? 'Add a checkpoint here' : kind === 'stop' ? 'Add a ' + STOP_NAME + ' here' : 'Add an instruction here';
    $('ms-add-at').textContent = (adding.mileage != null ? 'At ' + adding.mileage.toFixed(3) + ', ' : 'No mileage yet, ') + 'where the car is now' +
      (adding.dir != null ? ', heading ' + compass(adding.dir) : '') + '. It goes before the instruction shown.';
    $('ms-add-instr-l').hidden = kind !== 'line';
    $('ms-add-speed-l').hidden = !(kind === 'line' && TSD);
    $('ms-add-title-l').hidden = kind !== 'stop';
    $('ms-add-title-t').textContent = STOP_KIND === 'question' ? 'The question' : 'Name';
    $('ms-add-note-l').hidden = kind === 'line';
    $('ms-add-note-t').textContent = kind === 'cp' ? 'Note for the rally master (optional)' : 'Where exactly (optional, for organizers)';
    ['ms-add-instr', 'ms-add-speed', 'ms-add-title', 'ms-add-note'].forEach(id => { $(id).value = ''; });
    $('ms-add-err').textContent = '';
    $('ms-add').showModal();
    setTimeout(() => (kind === 'line' ? $('ms-add-instr') : kind === 'stop' ? $('ms-add-title') : $('ms-add-note')).focus(), 50);
  }
  function saveAdd() {
    if (!adding) return;
    const a = adding, instruction = $('ms-add-instr').value.trim(), speed = $('ms-add-speed').value.trim();
    if (a.kind === 'line' && !instruction) { $('ms-add-err').textContent = 'Type the instruction.'; return; }
    if (speed && !(+speed > 0 && +speed < 200)) { $('ms-add-err').textContent = 'The speed is in mph, like 35.'; return; }
    const x = nextItem();
    st.n = (st.n || 0) + 1;
    const e = { type: 'add', id: 'N' + st.n, kind: a.kind, before: x ? x.key : null, mileage: a.mileage, where: a.where, drv: a.drv,
                acc: a.acc, dir: a.dir, instruction, speed: a.kind === 'line' && TSD ? speed : '', title: $('ms-add-title').value.trim(),
                note: $('ms-add-note').value.trim(), restarted: st.cur.restarted };
    push(e);
    if (a.kind !== 'stop' && st.cur.section) { e.section = true; st.cur.section = false; }
    refresh();
    adding = null;
    $('ms-add').close();
    keep(); paint(); tapFeedback();
  }
  function del() {
    const x = nextItem();
    sheet.close();
    if (!isLine(x) || x.added || x.anchors) return;
    if (!confirm('Delete ' + (x.tag || (x.note ? 'the note' : 'instruction ' + x.num)) + ', "' + x.text + '"? It goes when you save (Undo brings it back).')) return;
    push({ type: 'del', key: x.key });
    keep(); paint();
  }
  function openSpeed() {
    sheet.close();
    const x = speedLine();
    if (!x) return;
    $('ms-speed-at').textContent = 'Set at ' + (x.tag || (x.added ? 'a new instruction' : 'instruction ' + x.num)) + ', "' + x.text + '": ' + speedOf(x) + ' mph.';
    $('ms-speed-v').value = speedOf(x);
    $('ms-speed-err').textContent = '';
    $('ms-speed-d').dataset.key = x.key;
    $('ms-speed-d').showModal();
  }
  function saveSpeed() {
    const key = $('ms-speed-d').dataset.key, v = $('ms-speed-v').value.trim();
    if (!(+v > 0 && +v < 200)) { $('ms-speed-err').textContent = 'The speed is in mph, like 35.'; return; }
    const x = walk.find(y => y.key === key);
    if (!x) return;
    if (String(+v) !== String(+speedOf(x))) push({ type: 'speed', key, speed: String(+v), from: speedOf(x) });
    $('ms-speed-d').close();
    keep(); paint();
  }
  function reset0() {
    sheet.close();
    if (!counting()) return;
    const tsdNote = TSD ? "\n\nIn a TSD rally the mileage starts again at an out point: anywhere else, the perfect times after it will be off." : '';
    if (!confirm('Reset the trip meter to 0.000 here? The instructions after this get mileages from here' +
                 (TSD ? '.' : ', and a new section of the course starts.') + tsdNote)) return;
    push({ type: 'reset' });
    st.cur.offset = drv();
    st.cur.restarted = true;
    st.cur.section = !TSD;
    keep(); paint();
  }

  // Before the meter is set: what the next Here sets it to, in place of the line's typed mileage
  function openStartMi() {
    sheet.close();
    const x = nextItem();
    if (!isLine(x)) return;
    $('ms-mi-at').textContent = (x.tag || 'Instruction ' + x.num) + ', "' + x.text + '": typed ' + (x.mileage || 'none') + '.';
    $('ms-mi-v').value = startsAt(x).toFixed(3);
    $('ms-mi-err').textContent = '';
    $('ms-mi-d').showModal();
  }
  function saveStartMi(v) {
    v = String(v).trim();
    if (!/^\d+(\.\d{1,3})?$/.test(v) || +v >= 10000) { $('ms-mi-err').textContent = 'A mileage, like 0.000 or 12.35.'; return; }
    push({ type: 'startat', value: +v });
    st.cur.startAt = +v;
    $('ms-mi-d').close();
    keep(); paint();
  }

  // Go to: any instruction with a mileage (or with Keep the meter, any line)
  function openGo() {
    sheet.close();
    const box = $('ms-go-rows'), dels = deleted(), keepMeter = $('ms-go-keep');
    keepMeter.checked = false;
    keepMeter.disabled = !counting();
    function rows() {
      box.replaceChildren();
      const cur = nextItem();
      walk.forEach(x => {
        if (!isLine(x) || x.note || x.added || dels[x.key]) return;
        const m = knownMileage(x);
        const b = document.createElement('button'); b.type = 'button'; b.className = 'gorow' + (cur && cur.key === x.key ? ' cur' : '');
        const n = document.createElement('b'); n.textContent = x.tag || x.num;
        const t = document.createElement('span'); t.textContent = x.text;
        const s = document.createElement('small');
        const tp = lastTapOf(x.key);
        s.textContent = (m == null ? 'no mileage' : (tp && tp.mileage != null ? 'measured ' : 'typed ') + m.toFixed(3)) + (cur && cur.key === x.key ? ' \u00b7 next' : '');
        t.append(s);
        b.append(n, t);
        b.disabled = m == null && !keepMeter.checked;
        b.addEventListener('click', () => goTo(x, keepMeter.checked));
        box.append(b);
      });
    }
    keepMeter.onchange = rows;
    rows();
    $('ms-go').showModal();
    const c = box.querySelector('.cur'); if (c) c.scrollIntoView({ block: 'center' });
  }
  function goTo(x, keepMeter) {
    push({ type: 'jump', key: x.key, keepMeter });
    st.cur.next = x.key;
    if (!keepMeter) {
      st.cur.anchor = true;
      st.cur.section = false;
      st.jumped = st.jumped || st.log.some(e => e.type === 'tap' && e.mileage != null);
      const i = walk.indexOf(x);
      st.cur.restarted = walk.slice(0, i + 1).some(y => y.restart);
    }
    $('ms-go').close();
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
    cap = { item: x, extra, fixes: [], start: Date.now(), mileage: counting() ? +miles().toFixed(3) : null, drv: drv(), photo: null };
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
    const t = { where: r.lat.toFixed(7) + ',' + r.lon.toFixed(7), mileage: cap.mileage, drv: cap.drv, acc: Math.round(r.acc * 10) / 10,
                samples: r.n, spread: Math.round(r.spread * 10) / 10, photo: !!cap.photo };
    if (cap.photo) {
      try { await photoDo('put', photoKey(x.key), cap.photo); }
      catch (e) { t.photo = false; $('ms-status').textContent = "The photo couldn't be kept on this phone: take it on the Photo spots page."; }
    }
    if (cap.extra) st.extra[x.key] = t;
    else { push(Object.assign({ type: 'tap', key: x.key }, t)); advance(walk.indexOf(x)); }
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

  // ---------- saving ----------
  // The changes made on the road, as drive_positions._road_changes takes them
  function roadChanges() {
    const adds = [], deletes = [], speeds = {}, sections = [];
    const lineNo = x => (x && /^L\d+$/.test(x.key) ? +x.key.slice(1) : null);
    st.log.forEach(e => {
      if (e.type === 'del' && lineNo({ key: e.key })) deletes.push(lineNo({ key: e.key }));
      if (e.type === 'tap' && e.section && lineNo({ key: e.key })) sections.push(lineNo({ key: e.key }));
    });
    walk.forEach((x, i) => {
      if (!x.added) {
        const sp = speedOf(x);
        if (lineNo(x) && TSD && sp !== (x.speed || '')) speeds[lineNo(x)] = sp;
        return;
      }
      const e = addOf(x.key);
      let after = null, before = null, anchor = null;
      for (let j = i - 1; j >= 0; j--) { if (lineNo(walk[j]) && after === null) after = lineNo(walk[j]); if (isLine(walk[j]) && !anchor) anchor = walk[j]; if (after !== null && anchor) break; }
      if (after === null) for (let j = i + 1; j < walk.length; j++) if (lineNo(walk[j])) { before = lineNo(walk[j]); break; }
      const out = { id: e.id, kind: e.kind, after, before, mileage: e.mileage, where: e.where, instruction: e.instruction,
                    speed: e.kind === 'line' ? speedOf(x) : '', note: e.note, title: e.title, acc: e.acc, dir: e.dir,
                    section: !!e.section, restarted: !!e.restarted };
      if (e.kind === 'stop' && e.restarted && anchor && e.mileage != null) {
        // placed from the line before it: its offset is the distance driven from that line
        const at = anchor.added ? addOf(anchor.key) : lastTapOf(anchor.key);
        if (at && at.drv != null) {
          out.anchor = anchor.added ? { add: anchor.key } : { line: lineNo(anchor) };
          out.anchor_off = +Math.max(0, (e.drv - at.drv) / M_PER_MI).toFixed(3);
        }
      }
      adds.push(out);
    });
    return { adds, deletes, speeds, sections };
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
        body: JSON.stringify(Object.assign({ version: +root.dataset.version, taps, track: st.track,
                               from_start: st.from === firstLineKey && !st.jumped && st.log.some(e => e.type === 'tap' && e.mileage != null) }, roadChanges())) });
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
  $('ms-here').addEventListener('pointerdown', e => { e.preventDefault(); here(e); });
  $('ms-here').addEventListener('click', e => { if (e.detail === 0) here(e); });      // the keyboard
  // Start at: any instruction with a mileage, to measure a part of the course or measure one again
  const pick = $('ms-from');
  base.forEach((r, i) => {
    if (!isLine(r) || r.note || (r.key !== firstLineKey && !r.restart && mileageOf(r) === null)) return;
    const o = document.createElement('option');
    o.value = i;
    o.textContent = (r.tag || r.num) + '. ' + (r.key === zeroKey || r.restart ? '0.00' : r.mileage) + ' \u00b7 ' + r.text;
    pick.append(o);
  });
  const pickedKey = () => (base[+pick.value] || {}).key || firstLineKey;
  pick.value = String(Math.max(0, base.findIndex(x => x.key === st.from)));
  $('ms-start').addEventListener('click', () => {
    const key = pickedKey(), i = base.findIndex(x => x.key === key);
    st.from = key; st.cur = cursor(key, base.slice(0, i + 1).some(y => y.restart)); st.started = true;
    keep(); show();
  });
  $('ms-skip').addEventListener('click', skip);
  $('ms-undo').addEventListener('click', undo);
  $('ms-pause').addEventListener('click', pause);
  $('ms-more-b').addEventListener('click', openMore);
  $('ms-more-close').addEventListener('click', () => sheet.close());
  $('ms-add-cp').addEventListener('click', () => openAdd('cp'));
  $('ms-add-line').addEventListener('click', () => openAdd('line'));
  $('ms-add-stop').addEventListener('click', () => openAdd('stop'));
  $('ms-add-save').addEventListener('click', saveAdd);
  $('ms-add-cancel').addEventListener('click', () => { adding = null; $('ms-add').close(); });
  $('ms-del').addEventListener('click', del);
  $('ms-speed').addEventListener('click', openSpeed);
  $('ms-speed-save').addEventListener('click', saveSpeed);
  $('ms-speed-cancel').addEventListener('click', () => $('ms-speed-d').close());
  $('ms-reset0').addEventListener('click', reset0);
  $('ms-startmi').addEventListener('click', openStartMi);
  $('ms-mi-zero').addEventListener('click', () => saveStartMi('0'));
  $('ms-mi-save').addEventListener('click', () => saveStartMi($('ms-mi-v').value));
  $('ms-mi-cancel').addEventListener('click', () => $('ms-mi-d').close());
  $('ms-goto').addEventListener('click', openGo);
  $('ms-go-close').addEventListener('click', () => $('ms-go').close());
  $('ms-open').addEventListener('click', () => { $('ms-list-status').textContent = ''; $('ms-list').showModal(); });
  $('ms-close').addEventListener('click', () => $('ms-list').close());
  if ($('ms-stops')) {
    $('ms-stops').addEventListener('click', () => { sheet.close(); $('ms-stop-list').showModal(); });
    $('ms-stops-close').addEventListener('click', () => $('ms-stop-list').close());
  }
  $('ms-save').addEventListener('click', save);
  $('ms-reset').addEventListener('click', () => {
    if (!confirm('Start again? The measurements on this phone are thrown away.')) return;
    forgetPhotos(); st = blank(); refresh(); keep(); $('ms-list').close();
    pick.value = String(Math.max(0, base.findIndex(x => x.key === firstLineKey))); $('ms-run').hidden = true; $('ms-intro').hidden = false;
  });
  let watching = false;
  function show() { $('ms-intro').hidden = true; $('ms-run').hidden = false; if (!watching) { watching = true; begin(); } paint(); }
  if (st.started) show();
})();
