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
        text = document.getElementById('mm-start-text'), moveBtn = document.getElementById('mm-move-start');
  let movingStart = false;
  const bounds = L.latLngBounds([]);

  // the start: click the map to set it; once it's set, only dragging its pin or Move the start (then a
  // click) moves it, so clicks while looking round the map don't
  const startIcon = L.divIcon({ className: 'mm-start', html: 'S', iconSize: [20, 20] });
  let startPin = null;
  function setStart(ll) {
    start = [ll.lat, ll.lng];
    field.value = ll.lat.toFixed(5) + ',' + ll.lng.toFixed(5);
    text.textContent = ll.lat.toFixed(5) + ', ' + ll.lng.toFixed(5) + ': drag the start pin to move it';
    moveBtn.hidden = false;
    run.disabled = false;
    if (!startPin) {
      startPin = L.marker(ll, { icon: startIcon, draggable: true, title: 'Start', zIndexOffset: 1000 }).addTo(map);
      startPin.on('dragend', () => setStart(startPin.getLatLng()));
    } else startPin.setLatLng(ll);
  }
  if (start) { setStart(L.latLng(start[0], start[1])); bounds.extend(startPin.getLatLng()); }
  map.on('click', e => {
    if (placing) { place(e.latlng, placing); return; }
    if (!start || movingStart) {
      movingStart = false; el.style.cursor = ''; moveBtn.classList.remove('primary');
      setStart(e.latlng);
    }
  });
  moveBtn.addEventListener('click', () => {
    movingStart = !movingStart;
    el.style.cursor = movingStart ? 'crosshair' : '';
    moveBtn.classList.toggle('primary', movingStart);
    if (movingStart) text.textContent = 'Click the map where the course starts';
    else if (start) text.textContent = start[0].toFixed(5) + ', ' + start[1].toFixed(5) + ': drag the start pin to move it';
  });

  // the roads the map followed, and a pin per line
  path.forEach(piece => { if (piece.length > 1) { const p = L.polyline(piece, { color: '#1f5f93', weight: 4, opacity: 0.85 }).addTo(map); bounds.extend(p.getBounds()); } });
  const pins = {}, trs = {};
  document.querySelectorAll('tr[data-line]').forEach(tr => { trs[tr.dataset.line] = tr; tr.addEventListener('click', () => pick(tr.dataset.line, true)); });
  rows.forEach(r => {
    if (!r.map_where) return;
    const icon = L.divIcon({ className: 'mm-pin' + (r.notes.length ? ' flag' : ''), html: r.num || '·', iconSize: [20, 20] });
    const m = L.marker(r.map_where, { icon, title: (r.num ? r.num + '. ' : '') + r.text, draggable: true }).addTo(map);
    m.on('click', () => pick(String(r.line), false));
    m.on('dragend', () => place(m.getLatLng(), String(r.line)));      // drag a pin: Move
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

  // Place (a line the map couldn't follow) and Move (one in the wrong place, or drag its pin): click the
  // map, and it's measured along the roads from the line before; the next line is measured again from it,
  // and the lines after that shift by the same difference, until the mileage starts again.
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
  // Lines placed or moved here ride along with Follow again (the start form's 'placed'), so the map keeps
  // them where they were put, this run and the ones after
  const placedField = document.getElementById('mm-placed');
  function keepPlaced(line, where) {
    if (!placedField) return;
    let p = {};
    try { p = JSON.parse(placedField.value || '{}'); } catch (e) { p = {}; }
    p[line] = where;
    placedField.value = JSON.stringify(p);
  }
  function stopPlacing() { placing = null; note.hidden = true; el.style.cursor = ''; }
  function has(line) { const g = got[line]; return g && g[1] ? { line: +line, where: g[1], miles: g[0] } : null; }
  function before(line) {           // the nearest line above with a position (from the map, or placed)
    let best = null;
    for (const r of rows) { if (r.line >= +line) break; best = has(r.line) || best; }
    return best;
  }
  function after(line) {            // the nearest line below with a position
    for (const r of rows) if (r.line > +line && has(r.line)) return has(r.line);
    return null;
  }
  function nearby(ll) {             // about 12 pixels at the map's zoom, in metres: what counts as on a road
    return 12 * 40075016.686 * Math.cos(ll.lat * Math.PI / 180) / Math.pow(2, map.getZoom() + 8);
  }
  async function drive(from, to, within) {
    const res = await fetch(el.dataset.measure, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': el.dataset.csrf },
                                                 body: JSON.stringify({ from, to, within }) });
    return res.json();
  }
  const fix = (v) => (Math.max(0, v)).toFixed(2);
  // the stretch times: a moved line's and the next one's change, and with them the course's driving time
  const legs = {}; rows.forEach(r => { legs[r.line] = r.seconds; });
  const driveEl = document.getElementById('mm-drive');
  let driveS = driveEl ? parseFloat(driveEl.dataset.seconds) : null;
  const hm = (sec) => { const m = Math.round(sec / 60); return Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0'); };
  const ms = (sec) => { const t = Math.round(sec); return Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0'); };
  function setLeg(line, seconds, mph) {
    const cell = trs[line].querySelector('td.mm-leg');
    if (driveS != null && legs[line] != null) driveS += seconds - legs[line];
    else if (driveS != null) driveS += seconds;
    legs[line] = seconds;
    cell.innerHTML = ms(seconds) + '<div class="tiny muted">' + mph + ' mph</div>';
    if (driveEl && driveS != null) {
      driveEl.textContent = 'About ' + hm(driveS) + ' to drive';
      const label = document.getElementById('mm-drive-hm'), field = document.getElementById('mm-drive-field');
      if (label) label.textContent = hm(driveS);
      if (field) field.value = hm(driveS);
    }
  }
  function show(line, mileage, remark, tick) {
    const tr = trs[line];
    tr.querySelector('.mm-mi').textContent = mileage || '';
    const btn = tr.querySelector('button[data-place]');
    if (btn) btn.textContent = 'Move';
    let tag = tr.querySelector('.mm-moved');
    if (!tag) { tag = document.createElement('div'); tag.className = 'tiny muted mm-moved'; tr.querySelector('td.map').append(tag); }
    tag.textContent = remark;
    if (!tick) return;                 // measured again or shifted: its tick stays as it was
    const pickCell = tr.querySelector('td');
    let box = pickCell.querySelector('input');
    if (!box) {
      pickCell.innerHTML = '<input type="checkbox" data-pick="' + line + '" aria-label="Use the map\'s figures for this line">';
      box = pickCell.querySelector('input');
      box.addEventListener('click', e => e.stopPropagation());
      box.addEventListener('change', () => toggle(line, box.checked));
    }
    box.checked = true;
    toggle(line, true);
  }
  async function place(ll, line) {
    line = line || placing;
    const r = byLine[line], prev = before(line);
    stopPlacing();
    note.hidden = false;
    note.innerHTML = '<span class="busy-spin small" aria-hidden="true"></span>Measuring along the roads…';
    let where = [+ll.lat.toFixed(5), +ll.lng.toFixed(5)], mileage = null;
    const msgs = [];
    try {
      if (prev) {
        const d = await drive(prev.where, where, nearby(ll));
        if (d.ok) {
          where = [d.lat, d.lon];
          if (r.zero) mileage = '0.00';
          else if (prev.miles != null) mileage = fix(parseFloat(prev.miles) + d.miles);
          L.polyline(d.path, { color: '#1f5f93', weight: 4, opacity: 0.6, dashArray: '6 6' }).addTo(map);
          if (d.seconds != null) setLeg(line, d.seconds, d.mph);
        } else msgs.push(d.error);
      } else msgs.push('No line above it has a position, so its mileage is left as it is.');
      got[line] = [mileage, where];
      keepPlaced(line, where);
      show(line, mileage, byLine[line].map_where ? 'moved' : 'placed', true);
      if (pins[line]) pins[line].setLatLng(where);
      else {
        const icon = L.divIcon({ className: 'mm-pin sel', html: r.num || '·', iconSize: [20, 20] });
        pins[line] = L.marker(where, { icon, title: r.text, draggable: true }).addTo(map);
        pins[line].on('dragend', () => place(pins[line].getLatLng(), line));
      }
      // the next line, measured again from here; the ones after it move by the same difference
      const next = after(line), nr = next && byLine[next.line];
      if (next && mileage != null && next.miles != null && !nr.zero) {
        const d = await drive(where, next.where, 150);
        if (d.ok) {
          const delta = parseFloat(mileage) + d.miles - parseFloat(next.miles);
          L.polyline(d.path, { color: '#1f5f93', weight: 4, opacity: 0.6, dashArray: '6 6' }).addTo(map);
          if (d.seconds != null) setLeg(next.line, d.seconds, d.mph);
          let n = 0, section = nr.section;
          for (const row of rows) {
            if (row.line < next.line) continue;
            if (row.line > next.line && (row.zero || (row.section != null && row.section !== section))) break;
            const g = got[row.line];
            if (!g || g[0] == null) continue;
            g[0] = fix(parseFloat(g[0]) + delta);
            show(row.line, g[0], row.line === next.line ? 'measured again' : 'shifted', false);
            n++;
          }
          if (Math.abs(delta) >= 0.005)
            msgs.push('Line ' + (byLine[line].num || line) + (byLine[line].map_where ? ' moved' : ' placed') + '; ' + n +
                      ' line' + (n === 1 ? '' : 's') + ' after it ' + (delta > 0 ? '+' : '') + delta.toFixed(2) + ' mi.');
        } else msgs.push("Couldn't measure on to line " + (nr.num || next.line) + ' from there: check the lines after it.');
      }
    } catch (e) { msgs.push("Couldn't measure it just now."); }
    results.value = JSON.stringify(got);
    if (msgs.length) { note.hidden = false; note.textContent = msgs.join(' '); setTimeout(() => { note.hidden = true; }, 8000); }
    else note.hidden = true;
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

// Changing the wording here (mapmiles/views.py apply_edits): Edit, Add after and Delete make fields in the
// start form (edit_<line>, add_<line>_<k>, del), which Follow again sends with the course; until then Use
// these is held back, since its figures are for the old wording. Each can be taken back: Undo on an edit,
// Remove on an added line, Undo delete on a deleted one; with nothing left changed, the page is as it was.
(function () {
  const form = document.getElementById('mm-start-form'), table = document.querySelector('table.mm');
  if (!form || !table) return;
  const run = document.getElementById('mm-run'), use = document.getElementById('mm-use'), banner = document.getElementById('mm-edited');
  const runText = run.textContent, runPrimary = run.classList.contains('primary'), bannerHTML = banner.innerHTML, bannerHidden = banner.hidden;
  const changes = new Set();           // 'edit:<line>', 'add:<line>_<k>', 'del:<line>'
  let added = 0;
  function paint() {
    if (!changes.size) {
      banner.innerHTML = bannerHTML; banner.hidden = bannerHidden;
      run.textContent = runText; run.classList.toggle('primary', runPrimary);
      if (use) { use.disabled = false; use.title = ''; }
      return;
    }
    const n = changes.size;
    banner.hidden = false;
    banner.innerHTML = '';
    banner.append(Object.assign(document.createElement('b'), { textContent: n + ' change' + (n === 1 ? '' : 's') + ' to the wording' }),
                  ': press ', Object.assign(document.createElement('b'), { textContent: 'Follow again with your changes' }),
                  ' to see the map follow them. Use these waits until then.');
    run.textContent = 'Follow again with your changes';
    run.classList.add('primary');
    if (use) { use.disabled = true; use.title = 'Follow again first: these figures are for the old wording'; }
  }
  const mark = (key, on) => { if (on) changes.add(key); else changes.delete(key); paint(); };
  const button = (text, title) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'link tiny'; b.textContent = text; if (title) b.title = title; return b; };
  function stopKeys(input) {
    input.addEventListener('click', ev => ev.stopPropagation());
    input.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); input.blur(); } });
  }
  table.addEventListener('click', e => {
    const b = e.target.closest('button[data-edit],button[data-add],button[data-del]');
    if (!b) return;
    e.stopPropagation();
    const tr = b.closest('tr'), line = b.dataset.edit || b.dataset.add || b.dataset.del;
    if (b.dataset.edit) {
      const span = tr.querySelector('.mm-text');
      let input = tr.querySelector('input.mm-edit');
      if (input) { input.focus(); return; }
      input = document.createElement('input');
      input.className = 'mm-edit'; input.name = 'edit_' + line; input.setAttribute('form', form.id);
      input.value = span.dataset.raw; input.setAttribute('aria-label', 'New wording');
      const undo = button('Undo', 'Put the wording back as it was');
      undo.addEventListener('click', ev => {
        ev.stopPropagation();
        input.remove(); undo.remove(); span.hidden = false; b.hidden = false;
        mark('edit:' + line, false);
      });
      span.hidden = true; b.hidden = true;
      span.after(input);
      b.after(undo);
      stopKeys(input);
      input.addEventListener('input', () => mark('edit:' + line, input.value.trim() !== span.dataset.raw.trim()));
      input.focus(); input.select();
    } else if (b.dataset.add) {
      added += 1;
      const key = 'add:' + line + '_' + added;
      const row = document.createElement('tr'); row.className = 'added';
      const td = document.createElement('td'); td.colSpan = 6;
      const input = document.createElement('input');
      input.className = 'mm-edit'; input.name = 'add_' + line + '_' + added; input.setAttribute('form', form.id);
      input.placeholder = 'The new line, like RIGHT on Main St. (start it with NOTE for a note)';
      input.setAttribute('aria-label', 'New line');
      const remove = button('Remove', 'Take this new line out');
      remove.addEventListener('click', ev => { ev.stopPropagation(); row.remove(); mark(key, false); });
      stopKeys(input);
      input.addEventListener('input', () => mark(key, !!input.value.trim()));
      td.append(input, remove); row.append(td);
      let after = tr;
      while (after.nextElementSibling && after.nextElementSibling.classList.contains('added')) after = after.nextElementSibling;
      after.after(row);
      input.focus();
    } else if (b.dataset.del) {
      const gone = !tr.classList.contains('gone');
      tr.classList.toggle('gone', gone);
      let field = form.querySelector('input[name="del"][value="' + line + '"]');
      if (gone && !field) {
        field = document.createElement('input'); field.type = 'hidden'; field.name = 'del'; field.value = line; form.append(field);
      } else if (!gone && field) field.remove();
      b.textContent = gone ? 'Undo delete' : 'Delete';
      b.title = gone ? 'Keep this line after all' : 'Take this line out';
      mark('del:' + line, gone);
    }
  });
})();
