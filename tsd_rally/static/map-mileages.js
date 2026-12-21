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
  map.on('click', e => setStart(e.latlng));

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
  document.querySelectorAll('input[data-pick]').forEach(box => {
    box.addEventListener('click', e => e.stopPropagation());
    box.addEventListener('change', () => {
      const line = box.dataset.pick, have = useForm.querySelector('input[data-take="' + line + '"]');
      if (box.checked && !have) {
        const h = document.createElement('input'); h.type = 'hidden'; h.name = 'take'; h.value = line; h.dataset.take = line;
        useForm.append(h);
      } else if (!box.checked && have) have.remove();
    });
  });

  if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
  else if (area) map.fitBounds([[area[1], area[0]], [area[3], area[2]]]);
  else map.setView([38.6, -121.0], 9);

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
  if (q.value && !start) find();
})();
