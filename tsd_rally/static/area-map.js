// The Event area section on the event page: the stops, the rectangle that just holds them (dotted)
// and the event area with its margin (dashed). Changing the margin redraws it before saving.
(function () {
  const box = document.getElementById('area-map');
  if (!box || !window.L) return;
  const d = JSON.parse(box.dataset.area);
  const M_PER_DEG = 111320;
  const [s, w, n, e] = d.inner;
  function widen(m) {
    const dlat = m / M_PER_DEG, dlon = m / (M_PER_DEG * Math.max(0.01, Math.cos((s + n) / 2 * Math.PI / 180)));
    return [[s - dlat, w - dlon], [n + dlat, e + dlon]];
  }
  const map = L.map(box, { scrollWheelZoom: false });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  L.rectangle([[s, w], [n, e]], { color: '#64748b', weight: 2, dashArray: '2 5', fill: false, interactive: false }).addTo(map);
  const input = document.getElementById('area-margin');
  const outer = L.rectangle(widen(parseFloat(input.value) * d.per), { color: '#1d4ed8', weight: 3, dashArray: '8 6', fillOpacity: 0.05 }).addTo(map);
  d.points.forEach(([k, lat, lon]) => L.marker([lat, lon], {
    icon: L.divIcon({ className: 'area-stop', html: k, iconSize: [26, 20] }), title: k, keyboard: false }).addTo(map));
  map.fitBounds(outer.getBounds(), { padding: [12, 12] });
  const size = document.getElementById('area-size');
  input.addEventListener('input', () => {
    const v = parseFloat(input.value);
    if (!(v > 0)) return;
    const b = widen(v * d.per);
    outer.setBounds(b);
    map.fitBounds(outer.getBounds(), { padding: [12, 12] });
    const mid = (s + n) / 2 * Math.PI / 180;
    const wd = (b[1][1] - b[0][1]) * M_PER_DEG * Math.cos(mid) / d.per, ht = (b[1][0] - b[0][0]) * M_PER_DEG / d.per;
    const unit = d.per > 1000 ? 'mi' : 'km';
    const bs = size.querySelectorAll('b');
    bs[0].textContent = wd.toFixed(1) + ' ' + unit + ' by ' + ht.toFixed(1) + ' ' + unit;
    bs[bs.length - 1].textContent = v + ' ' + unit;
  });
})();
