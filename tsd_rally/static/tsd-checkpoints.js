// The Checkpoints page of a TSD route (tsd_checkpoints.py, tsd_checkpoints.html): a map of every out point
// and checkpoint (tap one to open it); and, with one open, the radius stepper, the direction (Any, Set:
// type degrees or drag the arrow on the map photo-spot.js draws, or Use my travel: the phone's GPS course
// while driving past slowly), and a map to place one that has no position yet. The position, capture and
// adjusted pin are photo-spot.js's, as on the other stop editors.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const tiles = m => L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' }).addTo(m);
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pinIcon = (tag, kind, on) => L.divIcon({ className: '', iconSize: null, iconAnchor: [18, 10],
    html: '<div class="cp-pin ' + esc(kind) + (on ? ' sel' : '') + '">' + esc(kind === 'outpoint' ? 'Out' : tag) + '</div>' });

  // ---------- the map of them all ----------
  const all = $('cp-map'), list = $('cp-list');
  if (all && list && window.L) {
    const map = L.map(all, { scrollWheelZoom: false });
    tiles(map);
    const pts = [];
    list.querySelectorAll('li[data-at]').forEach(li => {
      const at = JSON.parse(li.dataset.at);
      const m = L.marker(at, { icon: pinIcon(li.dataset.tag, li.dataset.kind, li.classList.contains('on')), title: li.dataset.tag }).addTo(map);
      m.on('click', () => { location.href = li.dataset.url; });
      pts.push(at);
    });
    if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 16 }); else map.setView([39.5, -98.35], 4);
  }

  const form = $('cp-form');
  if (!form) return;
  const checked = name => (form.querySelector('input[name=' + name + ']:checked') || {}).value;
  const setRadio = (name, v) => { const r = form.querySelector('input[name=' + name + '][value=' + v + ']'); if (r) r.checked = true; };

  // ---------- radius ----------
  const rad = $('radius_ft');
  form.querySelectorAll('[data-rstep]').forEach(b => b.addEventListener('click', () => {
    rad.value = Math.max(+rad.min, Math.min(+rad.max, (parseInt(rad.value, 10) || 200) + parseInt(b.dataset.rstep, 10)));
    rad.dispatchEvent(new Event('input'));
  }));

  // ---------- place one that has no position yet: click the map in the map's place ----------
  const wait = $('map-wait');
  if (wait && !wait.hidden && window.L && !(parseFloat($('lat').value) || parseFloat($('adj_lat') && $('adj_lat').value))) {
    wait.replaceChildren();
    wait.style.padding = '0';
    const map = L.map(wait);
    wait._place = map;                                  // photo-spot.js removes it when the position's map shows
    tiles(map);
    const others = JSON.parse(form.dataset.others);
    others.forEach(o => L.marker(o.aim, { icon: pinIcon(o.tag, o.kind, false), interactive: false, keyboard: false }).addTo(map));
    if (others.length) map.fitBounds(others.map(o => o.aim), { padding: [30, 30], maxZoom: 16 }); else map.setView([39.5, -98.35], 4);
    const tip = L.control({ position: 'bottomleft' });
    tip.onAdd = () => { const d = L.DomUtil.create('div'); d.style.cssText = 'background:var(--veil);padding:4px 8px;border-radius:6px;font:600 12px Inter,Arial';
      d.textContent = 'No position yet: tap where it is'; return d; };
    tip.addTo(map);
    map.on('click', e => {
      const lat = $('lat'), lon = $('lon');
      lat.value = e.latlng.lat.toFixed(6);
      lon.value = e.latlng.lng.toFixed(6);
      lat.dispatchEvent(new Event('input'));            // photo-spot.js: "Typed by hand", and its map with the pins
    });
  }

  // ---------- direction ----------
  const dirIn = $('direction');
  if (!dirIn) return;                                    // an out point: no direction
  const COMPASS = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest'];
  const word = d => COMPASS[Math.floor((((d % 360) + 360) % 360 + 22.5) / 45) % 8];
  let map = null, at = null, line = null, tip = null, watch = null, readings = [];
  function dest(p, deg, m) {
    const r = Math.PI / 180, R = 6371000;
    return L.latLng(p.lat + (m * Math.cos(deg * r)) / R / r, p.lng + (m * Math.sin(deg * r)) / (R * Math.cos(p.lat * r)) / r);
  }
  function bearing(a, b) {
    const r = Math.PI / 180, y = Math.sin((b.lng - a.lng) * r) * Math.cos(b.lat * r),
      x = Math.cos(a.lat * r) * Math.sin(b.lat * r) - Math.sin(a.lat * r) * Math.cos(b.lat * r) * Math.cos((b.lng - a.lng) * r);
    return (Math.atan2(y, x) / r + 360) % 360;
  }
  function drawArrow() {
    const mode = checked('dir_mode'), d = parseFloat(dirIn.value);
    const show = map && at && mode !== 'any' && !isNaN(d);
    if (!show) { if (line) { map.removeLayer(line); map.removeLayer(tip); line = tip = null; } return; }
    const end = dest(at, d, 45), back = dest(at, d + 180, 25);
    if (!line) {
      line = L.polyline([back, end], { color: '#1f5f93', weight: 4 }).addTo(map);
      tip = L.marker(end, { draggable: true, title: 'Drag to set the direction',
        icon: L.divIcon({ className: 'dir-tip', html: '<span style="display:block;font:800 26px/1 Arial;color:var(--navy-600)">&#9650;</span>',
                          iconSize: [26, 26], iconAnchor: [13, 13] }) }).addTo(map);
      tip.on('drag', () => { dirIn.value = Math.round(bearing(at, tip.getLatLng())); setRadio('dir_mode', 'set'); dirChanged(false); });
      tip.on('dragend', drawArrow);
    } else { line.setLatLngs([back, end]); if (!tip.dragging || !tip.dragging.moving) tip.setLatLng(end); }
    const el = tip.getElement();
    if (el && el.firstChild) el.firstChild.style.transform = 'rotate(' + d + 'deg)';
  }
  function stopTravel() { if (watch !== null) navigator.geolocation.clearWatch(watch); watch = null; }
  function dirChanged(redraw) {
    const mode = checked('dir_mode'), d = parseFloat(dirIn.value);
    $('dir-row').hidden = mode === 'any';
    $('dir-word').textContent = !isNaN(d) && mode !== 'any' ? 'heading ' + word(d) : '';
    const hint = $('dir-hint');
    if (mode === 'any') { hint.textContent = 'Counts for a car coming from any direction.'; stopTravel(); }
    else if (mode === 'set') { hint.textContent = 'Counts only for a car heading this way, give or take 60°: a car passing the other way, or coming back from a wrong turn, is ignored. Type degrees from north, or drag the arrow on the map.'; stopTravel(); }
    if (redraw !== false) drawArrow();
  }
  function startTravel() {
    if (!navigator.geolocation) { $('dir-hint').textContent = 'This browser has no GPS.'; return; }
    readings = [];
    $('dir-hint').textContent = 'Drive past the checkpoint slowly, the way teams will come. Waiting for movement…';
    let last = null;
    watch = navigator.geolocation.watchPosition(p => {
      const c = p.coords, here = L.latLng(c.latitude, c.longitude);
      let b = null;
      if (c.heading !== null && !isNaN(c.heading) && (c.speed || 0) > 2) b = c.heading;
      else if (last && here.distanceTo(last) >= 10) b = bearing(last, here);
      if (!last || here.distanceTo(last) >= 10) last = here;
      if (b === null) return;
      readings.push(b);
      const rs = readings.slice(-5), r = Math.PI / 180;
      const mean = (Math.atan2(rs.reduce((s, x) => s + Math.sin(x * r), 0), rs.reduce((s, x) => s + Math.cos(x * r), 0)) / r + 360) % 360;
      dirIn.value = Math.round(mean);
      $('dir-hint').textContent = 'Heading ' + word(mean) + ' (' + Math.round(mean) + '°) from ' + readings.length + ' reading' +
        (readings.length === 1 ? '' : 's') + (readings.length >= 5 ? '. Done: check the arrow, then Save.' : '. Keep going…');
      dirChanged(false);
      drawArrow();
      if (readings.length >= 5) { stopTravel(); setRadio('dir_mode', 'set'); $('dir-word').textContent = 'heading ' + word(mean); }
    }, err => { $('dir-hint').textContent = err.code === 1 ? 'Location is off for this site: allow it to use your direction of travel.' : 'Waiting for GPS…'; },
    { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
  }
  form.querySelectorAll('input[name=dir_mode]').forEach(r => r.addEventListener('change', () => {
    dirChanged();
    if (checked('dir_mode') === 'travel') startTravel();
  }));
  dirIn.addEventListener('input', () => { if (checked('dir_mode') === 'any') setRadio('dir_mode', 'set'); dirChanged(); });
  document.addEventListener('spot-pin', e => { map = e.detail.map; at = e.detail.at; drawArrow(); });
  dirChanged();
})();
