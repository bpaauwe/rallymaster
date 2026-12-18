// The marker form (markers.py, markers.html): the kind's points (+5, -3, 0) and the trap field, the
// points and radius steppers, and the direction: Any, Set (type degrees, or drag the arrow on the map
// that photo-spot.js draws), or Use my travel (the phone's GPS course while driving past slowly).
(function () {
  'use strict';
  const form = document.getElementById('marker-form');
  if (!form) return;
  const $ = id => document.getElementById(id);
  const pts = $('points'), rad = $('radius_ft'), dirIn = $('direction');
  const COMPASS = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest'];
  const word = d => COMPASS[Math.floor((((d % 360) + 360) % 360 + 22.5) / 45) % 8];
  const checked = name => (form.querySelector('input[name=' + name + ']:checked') || {}).value;
  const setRadio = (name, v) => { const r = form.querySelector('input[name=' + name + '][value=' + v + ']'); if (r) r.checked = true; };

  // ---------- kind and points ----------
  const KIND_HINT = { on: 'On course: found by teams on the right road. Adds its points.',
                      off: 'Off course: a trap down a wrong road. Costs its points; the penalty stands.',
                      msg: 'Message only: shows its message and scores nothing.' };
  function kindChanged(fromRadio) {
    const k = checked('kind');
    if (fromRadio) pts.value = form.querySelector('input[name=kind][value=' + k + ']').dataset.points;
    pts.readOnly = k === 'msg';
    $('trap-l').hidden = $('trap-hint').hidden = k !== 'off';
    $('kind-hint').textContent = KIND_HINT[k] || '';
  }
  form.querySelectorAll('input[name=kind]').forEach(r => r.addEventListener('change', () => kindChanged(true)));
  pts.addEventListener('input', () => {                   // a sign the other way changes the kind
    const n = parseInt(pts.value, 10);
    if (isNaN(n)) return;
    const k = n > 0 ? 'on' : n < 0 ? 'off' : checked('kind') === 'msg' ? 'msg' : 'msg';
    if (k !== checked('kind')) { setRadio('kind', k); kindChanged(false); }
  });
  function stepper(attr, input, lo, hi, dflt) {
    form.querySelectorAll('[' + attr + ']').forEach(b => b.addEventListener('click', () => {
      if (input.readOnly) return;
      input.value = Math.max(lo, Math.min(hi, (parseInt(input.value, 10) || dflt) + parseInt(b.getAttribute(attr), 10)));
      input.dispatchEvent(new Event('input'));
    }));
  }
  stepper('data-pstep', pts, -100, 100, 0);
  stepper('data-rstep', rad, parseInt(rad.min, 10), parseInt(rad.max, 10), 120);
  kindChanged(false);

  // ---------- direction ----------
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
    else if (mode === 'set') { hint.textContent = 'Counts only for a car heading this way, give or take 60°. Type degrees from north, or drag the arrow on the map.'; stopTravel(); }
    if (redraw !== false) drawArrow();
  }
  function startTravel() {
    if (!navigator.geolocation) { $('dir-hint').textContent = 'This browser has no GPS.'; return; }
    readings = [];
    $('dir-hint').textContent = 'Drive past the marker slowly, the way teams will come. Waiting for movement…';
    let last = null;
    watch = navigator.geolocation.watchPosition(p => {
      const c = p.coords, here = L.latLng(c.latitude, c.longitude);
      let b = null;
      if (c.heading !== null && !isNaN(c.heading) && (c.speed || 0) > 2) b = c.heading;
      else if (last && here.distanceTo(last) >= 10) b = bearing(last, here);
      if (!last || here.distanceTo(last) >= 10) last = here;
      if (b === null) return;
      readings.push(b);
      // the mean of the last few directions (on a circle)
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
