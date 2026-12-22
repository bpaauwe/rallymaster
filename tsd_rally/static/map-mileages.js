// Mileages from the map (templates/map_mileages.html): the start pin, the roads followed and a pin per
// line, and the table and map picking each other's line.
(function () {
  const el = document.getElementById('mm-map');
  if (!el || !window.L) return;
  const read = name => { try { return JSON.parse(el.dataset[name] || 'null'); } catch (e) { return null; } };
  const area = read('area'), path = read('path') || [], rows = read('rows') || [];
  let start = read('start');
  const map = L.map(el);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  const field = document.getElementById('mm-start'), run = document.getElementById('mm-run'),
        text = document.getElementById('mm-start-text');
  const bounds = L.latLngBounds([]);

  // the start: drag the pin or click the map
  const startIcon = L.divIcon({ className: 'mm-start', html: 'S', iconSize: [20, 20] });
  let startPin = null;
  function setStart(ll) {
    start = [ll.lat, ll.lng];
    field.value = ll.lat.toFixed(5) + ',' + ll.lng.toFixed(5);
    text.textContent = ll.lat.toFixed(5) + ', ' + ll.lng.toFixed(5) + ': drag the start pin, or click the map, to move it';
    run.disabled = false;
    if (!startPin) {
      startPin = L.marker(ll, { icon: startIcon, draggable: true, title: 'Start', zIndexOffset: 1000 }).addTo(map);
      startPin.on('dragend', () => setStart(startPin.getLatLng()));
    } else startPin.setLatLng(ll);
  }
  if (start) { setStart(L.latLng(start[0], start[1])); bounds.extend(startPin.getLatLng()); }
  map.on('click', e => placing ? place(e.latlng) : setStart(e.latlng));

  // the roads the map followed, and a pin per line
  path.forEach(piece => { if (piece.length > 1) { const p = L.polyline(piece, { color: '#1f5f93', weight: 4, opacity: 0.85 }).addTo(map); bounds.extend(p.getBounds()); } });
  const pins = {}, trs = {};
  document.querySelectorAll('tr[data-line]').forEach(tr => { trs[tr.dataset.line] = tr; tr.addEventListener('click', () => pick(tr.dataset.line, true)); });
  rows.forEach(r => {
    if (!r.map_where) return;
    const icon = L.divIcon({ className: 'mm-pin' + (r.notes.length ? ' flag' : ''), html: r.num || '·', iconSize: [20, 20] });
    const m = L.marker(r.map_where, { icon, title: (r.num ? r.num + '. ' : '') + r.text }).addTo(map);
    m.on('click', () => pick(String(r.line), false));
    pins[r.line] = m;
    bounds.extend(m.getLatLng());
  });
  let current = null;
  function pick(line, pan) {
    if (current && trs[current]) trs[current].classList.remove('sel');
    if (current && pins[current]) pins[current].getElement()?.classList.remove('sel');
    current = line;
    if (trs[line]) { trs[line].classList.add('sel'); if (!pan) trs[line].scrollIntoView({ block: 'nearest' }); }
    if (pins[line]) { pins[line].getElement()?.classList.add('sel'); if (pan) map.panTo(pins[line].getLatLng()); }
  }

  // the tick boxes in the table choose which lines' figures are used (hidden 'take' fields in the form)
  const useForm = document.querySelector('form[action*="/map-mileages/use"]');
  function toggle(line, on) {
    const have = useForm.querySelector('input[data-take="' + line + '"]');
    if (on && !have) {
      const h = document.createElement('input'); h.type = 'hidden'; h.name = 'take'; h.value = line; h.dataset.take = line;
      useForm.append(h);
    } else if (!on && have) have.remove();
  }
  document.querySelectorAll('input[data-pick]').forEach(box => {
    box.addEventListener('click', e => e.stopPropagation());
    box.addEventListener('change', () => toggle(box.dataset.pick, box.checked));
  });

  // where the map opens: what's on it, else the course's own positions or region (view), else the map's area
  const view = read('view');
  if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
  else if (view) map.fitBounds([[view[1], view[0]], [view[3], view[2]]], { padding: [24, 24], maxZoom: 15 });
  else if (area) map.fitBounds([[area[1], area[0]], [area[3], area[2]]]);
  else map.setView([38.6, -121.0], 9);

  // Place: a line the map couldn't follow, clicked on the map, measured along the roads from the line before
  let placing = null;
  const note = document.getElementById('mm-placing'), results = useForm && useForm.querySelector('textarea[name=results]');
  const got = results ? JSON.parse(results.value || '{}') : {};
  const byLine = {}; rows.forEach(r => { byLine[r.line] = r; });
  document.querySelectorAll('button[data-place]').forEach(b => b.addEventListener('click', e => {
    e.stopPropagation();
    placing = b.dataset.place;
    const r = byLine[placing];
    note.hidden = false;
    note.textContent = 'Click the map where line ' + (r.num || placing) + ' is: "' + r.text + '". Esc to stop.';
    el.style.cursor = 'crosshair';
  }));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && placing) stopPlacing(); });
  function stopPlacing() { placing = null; note.hidden = true; el.style.cursor = ''; }
  function before(line) {           // the nearest line above with a position (from the map, or placed)
    let best = null;
    for (const r of rows) {
      if (r.line >= +line) break;
      const g = got[r.line];
      if (g && g[1]) best = { line: r.line, where: g[1], miles: g[0] };
    }
    return best;
  }
  function nearby(ll) {             // about 12 pixels at the map's zoom, in metres: what counts as on a road
    return 12 * 40075016.686 * Math.cos(ll.lat * Math.PI / 180) / Math.pow(2, map.getZoom() + 8);
  }
  async function place(ll) {
    const line = placing, r = byLine[line], prev = before(line);
    stopPlacing();
    let where = [+ll.lat.toFixed(5), +ll.lng.toFixed(5)], mileage = null, msg = '';
    if (prev) {
      try {
        const res = await fetch(el.dataset.measure, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': el.dataset.csrf },
                                                     body: JSON.stringify({ from: prev.where, to: where, within: nearby(ll) }) });
        const d = await res.json();
        if (d.ok) {
          where = [d.lat, d.lon];
          if (prev.miles != null) mileage = (parseFloat(prev.miles) + d.miles).toFixed(2);
          L.polyline(d.path, { color: '#1f5f93', weight: 4, opacity: 0.6, dashArray: '6 6' }).addTo(map);
        } else msg = d.error;
      } catch (e) { msg = "Couldn't measure it just now."; }
    } else msg = 'No line above it has a position, so only its position is set.';
    got[line] = [mileage, where];
    results.value = JSON.stringify(got);
    const tr = trs[line];
    const cell = tr.querySelector('td.map');
    cell.textContent = mileage || '';
    if (!mileage) cell.insertAdjacentHTML('beforeend', '<div class="tiny muted">placed</div>');
    const pickCell = tr.querySelector('td');
    if (!pickCell.querySelector('input')) {
      pickCell.innerHTML = '<input type="checkbox" data-pick="' + line + '" checked aria-label="Use the placed position for this line">';
      const box = pickCell.querySelector('input');
      box.addEventListener('click', e => e.stopPropagation());
      box.addEventListener('change', () => toggle(line, box.checked));
    }
    toggle(line, true);
    const icon = L.divIcon({ className: 'mm-pin sel', html: r.num || '·', iconSize: [20, 20] });
    if (pins[line]) pins[line].setLatLng(where); else { pins[line] = L.marker(where, { icon, title: r.text }).addTo(map); }
    if (msg) { note.hidden = false; note.textContent = msg; setTimeout(() => { note.hidden = true; }, 6000); }
  }

  // search: OpenStreetMap's Nominatim, as on the Positions page
  const q = document.getElementById('mm-search'), out = document.getElementById('mm-results');
  let timer = null;
  q.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); find(); } });
  q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(find, 700); });
  async function find() {
    const words = q.value.trim();
    out.replaceChildren();
    if (words.length < 3) return;
    try {
      const vb = area ? '&viewbox=' + [area[0], area[3], area[2], area[1]].join(',') : '';
      const res = await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=5&q=' + encodeURIComponent(words) + vb);
      const hits = await res.json();
      if (!hits.length) { out.textContent = 'Nothing found.'; return; }
      hits.forEach(h => {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'link'; b.textContent = h.display_name;
        b.addEventListener('click', () => { map.setView([+h.lat, +h.lon], 17); out.replaceChildren(); });
        out.append(b);
      });
    } catch (e) { out.textContent = "Search isn't available now."; }
  }
  if (q.value && !start && !view) find().then(() => {      // the start address: open the map on its first match
    const first = out.querySelector('button'); if (first) first.click();
  });
})();
