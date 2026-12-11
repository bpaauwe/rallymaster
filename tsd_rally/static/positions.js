// The Positions page (drive_positions.py): pick an instruction, then click the map or drag its pin.
// Changes stay in the page until Save version, which sends them all as {line: "lat,lon" | ""}.
(function () {
  'use strict';
  const box = document.getElementById('pos-map');
  if (!box) return;
  const rows = JSON.parse(box.dataset.rows), track = JSON.parse(box.dataset.track || '[]');
  const byLine = new Map(rows.map(r => [r.line, r]));
  const changes = {};                      // line -> "lat,lon" or ""
  let sel = null;
  const fmt = (lat, lon) => lat.toFixed(6) + ',' + lon.toFixed(6);
  const trs = [...document.querySelectorAll('tr[data-line]')];
  const save = document.getElementById('pos-save'), clear = document.getElementById('pos-clear');
  const state = document.getElementById('pos-state');

  if (!window.L) { box.textContent = "The map couldn't load. Positions can still be typed in the route text."; return; }
  const map = L.map(box, { scrollWheelZoom: true });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  if (track.length > 1) L.polyline(track, { color: '#1f5f93', weight: 5, opacity: 0.55, interactive: false }).addTo(map);
  const pins = new Map();

  function icon(r, on) {
    return L.divIcon({ className: '', html: '<div class="pos-pin' + (on ? ' sel' : r.note ? ' note' : '') + '" style="width:22px;height:22px">' +
      (r.num || '•') + '</div>', iconSize: [22, 22], iconAnchor: [11, 11] });
  }
  function where(r) {
    if (r.line in changes) return changes[r.line] ? changes[r.line].split(',').map(Number) : null;
    return r.where;
  }
  function place(r) {
    const w = where(r), old = pins.get(r.line);
    if (old) { map.removeLayer(old); pins.delete(r.line); }
    if (!w) return;
    const m = L.marker(w, { icon: icon(r, sel === r), draggable: true, title: (r.num ? r.num + '. ' : '') + r.text }).addTo(map);
    m.on('click', () => select(r, false));
    m.on('dragend', () => { const p = m.getLatLng(); set(r, fmt(p.lat, p.lng)); select(r, false); });
    pins.set(r.line, m);
  }
  function paintRow(r) {
    const tr = trs.find(t => +t.dataset.line === r.line), cell = tr.querySelector('[data-where]'), w = where(r);
    cell.innerHTML = '';
    if (w) cell.textContent = w[0].toFixed(5) + ', ' + w[1].toFixed(5);
    else { const s = document.createElement('span'); s.className = 'none'; s.textContent = 'no position'; cell.append(s); }
    tr.classList.toggle('changed', r.line in changes);
  }
  function refresh() {
    const n = Object.keys(changes).length, placed = rows.filter(r => where(r)).length;
    state.textContent = placed + ' of ' + rows.length + ' lines have a position' + (n ? ' · ' + n + ' change' + (n === 1 ? '' : 's') + ' not saved' : '');
    save.disabled = !n;
    clear.disabled = !sel || !where(sel);
  }
  function set(r, value) {
    const orig = r.where ? fmt(r.where[0], r.where[1]) : '';
    if (value === orig) delete changes[r.line]; else changes[r.line] = value;
    place(r); paintRow(r); refresh();
  }
  function select(r, pan) {
    const prev = sel;
    sel = r;
    trs.forEach(t => t.classList.toggle('sel', +t.dataset.line === r.line));
    if (prev) place(prev);
    place(r);
    const w = where(r);
    if (pan && w) map.panTo(w);
    refresh();
  }
  trs.forEach(t => t.addEventListener('click', () => select(byLine.get(+t.dataset.line), true)));
  map.on('click', e => { if (sel) set(sel, fmt(e.latlng.lat, e.latlng.lng)); });
  clear.addEventListener('click', () => { if (sel) set(sel, ''); });

  rows.forEach(place);
  const pts = rows.filter(r => r.where).map(r => r.where).concat(track);
  if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 16 }); else map.setView([39.5, -98.35], 4);
  const first = rows.find(r => !r.where) || rows[0];
  if (first) select(first, false);

  document.getElementById('pos-form').addEventListener('submit', () => {
    document.getElementById('pos-data').value = JSON.stringify(changes);
  });
  window.addEventListener('beforeunload', e => { if (Object.keys(changes).length && !save.dataset.sending) { e.preventDefault(); e.returnValue = ''; } });
  save.addEventListener('click', () => { save.dataset.sending = '1'; });

  // Search: OpenStreetMap's Nominatim, a few results to jump to
  const q = document.getElementById('pos-search'), out = document.getElementById('pos-results');
  let timer = null;
  q.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); find(); } });
  q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(find, 700); });
  async function find() {
    const text = q.value.trim();
    out.replaceChildren();
    if (text.length < 3) return;
    try {
      const c = map.getCenter();
      const res = await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=5&q=' + encodeURIComponent(text) +
        '&viewbox=' + [c.lng - 1, c.lat + 1, c.lng + 1, c.lat - 1].join(','));
      const hits = await res.json();
      if (!hits.length) { out.textContent = 'Nothing found.'; return; }
      hits.forEach(h => {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'link'; b.textContent = h.display_name;
        b.addEventListener('click', () => { map.setView([+h.lat, +h.lon], 17); out.replaceChildren(); });
        out.append(b);
      });
    } catch (e) { out.textContent = "Search isn't available now."; }
  }
})();
