// The route page's View Map window (route.html): a dialog with the route's line on a map. Leaflet is
// loaded the first time the window opens, so the page itself stays light.
(function () {
  var dlg = document.getElementById('rt-map'), open = document.querySelector('[data-open-map]');
  if (!dlg || !open) return;
  var box = dlg.querySelector('[data-points]'), map = null;
  function load(src, css) {
    return new Promise(function (ok, fail) {
      var el = document.createElement(css ? 'link' : 'script');
      if (css) { el.rel = 'stylesheet'; el.href = src; } else { el.src = src; }
      el.onload = ok; el.onerror = fail; document.head.appendChild(el);
    });
  }
  function draw() {
    var pts = JSON.parse(box.dataset.points);
    map = L.map(box);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
    var line = L.polyline(pts, { color: '#0e3a5f', weight: 5, opacity: .9 }).addTo(map);
    L.circleMarker(pts[0], { radius: 7, color: '#0e3a5f', weight: 3, fillColor: '#fff', fillOpacity: 1 }).addTo(map).bindTooltip('Start');
    L.circleMarker(pts[pts.length - 1], { radius: 7, color: '#fff', weight: 2, fillColor: '#f26522', fillOpacity: 1 }).addTo(map).bindTooltip('Finish');
    map.fitBounds(line.getBounds(), { padding: [24, 24] });
  }
  open.addEventListener('click', function () {
    dlg.showModal();
    if (!box) return;
    if (map) { map.invalidateSize(); return; }
    var go = window.L ? Promise.resolve() : Promise.all([
      load('https://unpkg.com/leaflet@1.9.4/dist/leaflet.css', true), load('https://unpkg.com/leaflet@1.9.4/dist/leaflet.js')]);
    go.then(draw).catch(function () { box.textContent = 'The map could not be loaded. Check your connection and try again.'; });
  });
  dlg.querySelector('[data-close-map]').addEventListener('click', function () { dlg.close(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });   // a click outside the window
})();
