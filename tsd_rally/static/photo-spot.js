// The photo spot and card stop pages (photo.py, poker.py), from the photo-rally app: shrink a photo
// before upload (photo spots), capture a position from 15-60 s of GPS readings (the best kept, as
// gps.js does), drag an adjusted pin, and show a card stop's radius (#radius_ft) round it.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const num = s => { const x = parseFloat(s); return isNaN(x) ? null : x; };

  // ---------- Photo: shrink on the phone before upload ----------
  const fileIn = $('photo'), camIn = $('photo-camera'), prev = $('photo-preview'), pstat = $('photo-status');
  const takeBtn = $('photo-take'), chooseBtn = $('photo-choose'), discardBtn = $('photo-discard');
  const current = $('photo-current-box');                   // the photo already saved (and its Remove box), if any
  const MAX_SIDE = 1600;
  const IDLE_NOTE = 'Photos are made smaller on your device before they upload.';

  function loadImage(file) {
    return new Promise((resolve, reject) => {
      const img = new Image(), url = URL.createObjectURL(file);
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('unreadable')); };
      img.src = url;
    });
  }

  // The form submits whatever is in the #photo input, so both ways of getting a photo end up there.
  function setUploadFile(file) {
    const dt = new DataTransfer();
    dt.items.add(file);
    fileIn.files = dt.files;
  }

  function showNew(file, note) {
    setUploadFile(file);
    prev.src = URL.createObjectURL(file);
    prev.hidden = false;
    if (current) current.hidden = true;                     // the new photo replaces it once saved
    discardBtn.hidden = false;
    pstat.textContent = note;
  }

  function discardNew() {
    fileIn.value = '';
    camIn.value = '';
    prev.hidden = true;
    prev.removeAttribute('src');
    if (current) current.hidden = false;
    discardBtn.hidden = true;
    pstat.textContent = IDLE_NOTE;
  }

  async function handleFile(file) {
    if (!file) return;
    pstat.textContent = 'Preparing photo...';
    try {
      const img = await loadImage(file);
      const s = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.round(img.naturalWidth * s);
      c.height = Math.round(img.naturalHeight * s);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.85));
      if (!blob) throw new Error('encode failed');
      showNew(new File([blob], 'photo.jpg', { type: 'image/jpeg' }),
              'New photo ready (' + Math.round(blob.size / 1024) + ' KB). It is kept when you save.');
    } catch (e) {
      showNew(file, 'Could not make this photo smaller, so the original will upload when you save.');
    }
  }

  // With JavaScript, hide the browser's own file picker (and its filename) and use two plain buttons.
  if (fileIn) {
    $('photo-native').hidden = true;
    $('photo-buttons').hidden = false;
    const touch = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
    if (!touch) {                                             // no camera to open on a laptop
      takeBtn.hidden = true;
      chooseBtn.textContent = 'Choose a photo file';
  }
  takeBtn.addEventListener('click', () => camIn.click());
  chooseBtn.addEventListener('click', () => fileIn.click());
  discardBtn.addEventListener('click', discardNew);
  fileIn.addEventListener('change', () => handleFile(fileIn.files[0]));
  camIn.addEventListener('change', () => handleFile(camIn.files[0]));
  }

  // ---------- GPS: sample while standing still, keep the best fixes ----------
  const F = { lat: $('lat'), lon: $('lon'), acc: $('accuracy_m'), spread: $('spread_m'), n: $('samples') };
  const startBtn = $('gps-start'), stopBtn = $('gps-stop'), gstat = $('gps-status');
  let watchId = null, ticker = null, fixes = [], endAt = 0, wake = null;

  const summarize = RallyGPS.summarize;

  function onFix(pos) {
    const c = pos.coords;
    fixes.push({ lat: c.latitude, lon: c.longitude, acc: c.accuracy });
    refreshStatus();
  }

  function refreshStatus() {
    const left = Math.max(0, Math.ceil((endAt - Date.now()) / 1000));
    const last = fixes.length ? fixes[fixes.length - 1].acc : null;
    gstat.textContent = 'Sampling... ' + left + ' s left, ' + fixes.length + ' fixes' +
      (last !== null ? ', latest accuracy \u00b1' + last.toFixed(0) + ' m' : ', waiting for a fix');
    if (left === 0) finish();
  }

  function stopWatching() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    clearInterval(ticker);
    watchId = ticker = null;
    if (wake) { wake.release().catch(() => {}); wake = null; }
    startBtn.disabled = false;
    stopBtn.hidden = true;
  }

  function finish() {
    stopWatching();
    if (fixes.length < 3) {
      gstat.textContent = 'Only ' + fixes.length + ' fixes arrived. Move to open sky and try again.';
      return;
    }
    const r = summarize(fixes);
    F.lat.value = r.lat.toFixed(7);
    F.lon.value = r.lon.toFixed(7);
    F.acc.value = r.acc.toFixed(1);
    F.spread.value = r.spread.toFixed(1);
    F.n.value = r.n;
    gstat.textContent = 'Captured from ' + r.n + ' of ' + fixes.length + ' fixes: accuracy \u00b1' +
      r.acc.toFixed(0) + ' m, scatter ' + r.spread.toFixed(1) + ' m. Save to keep it.';
    const sum = $('gps-summary');                         // the Photo spots editor's summary box
    if (sum) {
      sum.innerHTML = '';
      const b = document.createElement('b');
      b.textContent = 'Captured';
      sum.append(b, ' \u00b7 \u00b1' + r.acc.toFixed(0) + ' m \u00b7 ' + r.n + ' readings (not saved yet)');
      startBtn.textContent = 'Capture again';
    }
    showOriginal();
  }

  function onError(err) {
    const why = { 1: 'Location permission was denied. Allow it for this site in the browser settings.',
                  2: 'The phone could not get a position. Try again in open sky.',
                  3: 'Timed out waiting for a position.' }[err.code] || err.message;
    if (err.code === 1) { stopWatching(); gstat.textContent = why; }
    else gstat.textContent = why + ' (' + fixes.length + ' fixes so far)';
  }

  startBtn.addEventListener('click', async () => {
    if (!navigator.geolocation) { gstat.textContent = 'This browser has no GPS support.'; return; }
    if (!window.isSecureContext) { gstat.textContent = 'GPS needs a secure (https) connection.'; return; }
    fixes = [];
    endAt = Date.now() + (parseInt($('gps-seconds').value, 10) || 30) * 1000;
    startBtn.disabled = true;
    stopBtn.hidden = false;
    try { if (navigator.wakeLock) wake = await navigator.wakeLock.request('screen'); } catch (e) { /* optional */ }
    watchId = navigator.geolocation.watchPosition(onFix, onError,
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    ticker = setInterval(refreshStatus, 500);
    refreshStatus();
  });
  stopBtn.addEventListener('click', finish);

  // ---------- Map: show the captured pin, drag an adjusted pin ----------
  const A = { lat: $('adj_lat'), lon: $('adj_lon') };
  const radiusIn = $('radius_ft');
  let map = null, origMk = null, adjMk = null, ring = null;

  function drawRing() {                         // a card stop's radius, round the pin that counts
    if (!map) return;
    const at = adjMk ? adjMk.getLatLng() : (origMk ? origMk.getLatLng() : null);
    // the pin that counts, for others drawing on the map (a marker's direction, marker-stop.js)
    document.dispatchEvent(new CustomEvent('spot-pin', { detail: { map: map, at: at } }));
    if (!radiusIn) return;
    const ft = num(radiusIn.value);
    if (!at || ft === null || ft <= 0) { if (ring) { map.removeLayer(ring); ring = null; } return; }
    const m = ft * 0.3048;
    if (ring) { ring.setLatLng(at); ring.setRadius(m); }
    else ring = L.circle(at, { radius: m, color: '#1d4ed8', weight: 2, dashArray: '6 6', fill: false }).addTo(map);
  }
  if (radiusIn) radiusIn.addEventListener('input', drawRing);

  function ensureMap(lat, lon) {
    if (typeof L === 'undefined') return false;
    if (!map) {
      $('map').hidden = false;
      const wait = $('map-wait');
      if (wait) { if (wait._place) wait._place.remove(); wait.hidden = true; }
      map = L.map('map').setView([lat, lon], 18);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
        { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
    }
    return true;
  }

  function showOriginal() {
    const lat = num(F.lat.value), lon = num(F.lon.value);
    if (lat === null || lon === null || !ensureMap(lat, lon)) return;
    if (origMk) origMk.setLatLng([lat, lon]);
    else origMk = L.circleMarker([lat, lon], { radius: 8, color: '#0b4a9e', fillOpacity: 0.7 })
                   .bindTooltip('Captured position').addTo(map);
    map.setView([lat, lon], map.getZoom());
    drawRing();
  }

  function placeAdjusted(lat, lon) {
    if (!ensureMap(lat, lon)) return;
    if (adjMk) { adjMk.setLatLng([lat, lon]); drawRing(); return; }
    adjMk = L.marker([lat, lon], { draggable: true }).bindTooltip('Adjusted position').addTo(map);
    adjMk.on('dragend', () => {
      const p = adjMk.getLatLng();
      A.lat.value = p.lat.toFixed(7);
      A.lon.value = p.lng.toFixed(7);
      drawRing();
    });
    drawRing();
  }

  $('adj-start').addEventListener('click', () => {
    const lat = num(A.lat.value) ?? num(F.lat.value), lon = num(A.lon.value) ?? num(F.lon.value);
    if (lat === null || lon === null) { gstat.textContent = 'Capture or enter a position first.'; return; }
    A.lat.value = lat.toFixed(7);
    A.lon.value = lon.toFixed(7);
    showOriginal();
    placeAdjusted(lat, lon);
  });
  $('adj-clear').addEventListener('click', () => {
    A.lat.value = A.lon.value = '';
    if (adjMk) { map.removeLayer(adjMk); adjMk = null; }
    drawRing();
  });
  // Typed or pasted by hand: "38.7421, -120.7987" in Latitude is split, and an earlier capture's
  // accuracy and readings no longer describe the position, so they're cleared.
  // Typed a key at a time, a pair isn't split until the field is left (it would split at "38.9, -1").
  const split = (el, e) => {
    if (e.type === 'input' && e.inputType && e.inputType.startsWith('insertText')) return;
    const m = el.value.match(/^\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (m) {
      el.value = m[1];
      (el === A.lat ? A.lon : F.lon).value = m[2];
    }
  };
  [F.lat, A.lat].forEach(el => el.addEventListener('change', e => split(el, e)));
  [F.lat, F.lon].forEach(el => el.addEventListener('change', showOriginal));
  [F.lat, F.lon, A.lat].forEach(el => el.addEventListener('input', e => {
    split(el, e);
    // pasted (or set by a script), the pins show at once: not only when the field is left, which on a tap
    // on Save would move the page under the tap, and Save would need a second one
    const typed = e.inputType && e.inputType.startsWith('insertText') || e.inputType && e.inputType.startsWith('delete');
    if (el === A.lat) {
      const la = num(A.lat.value), lo = num(A.lon.value);
      if (!typed && la !== null && lo !== null) placeAdjusted(la, lo);
      return;
    }
    if (!typed) showOriginal();
    F.acc.value = F.spread.value = F.n.value = '';
    const sum = $('gps-summary');
    if (sum) {
      sum.innerHTML = '';
      const b = document.createElement('b');
      b.textContent = 'Typed by hand';
      sum.append(b, ' (not saved yet)');
    }
  }));
  [A.lat, A.lon].forEach(el => el.addEventListener('change', () => {
    const lat = num(A.lat.value), lon = num(A.lon.value);
    if (lat !== null && lon !== null) placeAdjusted(lat, lon);
  }));

  showOriginal();                                     // existing photo spot: show its pins on load
  const al = num(A.lat.value), ao = num(A.lon.value);
  if (al !== null && ao !== null) placeAdjusted(al, ao);
})();
