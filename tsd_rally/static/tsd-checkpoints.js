// The Checkpoints page of a TSD route (tsd_checkpoints.py): pick a checkpoint, then click the map to place
// it, or Capture here (about 15 s of GPS readings averaged, as on the Photo spots page). The positions are
// form fields; Save version saves them.
(function () {
  'use strict';
  const list = document.getElementById('cp-list');
  if (!list || !window.L) return;
  const cards = [...list.querySelectorAll('.cp-card')];
  const map = L.map('cp-map');
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' }).addTo(map);
  const pins = new Map();
  let sel = null;
  const field = (c, n) => c.querySelector('input[name^="' + n + '_"]');
  const pos = c => { const a = parseFloat(field(c, 'lat').value), b = parseFloat(field(c, 'lon').value); return isFinite(a) && isFinite(b) ? [a, b] : null; };
  const cls = c => 'cp-pin ' + (c.dataset.kind === 'outpoint' ? 'out' : c.dataset.kind) + (c === sel ? ' sel' : '');
  function pin(c) {
    const p = pos(c);
    let m = pins.get(c);
    if (!p) { if (m) { m.remove(); pins.delete(c); } return; }
    const icon = L.divIcon({ className: '', html: '<div class="' + cls(c) + '">' + c.dataset.tag + '</div>', iconSize: null, iconAnchor: [18, 10] });
    if (m) { m.setLatLng(p); m.setIcon(icon); return; }
    m = L.marker(p, { icon, draggable: true }).addTo(map);
    m.on('click', () => choose(c, true));
    m.on('dragend', () => { const ll = m.getLatLng(); set(c, ll.lat, ll.lng); });
    pins.set(c, m);
  }
  function set(c, lat, lon) {
    field(c, 'lat').value = lat.toFixed(6); field(c, 'lon').value = lon.toFixed(6);
    const none = c.querySelector('.none'); if (none) none.remove();
    pin(c);
  }
  function choose(c, scroll) {
    const was = sel; sel = c;
    cards.forEach(x => x.classList.toggle('sel', x === c));
    if (was) pin(was);
    pin(c);
    const p = pos(c);
    if (p) map.panTo(p);
    if (scroll) c.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
  cards.forEach(c => {
    pin(c);
    c.addEventListener('click', e => { if (!e.target.closest('input,select,button')) choose(c, false); });
    c.querySelectorAll('input,select').forEach(i => i.addEventListener('focus', () => choose(c, false)));
    ['lat', 'lon'].forEach(n => field(c, n).addEventListener('change', () => pin(c)));
    c.querySelector('[data-capture]').addEventListener('click', () => capture(c));
  });
  map.on('click', e => { if (sel) set(sel, e.latlng.lat, e.latlng.lng); });
  const all = cards.map(pos).filter(Boolean);
  if (all.length) map.fitBounds(all, { padding: [30, 30], maxZoom: 16 }); else map.setView([39.5, -98.35], 4);
  if (cards.length) choose(cards[0], false);

  // Capture here: standing at the checkpoint, about 15 s of readings averaged (gps.js)
  function capture(c) {
    const b = c.querySelector('[data-capture]');
    if (!navigator.geolocation || !window.RallyGPS) { b.textContent = 'No GPS here'; return; }
    choose(c, false);
    const fixes = [], until = Date.now() + 15000;
    b.disabled = true; b.textContent = 'Capturing…';
    const id = navigator.geolocation.watchPosition(p => {
      if (p.coords.accuracy <= 50) fixes.push({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy });
      b.textContent = 'Capturing… ' + fixes.length;
      if (Date.now() >= until) done();
    }, () => done(), { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    const timer = setTimeout(done, 16000);
    let over = false;
    function done() {
      if (over) return; over = true;
      navigator.geolocation.clearWatch(id); clearTimeout(timer); b.disabled = false;
      if (!fixes.length) { b.textContent = 'Capture here (no GPS reading)'; return; }
      const r = RallyGPS.summarize(fixes);
      set(c, r.lat, r.lon);
      b.textContent = 'Captured ±' + Math.round(r.acc) + ' m';
    }
  }
})();
