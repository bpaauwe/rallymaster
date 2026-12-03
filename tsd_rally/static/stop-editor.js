// The stop editors (stop_editor.py): drag to reorder, the question form's parts (kind of answer,
// answer and choice rows, the points stepper, the instruction picker), and "at the location":
// a reference photo (made smaller on the phone, which also drops its GPS data) and a spot (a few
// seconds of GPS, the best fixes kept, as gps.js does). Everything works without this script too,
// just less handily: Move up/down buttons, plain file input, a select for the instruction.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);

  // ---------- confirm buttons ----------
  document.querySelectorAll('[data-confirm]').forEach(b => b.addEventListener('click', e => {
    if (!confirm(b.dataset.confirm)) e.preventDefault();
  }));

  // ---------- reorder: drag the ⋮⋮ grip (touch or mouse); Move up/down stay for keyboards ----------
  const list = $('se-list');
  if (list) {
    let drag = null;
    const items = () => Array.from(list.children);
    list.addEventListener('pointerdown', e => {
      const grip = e.target.closest('.grip');
      if (!grip) return;
      const li = grip.closest('li');
      e.preventDefault();
      grip.setPointerCapture(e.pointerId);
      drag = { li: li, grip: grip, startY: e.clientY, order: items().map(x => x.dataset.key).join(',') };
      li.classList.add('dragging');
    });
    list.addEventListener('pointermove', e => {
      if (!drag) return;
      const y = e.clientY;
      drag.li.style.transform = 'translateY(' + (y - drag.startY) + 'px)';
      const others = items().filter(x => x !== drag.li);
      for (const o of others) {
        const r = o.getBoundingClientRect(), mid = r.top + r.height / 2;
        const before = drag.li.compareDocumentPosition(o) & Node.DOCUMENT_POSITION_FOLLOWING;
        if (before && y > mid) {                          // moved down past o
          const top = drag.li.getBoundingClientRect().top;
          o.after(drag.li);
          drag.startY += drag.li.getBoundingClientRect().top - top;
          break;
        }
        if (!before && y < mid) {                         // moved up past o
          const top = drag.li.getBoundingClientRect().top;
          o.before(drag.li);
          drag.startY += drag.li.getBoundingClientRect().top - top;
          break;
        }
      }
      drag.li.style.transform = 'translateY(' + (y - drag.startY) + 'px)';
    });
    const end = async () => {
      if (!drag) return;
      const d = drag;
      drag = null;
      d.li.classList.remove('dragging');
      d.li.style.transform = '';
      const order = items().map(x => x.dataset.key).join(',');
      if (order === d.order) return;
      items().forEach((x, i) => { const n = x.querySelector('.num'); if (n) n.textContent = i + 1; });
      const next = d.li.nextElementSibling;
      const body = new FormData();
      body.append('csrf_token', list.dataset.csrf);
      body.append('_kind', list.dataset.kind || 'questions');
      body.append('key', d.li.dataset.key);
      body.append('before', next ? next.dataset.key : '');
      try {
        const r = await fetch(list.dataset.orderUrl, { method: 'POST', body: body, credentials: 'same-origin',
                                                      headers: { 'Accept': 'application/json' } });
        if (!r.ok) throw new Error(r.status);
        const r2 = await r.json().catch(() => ({}));
        if (r2.queued) { location.replace(location.pathname + '?queued=1'); return; }
        location.reload();                                // shows the save bar and the Changed tags
      } catch (err) {
        alert('The new order could not be saved. Check the signal and try again.');
        location.reload();
      }
    };
    list.addEventListener('pointerup', end);
    list.addEventListener('pointercancel', end);
  }

  const form = $('q-form');
  if (!form) return;

  // ---------- kind of answer: show the fields it uses ----------
  const kinds = form.querySelectorAll('input[name=qtype]');
  const showKind = () => {
    const k = (form.querySelector('input[name=qtype]:checked') || {}).value || 'text';
    form.querySelectorAll('[data-for]').forEach(el => {
      const on = el.dataset.for === k;
      el.hidden = !on;
      el.querySelectorAll('input').forEach(i => { i.disabled = !on; });
    });
  };
  kinds.forEach(r => r.addEventListener('change', showKind));
  showKind();

  // ---------- answer and choice rows ----------
  const renumber = box => box.querySelectorAll('input[type=radio]').forEach((r, i) => { r.value = i; });
  form.addEventListener('click', e => {
    const x = e.target.closest('.rowin .x');
    if (x) {
      const box = x.closest('.rows'), row = x.closest('.rowin');
      if (box.children.length > 1) row.remove();
      else row.querySelector('input:not([type=radio])').value = '';
      renumber(box);
      return;
    }
    const add = e.target.closest('[data-add]');
    if (add) {
      const box = $(add.dataset.add), row = box.lastElementChild.cloneNode(true);
      row.querySelectorAll('input').forEach(i => { if (i.type === 'radio') i.checked = false; else i.value = ''; });
      box.appendChild(row);
      renumber(box);
      row.querySelector('input:not([type=radio])').focus();
    }
  });

  // ---------- number: say what scores by itself ----------
  const numIn = form.querySelector('input[name=number]'), within = form.querySelector('input[name=within]');
  const note = $('num-note');
  const numNote = () => {
    const a = parseFloat(numIn.value), w = parseFloat(within.value) || 0;
    if (isNaN(a)) { note.textContent = 'Leave it empty to grade every answer by hand.'; return; }
    const fmt = x => String(Math.round(x * 1000) / 1000);
    note.textContent = (w > 0 ? fmt(a - w) + ' to ' + fmt(a + w) : fmt(a)) +
      ' score' + (w > 0 ? '' : 's') + ' by ' + (w > 0 ? 'themselves' : 'itself') + '. Anything else is graded by hand.';
  };
  if (numIn) { numIn.addEventListener('input', numNote); within.addEventListener('input', numNote); numNote(); }

  // ---------- points stepper ----------
  const pts = form.querySelector('input[name=points]');
  form.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => {
    const v = Math.max(0, Math.min(1000, (parseInt(pts.value, 10) || 0) + parseInt(b.dataset.step, 10)));
    pts.value = v;
  }));

  // ---------- the instruction picker ----------
  const sheet = $('near-picker'), nearIn = $('near'), nearText = $('near-text'), search = $('near-search');
  const nearNote = $('near-note');
  if (sheet && sheet.showModal) {
    const buttons = sheet.querySelectorAll('[data-value]');
    const mark = () => buttons.forEach(b => {
      const on = b.dataset.value.toUpperCase() === nearIn.value.toUpperCase();
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (on) nearNote.hidden = !b.dataset.newLabel;
    });
    $('near-btn').addEventListener('click', () => {
      search.value = '';
      buttons.forEach(b => { b.parentNode.hidden = false; });
      mark();
      sheet.showModal();
      const on = sheet.querySelector('[aria-pressed=true]');
      if (on) on.scrollIntoView({ block: 'center' });
    });
    buttons.forEach(b => b.addEventListener('click', () => {
      nearIn.value = b.dataset.value;
      nearText.textContent = b.dataset.text;
      mark();
      if (!b.dataset.newLabel) sheet.close();
    }));
    search.addEventListener('input', () => {
      const q = search.value.trim().toLowerCase();
      buttons.forEach(b => { b.parentNode.hidden = q && !b.textContent.toLowerCase().includes(q); });
    });
    sheet.querySelector('[data-close]').addEventListener('click', () => sheet.close());
    sheet.addEventListener('click', e => { if (e.target === sheet) sheet.close(); });
    document.querySelectorAll('noscript').forEach(n => n.remove());
  }

  // ---------- reference photo: made smaller on the phone ----------
  const refFile = $('ref-file'), refCam = $('ref-camera'), refPrev = $('ref-preview'), refStat = $('ref-status');
  const MAX_SIDE = 1600;
  function loadImage(file) {
    return new Promise((resolve, reject) => {
      const img = new Image(), url = URL.createObjectURL(file);
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('unreadable')); };
      img.src = url;
    });
  }
  async function takeRef(file) {
    if (!file) return;
    refStat.textContent = 'Preparing the photo...';
    let out = file;
    try {
      const img = await loadImage(file);
      const s = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.round(img.naturalWidth * s);
      c.height = Math.round(img.naturalHeight * s);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.85));
      if (blob) out = new File([blob], 'reference.jpg', { type: 'image/jpeg' });
    } catch (e) { /* send the original */ }
    const dt = new DataTransfer();
    dt.items.add(out);
    refFile.files = dt.files;
    refPrev.src = URL.createObjectURL(out);
    refPrev.hidden = false;
    ['ref-current', 'ref-empty'].forEach(id => { if ($(id)) $(id).hidden = true; });
    refStat.textContent = 'New photo ready. It is kept when you save.';
  }
  if (refFile) {
    refFile.hidden = true;
    const touch = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
    if (!touch) $('ref-take').hidden = true;              // no camera to open on a laptop
    $('ref-take').addEventListener('click', () => refCam.click());
    $('ref-choose').addEventListener('click', () => refFile.click());
    refCam.addEventListener('change', () => takeRef(refCam.files[0]));
    refFile.addEventListener('change', () => takeRef(refFile.files[0]));   // (setting .files from takeRef fires no change)
  }

  // ---------- spot: 10 seconds of GPS, the best fixes kept ----------
  const spotBtn = $('spot-btn'), spotStat = $('spot-status');
  if (spotBtn) spotBtn.addEventListener('click', () => {
    if (!navigator.geolocation) { spotStat.textContent = 'this browser has no GPS'; return; }
    if (!window.isSecureContext) { spotStat.textContent = 'GPS needs a secure (https) connection'; return; }
    const fixes = [], endAt = Date.now() + 10000;
    spotBtn.disabled = true;
    let id = null, tick = null;
    const done = () => {
      navigator.geolocation.clearWatch(id);
      clearInterval(tick);
      spotBtn.disabled = false;
      if (fixes.length < 3) { spotStat.textContent = 'only ' + fixes.length + ' fixes; try again in open sky'; return; }
      const r = RallyGPS.summarize(fixes);
      $('spot-lat').value = r.lat.toFixed(7);
      $('spot-lon').value = r.lon.toFixed(7);
      $('spot-accuracy_m').value = r.acc.toFixed(1);
      $('spot-spread_m').value = r.spread.toFixed(1);
      $('spot-samples').value = r.n;
      spotStat.textContent = 'captured · ±' + r.acc.toFixed(0) + ' m (kept when you save)';
    };
    id = navigator.geolocation.watchPosition(p => {
      fixes.push({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy });
    }, err => {
      if (err.code === 1) { clearInterval(tick); navigator.geolocation.clearWatch(id); spotBtn.disabled = false;
        spotStat.textContent = 'location permission was denied'; }
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 });
    tick = setInterval(() => {
      const left = Math.max(0, Math.ceil((endAt - Date.now()) / 1000));
      spotStat.textContent = 'hold still... ' + left + ' s, ' + fixes.length + ' fixes';
      if (left === 0) done();
    }, 300);
  });
})();
