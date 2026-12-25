// Check-in on a phone (templates/checkin.html, checkin.py). Works without signal:
//  - the cars as last seen are kept in localStorage (per event), so a reload offline shows them;
//  - each change (check in, undo, paid, class) is applied here at once and queued in localStorage,
//    then sent in order whenever there's signal (on load, when the phone comes back online, and every
//    20 s with the others' check-ins fetched too);
//  - the service worker (/checkin/sw.js) keeps the page itself and this script.
(function () {
  const root = document.getElementById('ci');
  if (!root) return;
  const eid = root.dataset.event, csrf = root.dataset.csrf;
  const KEY = 'checkin-' + eid, QKEY = 'checkin-queue-' + eid;
  const classes = JSON.parse(root.dataset.classes || '[]');
  const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } };
  const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: memory only */ } };
  let cars = JSON.parse(root.dataset.cars || '[]');
  let queue = load(QKEY, []);
  const saved = load(KEY, null);
  if (!navigator.onLine && saved && saved.cars) cars = saved.cars;       // opened offline: the last we knew
  let show = 'todo', open = null;
  const list = document.getElementById('ci-list'), tpl = document.getElementById('ci-row');
  const search = document.getElementById('ci-search');

  function applyLocal(c, a) {
    if (a.action === 'in') c.in = true;
    if (a.action === 'out') c.in = false;
    if (a.action === 'paid') { c.paid = true; c.due = 0; c.due_text = '$0'; }
    if (a.action === 'unpaid') { c.paid = false; c.due = c.amount; c.due_text = '$' + (c.amount / 100).toFixed(c.amount % 100 ? 2 : 0); }
    if (a.action === 'class') { c.class_id = a.value; const k = classes.find(x => x.id === a.value); c.class = k ? k.name : ''; }
  }
  function withQueue(list0) {                       // the server's cars, with what's still waiting here on top
    const byId = Object.fromEntries(list0.map(c => [c.id, Object.assign({}, c)]));
    queue.forEach(a => { if (byId[a.id]) applyLocal(byId[a.id], a); });
    return list0.map(c => byId[c.id]);
  }
  const needs = c => c.unsigned.length > 0 || c.due > 0;

  function render() {
    const q = search.value.trim().toLowerCase();
    const shown = cars.filter(c => {
      if (show === 'todo' && c.in) return false;
      if (show === 'in' && !c.in) return false;
      if (show === 'needs' && !needs(c)) return false;
      if (!q) return true;
      return String(c.car) === q || (c.driver + ' ' + c.others.join(' ')).toLowerCase().includes(q);
    });
    list.replaceChildren(...shown.map(row));
    if (!shown.length) {
      const p = document.createElement('p'); p.className = 'muted'; p.style.margin = '0';
      p.textContent = q ? 'No car matches.' : show === 'todo' ? 'Every car is in.' : 'None here.';
      list.append(p);
    }
    const n = cars.filter(c => c.in).length;
    document.getElementById('ci-count').textContent = `${n} of ${cars.length} cars in`;
    const net = document.getElementById('ci-net');
    net.textContent = !navigator.onLine ? (queue.length ? `Offline · ${queue.length} to send` : 'Offline')
      : queue.length ? `Sending ${queue.length}…` : 'Up to date';
    net.className = 'badge ' + (!navigator.onLine || queue.length ? 'warn' : 'ok');
    document.querySelectorAll('[data-show]').forEach(b => b.classList.toggle('primary', b.dataset.show === show));
  }

  function el(tag, text, cls) { const x = document.createElement(tag); if (text) x.textContent = text; if (cls) x.className = cls; return x; }
  function button(label, cls, fn) { const b = el('button', label, cls); b.type = 'button'; b.addEventListener('click', ev => { ev.stopPropagation(); fn(); }); return b; }

  function row(c) {
    const n = tpl.content.firstElementChild.cloneNode(true);
    const f = k => n.querySelector(`[data-f="${k}"]`);
    f('car').textContent = c.car || '–';
    f('driver').textContent = c.driver;
    f('class').textContent = c.class;
    f('others').textContent = c.others.join(', ');
    const st = f('state');
    st.textContent = c.in ? 'In' : needs(c) ? 'Needs something' : 'Ready';
    st.className = 'badge ' + (c.in ? 'ok' : needs(c) ? 'warn' : '');
    if (c.in) n.classList.add('ci-in');
    const more = n.querySelector('.ci-more');
    more.hidden = open !== c.id;
    n.addEventListener('click', () => { open = open === c.id ? null : c.id; render(); });
    if (!more.hidden) {
      const d = f('detail');
      [c.car_text, c.phone && ('Phone ' + c.phone), c.emergency && ('Emergency: ' + c.emergency), c.meals && ('Meals: ' + c.meals),
       root.dataset.live === '1' && c.code && ('Team code: ' + c.code)].filter(Boolean).forEach(t => d.append(el('div', t)));
      const nd = f('needs');
      if (c.due > 0) nd.append(el('div', `Pays ${c.due_text} at check-in`, 'warn-text'));
      else if (c.amount > 0) nd.append(el('div', 'Paid', 'ok-text'));
      c.unsigned.forEach(u => nd.append(el('div', `${u.name}: ${u.minor ? 'minor release' : 'release'} not signed`, 'warn-text')));
      const bs = f('buttons');
      if (c.unsigned.length) {
        const a = el('a', 'Sign on this phone', 'btn small'); a.href = c.sign;
        a.addEventListener('click', ev => { if (!navigator.onLine) { ev.preventDefault(); alertLine(bs, 'Signing needs signal.'); } ev.stopPropagation(); });
        bs.append(a);
      }
      if (c.due > 0) bs.append(button(`Paid ${c.due_text}`, 'small', () => change(c, 'paid')));
      if (classes.length) {
        const sel = el('select'); sel.setAttribute('aria-label', 'Class');
        classes.forEach(k => { const o = el('option', k.name); o.value = k.id; o.selected = k.id === c.class_id; sel.append(o); });
        sel.addEventListener('click', ev => ev.stopPropagation());
        sel.addEventListener('change', () => change(c, 'class', +sel.value));
        bs.append(sel);
      }
      bs.append(c.in ? button('Undo check-in', 'small', () => change(c, 'out'))
                     : button('Check in', 'small cta', () => change(c, 'in')));
    }
    return n;
  }
  function alertLine(where, text) { const s = el('span', text, 'small warn-text'); where.append(s); setTimeout(() => s.remove(), 3000); }

  function change(c, action, value) {
    const a = { id: c.id, action, value, at: Date.now() };
    queue.push(a); save(QKEY, queue);
    applyLocal(c, a);
    if (action === 'in') open = null;
    save(KEY, { cars });
    render();
    flush();
  }

  let sending = false;
  async function flush() {
    if (sending || !navigator.onLine) return;
    sending = true;
    try {
      while (queue.length) {
        const a = queue[0];
        let r;
        try {
          r = await fetch(root.dataset.act, { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(a) });
        } catch (e) { break; }                          // no signal after all: try again later
        if (r.status >= 500) break;
        queue.shift(); save(QKEY, queue);             // done, or refused (a car cancelled since): drop it
        if (r.ok) {
          const j = await r.json().catch(() => null);
          if (j && j.car) { const i = cars.findIndex(c => c.id === j.car.id); if (i >= 0) cars[i] = withQueue([j.car])[0]; }
        }
      }
    } finally { sending = false; save(KEY, { cars }); render(); }
  }
  async function refresh() {
    if (!navigator.onLine) { render(); return; }
    await flush();
    try {
      const r = await fetch(root.dataset.data, { credentials: 'same-origin', cache: 'no-store' });
      if (r.ok) { const j = await r.json(); cars = withQueue(j.cars); save(KEY, { cars }); }
    } catch (e) { /* offline: keep what we have */ }
    render();
  }

  document.querySelectorAll('[data-show]').forEach(b => b.addEventListener('click', () => { show = b.dataset.show; render(); }));
  search.addEventListener('input', render);
  window.addEventListener('online', refresh);
  window.addEventListener('offline', render);
  setInterval(refresh, 20000);
  cars = withQueue(cars);
  render();
  refresh();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/checkin/sw.js', { scope: '/checkin/' }).catch(() => {});
})();
