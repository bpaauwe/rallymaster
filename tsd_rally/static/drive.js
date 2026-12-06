// Drive mode (drive_mode.py): a group drive read aloud on the driver's phone. Each instruction is said
// when the car is close ("In a quarter mile: left at the stop sign onto Oak Road") and again at it,
// with a map of the car. Where the car is along the route comes from the instruction's position when
// it has one, and otherwise from its mileage: a trip meter (static/tripmeter.js) that starts again
// at each instruction passed, so GPS drift doesn't build up. Lines with neither (a "stay in the right
// lane", a regroup note) are said right after the one before them. Nothing is sent anywhere.
(function () {
  'use strict';
  const cfgEl = document.getElementById('dm');
  if (!cfgEl || !window.TripMeter) return;
  const TM = window.TripMeter;
  const data = JSON.parse(cfgEl.dataset.route), rows = data.rows;
  const metric = cfgEl.dataset.units === 'metric';
  const KEY = 'drive:' + cfgEl.dataset.token;
  const M_PER_MI = 1609.344;
  const AT_M = 46;                 // "at" an instruction with a position: within 150 ft
  const LEAD_M = 402;              // "close": a quarter mile ahead, or LEAD_S seconds at the car's speed
  const LEAD_S = 20;
  const $ = id => document.getElementById(id);

  // ---------- where we are along the route ----------
  let cur = 0;                     // the next row to reach
  let base = 0;                    // the mileage of the last row passed (the trip meter counts from it)
  let meter = TM.fresh();
  let closeSaid = false, minD = Infinity, fix = null, speed = null, done = false, lastWhere = null;
  let muted = false, wake = null;

  const timed = r => !!(r && (r.where || r.mileage !== null));
  function load() { try { return JSON.parse(localStorage.getItem(KEY)); } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify({ cur, base, muted, at: Date.now() })); } catch (e) { /* fine */ } }

  // ---------- speech ----------
  const ABBR = { St: 'Street', Rd: 'Road', Hwy: 'Highway', Ave: 'Avenue', Blvd: 'Boulevard', Ln: 'Lane', Ct: 'Court',
                 Pkwy: 'Parkway', Mtn: 'Mountain', Mt: 'Mount', Jct: 'Junction', Hwys: 'Highways', Fwy: 'Freeway',
                 Expy: 'Expressway', Pl: 'Place', Cir: 'Circle', Trl: 'Trail', Rte: 'Route', CR: 'County Road',
                 SR: 'State Route', N: 'North', S: 'South', E: 'East', W: 'West', NB: 'northbound', SB: 'southbound',
                 EB: 'eastbound', WB: 'westbound', approx: 'about', mi: 'miles', ft: 'feet' };
  const KEEP_CAPS = new Set(['US', 'I', 'CR', 'SR', 'OK', 'ATV', 'RV', 'GPS', 'SUV', 'NB', 'SB', 'EB', 'WB']);
  function speakable(text) {
    let t = ' ' + text + ' ';
    t = t.replace(/\bI-(\d+)/g, 'Interstate $1').replace(/&/g, ' and ').replace(/@/g, ' at ').replace(/\//g, ' or ');
    t = t.replace(/\b([A-Z][a-z]+) Dr\b\.?/g, '$1 Drive');                       // Oak Dr: a street, not a doctor
    t = t.replace(/\b([A-Za-z]+)\b\.?/g, (w, word) => ABBR[word] ? ABBR[word] : w);
    t = t.replace(/\b[A-Z]{3,}\b/g, w => KEEP_CAPS.has(w) ? w : w.toLowerCase());   // RIGHT: right, not R-I-G-H-T
    return t.replace(/\s+/g, ' ').trim();
  }
  function say(text, { now = false } = {}) {
    if (muted || !$('dm-voice').checked || !window.speechSynthesis) return;
    if (now) speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(speakable(text));
    u.lang = document.documentElement.lang || navigator.language || 'en-US';
    u.onstart = () => { $('dm-speaking').hidden = false; };
    u.onend = u.onerror = () => { if (!speechSynthesis.speaking) $('dm-speaking').hidden = true; };
    try { speechSynthesis.speak(u); } catch (e) { /* speech failing mustn't stop drive mode */ }
  }
  function distWords(m) {
    if (metric) {
      if (m < 950) return Math.max(50, Math.round(m / 50) * 50) + ' meters';
      const km = Math.round(m / 100) / 10;
      return km === 1 ? '1 kilometer' : km + ' kilometers';
    }
    const mi = m / M_PER_MI;
    if (mi < 0.15) return Math.max(50, Math.round(m * 3.28084 / 50) * 50) + ' feet';
    const q = Math.round(mi * 4) / 4;
    if (Math.abs(mi - q) < 0.03 && q <= 1) return { 0.25: 'a quarter mile', 0.5: 'half a mile', 0.75: 'three quarters of a mile', 1: '1 mile' }[q];
    const r = Math.round(mi * 10) / 10;
    return r === 1 ? '1 mile' : r + ' miles';
  }
  function distShown(m) {
    if (metric) return m < 950 ? Math.round(m / 10) * 10 + ' m' : (m / 1000).toFixed(1) + ' km';
    const mi = m / M_PER_MI;
    return mi < 0.1 ? Math.round(m * 3.28084 / 10) * 10 + ' ft' : mi.toFixed(1) + ' mi';
  }
  const label = r => r.text;

  // ---------- the route ----------
  function remaining(r) {
    if (!fix) return null;
    if (r.where) return TM.dist([fix.lat, fix.lon], r.where);
    if (r.restart) return 0;                 // a later section's first line (0.00): right after the last one
    return Math.max(0, (r.mileage - (base + meter.meters / M_PER_MI)) * M_PER_MI);
  }
  // Passing a row: the trip meter starts again from its mileage; untimed rows after it are said now
  function pass(i, spoken) {
    const r = rows[i];
    if (r.where) lastWhere = r.where;
    if (r.mileage !== null) base = r.mileage;
    else if (r.restart) base = 0;
    else base = base + meter.meters / M_PER_MI;
    meter = TM.fresh();
    if (fix) TM.step(meter, fix);
    cur = i + 1; closeSaid = false; minD = Infinity;
    if (!spoken) say(label(r));
    while (cur < rows.length && !timed(rows[cur])) {        // "stay in the right lane", a regroup note
      say((rows[cur].note ? 'Note: ' : 'Then: ') + label(rows[cur]));
      cur++;
    }
    if (cur >= rows.length) finish();
    keep(); paint();
  }
  function finish() {
    if (done) return;
    done = true;
    $('dm-driving').hidden = true; $('dm-finish').hidden = false;
    say("You've arrived." + data.after.map(b => ' ' + b.paras.join(' ')).join(''));
  }
  // Could the car have got to row j yet? Its position alone isn't enough: on a route that ends where
  // it started, the car is at the finish's pin before it has driven anywhere. So it must also have
  // driven about the distance to it since the last instruction passed (by mileage when the route has
  // them; otherwise at least NEAR_M, unless the pin is well away from the last one passed).
  const NEAR_M = 150;
  function reachable(j) {
    const r = rows[j], driven = meter.meters;
    if (r.mileage !== null && !r.restart) return driven >= (r.mileage - base) * M_PER_MI * 0.5 - 30;
    if (driven >= NEAR_M) return true;
    return j === cur && !!lastWhere && !!r.where && TM.dist(lastWhere, r.where) > 2 * NEAR_M;
  }
  function check() {
    if (done || !fix || !(fix.acc <= TM.MAX_ACC)) return;      // a rough reading can't place the car at a pin
    // A later instruction's position reached first: the ones before it were passed
    for (let j = cur + 1; j < Math.min(rows.length, cur + 4); j++) {
      const r = rows[j];
      if (r.where && TM.dist([fix.lat, fix.lon], r.where) <= AT_M && reachable(j)) {
        cur = j; say(label(r)); pass(j, true); return;
      }
    }
    const r = rows[cur];
    if (!r) return;
    const d = remaining(r);
    if (d === null) return;
    const ok = reachable(cur);
    const lead = Math.max(LEAD_M, (speed || 0) * LEAD_S);
    const byMiles = r.mileage !== null && !r.restart && (r.mileage - base) * M_PER_MI - meter.meters <= lead;
    if (!closeSaid && d > AT_M && d <= lead && (ok || !r.where || byMiles)) { closeSaid = true; say('In ' + distWords(d) + ': ' + label(r)); }
    if (r.where && ok) {
      minD = Math.min(minD, d);
      if (d <= AT_M) { say(label(r)); pass(cur, true); return; }
      if (minD < 150 && d > minD + 40) { pass(cur, true); return; }     // went by a little off its pin: quietly move on
    } else if (!r.where && d <= 16) { say(label(r)); pass(cur, true); return; }
    paint();
  }

  // ---------- the screen ----------
  let map = null, carMark = null, pins = [], follow = true;
  function setupMap() {
    if (!window.L || map) return;
    map = L.map('dm-map', { zoomControl: false, attributionControl: true });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' }).addTo(map);
    if (data.track.length > 1) L.polyline(data.track, { color: '#1d4ed8', weight: 6, opacity: 0.5, interactive: false }).addTo(map);
    rows.forEach((r, i) => {
      if (!r.where) { pins.push(null); return; }
      pins.push(L.marker(r.where, { icon: L.divIcon({ className: '', html: '<div class="dm-pin">' + (r.num || '•') + '</div>', iconSize: [22, 22], iconAnchor: [11, 11] }), keyboard: false }).addTo(map));
    });
    const pts = rows.filter(r => r.where).map(r => r.where).concat(data.track);
    if (pts.length) map.fitBounds(pts, { padding: [20, 20], maxZoom: 16 }); else map.setView([39.5, -98.35], 4);
    map.on('dragstart', () => { follow = false; setTimeout(() => { follow = true; }, 15000); });
  }
  function paintMap() {
    if (!map) return;
    pins.forEach((p, i) => { if (p) p.getElement() && (p.getElement().firstChild.className = 'dm-pin' + (i < cur ? ' done' : i === cur ? ' next' : '')); });
    if (!fix) return;
    const ll = [fix.lat, fix.lon];
    if (!carMark) carMark = L.marker(ll, { icon: L.divIcon({ className: '', html: '<div class="dm-car"></div>', iconSize: [22, 22], iconAnchor: [11, 11] }), keyboard: false, zIndexOffset: 1000 }).addTo(map);
    else carMark.setLatLng(ll);
    if (follow) map.setView(ll, Math.max(map.getZoom(), 15), { animate: false });
  }
  function paint() {
    const r = rows[cur];
    $('dm-count').textContent = done ? '' : Math.min(cur + 1, rows.length) + ' of ' + rows.length;
    if (r && !done) {
      const d = remaining(r);
      $('dm-dist').textContent = d === null ? '' : distShown(d);
      $('dm-instr').textContent = label(r);
    }
    if (fix) $('dm-gps').textContent = fix.acc > TM.MAX_ACC ? 'weak GPS' : '';
    const list = $('dm-list');
    if (list.childElementCount !== rows.length) {
      list.replaceChildren(...rows.map((x, i) => {
        const b = document.createElement('button'); b.type = 'button'; b.dataset.i = i;
        const mi = document.createElement('span'); mi.className = 'mi'; mi.textContent = x.shown;
        const t = document.createElement('span'); t.textContent = (x.num ? x.num + '. ' : '') + x.text;
        b.append(mi, t);
        b.addEventListener('click', () => fixTo(i));
        return b;
      }));
    }
    [...list.children].forEach((b, i) => { b.className = i < cur ? 'past' : i === cur ? 'cur' : ''; });
    const c = list.children[cur];
    if (c && list.dataset.cur !== String(cur)) { list.dataset.cur = String(cur); c.scrollIntoView({ block: 'nearest' }); }
    paintMap();
  }
  // Tap to fix: this one is next, so the car is at the one before it
  function fixTo(i) {
    if (done) { done = false; $('dm-driving').hidden = false; $('dm-finish').hidden = true; }
    let k = i - 1;
    while (k >= 0 && rows[k].mileage === null) k--;
    base = rows[i].restart ? 0 : (k >= 0 ? rows[k].mileage : 0);
    lastWhere = null; for (let q = i - 1; q >= 0; q--) if (rows[q].where) { lastWhere = rows[q].where; break; }
    meter = TM.fresh(); if (fix) TM.step(meter, fix);
    cur = i; closeSaid = false; minD = Infinity;
    keep(); paint();
    say('Next: ' + label(rows[i]), { now: true });
  }

  // ---------- GPS, the screen staying on ----------
  function onFix(p) {
    const c = p.coords;
    fix = { lat: c.latitude, lon: c.longitude, acc: c.accuracy, speed: c.speed, t: p.timestamp || Date.now() };
    if (typeof c.speed === 'number' && c.speed >= 0) speed = c.speed;
    TM.step(meter, fix);
    check(); paint();
  }
  function onErr(e) {
    $('dm-gps').textContent = e.code === 1 ? 'Location is off for this site' : 'No GPS yet';
  }
  async function awake() {
    try { if (navigator.wakeLock && !wake && !document.hidden) { wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null; }); } }
    catch (e) { /* not offered */ }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !$('dm-run').hidden) awake(); });

  function go(fresh) {
    const saved = load();
    if (!fresh && saved) { cur = saved.cur; base = saved.base; muted = !!saved.muted; }
    else { cur = 0; base = 0; }
    $('dm-start').hidden = true; $('dm-run').hidden = false;
    setupMap(); map && map.invalidateSize();
    $('dm-mute').classList.toggle('on', muted); $('dm-mute').textContent = muted ? '🔇 Muted' : '🔇 Mute';
    say(cfgEl.dataset.title + '.', { now: true });                  // the tap lets the phone speak (iPhones need one)
    if (cur === 0 && rows.length) { say('Starting: ' + label(rows[0])); pass(0, true); } else paint();
    if (navigator.geolocation) navigator.geolocation.watchPosition(onFix, onErr, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    else $('dm-gps').textContent = "This phone can't share its location";
    awake();
  }

  $('dm-go').addEventListener('click', () => go(false));
  $('dm-over').addEventListener('click', () => { try { localStorage.removeItem(KEY); } catch (e) { /* fine */ } go(true); });
  $('dm-test').addEventListener('click', () => {
    if (!window.speechSynthesis) { $('dm-test').textContent = "This phone can't speak from a web page"; return; }
    const was = muted; muted = false;
    say('In a quarter mile: left at the stop sign onto Oak Rd.', { now: true });
    muted = was;
  });
  $('dm-mute').addEventListener('click', () => {
    muted = !muted; if (muted && window.speechSynthesis) speechSynthesis.cancel();
    $('dm-mute').classList.toggle('on', muted); $('dm-mute').textContent = muted ? '🔇 Muted' : '🔇 Mute';
    keep();
  });
  $('dm-repeat').addEventListener('click', () => {
    const r = rows[cur];
    if (done || !r) { say("You've arrived.", { now: true }); return; }
    const d = remaining(r);
    say((d !== null && d > AT_M ? 'In ' + distWords(d) + ': ' : '') + label(r), { now: true });
  });
  const saved = load();
  if (saved && saved.cur > 0 && Date.now() - (saved.at || 0) < 12 * 3600 * 1000) {
    $('dm-go').textContent = 'Continue from instruction ' + ((rows[saved.cur] || {}).num || saved.cur + 1);
    $('dm-over').hidden = false;
  }
  if ('serviceWorker' in navigator) navigator.serviceWorker.register(cfgEl.dataset.sw, { scope: cfgEl.dataset.sw.replace(/sw\.js$/, '') }).catch(() => {});
  if (!('speechSynthesis' in window)) $('dm-voice').disabled = true;
  window.DriveMode = { speakable, distWords, state: () => ({ cur, base, meter, fix, speed }) };   // for tests
})();
