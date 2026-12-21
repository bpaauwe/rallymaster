// The region picker (_region_picker.html, regions.py): continent > country > region > subregion. On a
// wide screen the levels sit side by side as columns; on a phone one level at a time, with Back.
// Choosing a row's name opens what's inside it; its box ticks it. A ticked region takes in everything
// inside it, so ticking one clears the ticks inside it and above it (the more specific choice wins).
// The choices are hidden inputs named "region". Other scripts add one with
// el.dispatchEvent(new CustomEvent('rgp:add', {detail: id})).
(function () {
  const LEVELS = ['Continent', 'Country', 'Region', 'Subregion'];
  document.querySelectorAll('[data-region-picker]').forEach(function (el) {
    const tree = JSON.parse(el.querySelector('[data-tree]').textContent || '[]');
    const btn = el.querySelector('.rgp-open'), panel = el.querySelector('.rgp-panel');
    const cols = el.querySelector('[data-cols]'), chips = el.querySelector('[data-chips]');
    const inputs = el.querySelector('[data-inputs]'), sum = el.querySelector('[data-summary]');
    const form = el.dataset.form || '';
    const byId = {}, parent = {};
    (function index(items, up) { items.forEach(n => { byId[n.id] = n; parent[n.id] = up; index(n.kids, n.id); }); })(tree, null);
    let chosen = [...inputs.querySelectorAll('input')].map(i => +i.value).filter(i => byId[i]);
    let open = [];                                     // the ids opened, one per level

    const ups = id => { const out = []; for (let p = parent[id]; p != null; p = parent[p]) out.push(p); return out; };
    const inside = id => { const out = []; (function w(n) { n.kids.forEach(k => { out.push(k.id); w(k); }); })(byId[id]); return out; };
    const narrow = () => matchMedia('(max-width: 640px)').matches;

    function startPath() {
      if (chosen.length) return ups(chosen[0]).reverse();
      const p = [];                                    // a single continent (and country) opens by itself
      let items = tree;
      while (items.length === 1 && items[0].kids.length && p.length < 1) { p.push(items[0].id); items = items[0].kids; }
      return p;
    }

    function write() {
      inputs.replaceChildren(...chosen.map(id => {
        const i = document.createElement('input'); i.type = 'hidden'; i.name = 'region'; i.value = id;
        if (form) i.setAttribute('form', form);
        return i;
      }));
      const names = chosen.map(id => byId[id].name);
      sum.textContent = !names.length ? el.dataset.empty : names.length > 2 ? names.slice(0, 2).join(', ') + ' +' + (names.length - 2) : names.join(', ');
      el.classList.toggle('has', names.length > 0);
      chips.replaceChildren(...chosen.map(id => {
        const c = document.createElement('button'); c.type = 'button'; c.className = 'rgp-chip';
        c.textContent = byId[id].name; c.title = 'Remove ' + byId[id].name;
        const x = document.createElement('span'); x.setAttribute('aria-hidden', 'true'); x.textContent = '×'; c.append(x);
        c.addEventListener('click', () => { toggle(id, false); });
        return c;
      }));
      if (!chosen.length) { const s = document.createElement('span'); s.className = 'tiny muted'; s.textContent = 'Nothing ticked: ' + el.dataset.empty.toLowerCase(); chips.append(s); }
    }

    function toggle(id, on) {
      if (on) {
        const drop = new Set([...ups(id), ...inside(id)]);
        chosen = chosen.filter(c => !drop.has(c) && c !== id).concat([id]);
        const order = {}; let k = 0;
        (function w(items) { items.forEach(n => { order[n.id] = k++; w(n.kids); }); })(tree);
        chosen.sort((a, b) => order[a] - order[b]);
      } else chosen = chosen.filter(c => c !== id);
      write(); render();
    }

    function column(items, depth) {
      const col = document.createElement('div'); col.className = 'rgp-col';
      const h = document.createElement('div'); h.className = 'rgp-h';
      if (narrow() && depth > 0) {
        const back = document.createElement('button'); back.type = 'button'; back.className = 'rgp-back';
        back.textContent = '‹ ' + byId[open[depth - 1]].name;
        back.addEventListener('click', () => { open = open.slice(0, depth - 1); render(); });
        h.append(back);
      } else h.textContent = LEVELS[depth] || 'More';
      col.append(h);
      const list = document.createElement('ul'); list.className = 'rgp-list';
      const picked = new Set(chosen), under = new Set(chosen.flatMap(ups));
      items.forEach(n => {
        const li = document.createElement('li'); li.className = 'rgp-item';
        if (n.n === 0) { li.classList.add('empty'); li.title = 'No courses here yet'; }
        if (open[depth] === n.id) li.classList.add('open');
        const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = picked.has(n.id);
        cb.setAttribute('aria-label', 'Tick ' + n.name);
        cb.addEventListener('change', () => toggle(n.id, cb.checked));
        const name = document.createElement('button'); name.type = 'button'; name.className = 'rgp-name';
        name.textContent = n.name;
        if (under.has(n.id)) { const dot = document.createElement('span'); dot.className = 'rgp-dot'; dot.title = 'Something inside is ticked'; name.append(dot); }
        if (n.kids.length) {
          const ch = document.createElement('span'); ch.className = 'rgp-more'; ch.setAttribute('aria-hidden', 'true'); ch.textContent = '›'; name.append(ch);
          name.setAttribute('aria-label', n.name + ': show what’s inside');
          name.addEventListener('click', () => { open = open.slice(0, depth).concat([n.id]); render(); });
        } else name.addEventListener('click', () => toggle(n.id, !picked.has(n.id)));
        li.append(cb, name); list.append(li);
      });
      col.append(list);
      return col;
    }

    function render() {
      const levels = [tree];
      open.forEach(id => { if (byId[id] && byId[id].kids.length) levels.push(byId[id].kids); });
      const all = levels.map((items, d) => column(items, d));
      cols.replaceChildren(...(narrow() ? all.slice(-1) : all));
      cols.dataset.n = all.length;
    }

    function show(on) {
      panel.hidden = !on; btn.setAttribute('aria-expanded', on ? 'true' : 'false');
      el.classList.toggle('is-open', on);
      if (on) { open = startPath(); render(); fit(); }
    }
    function fit() {                  // keep the panel inside the window (it opens from wherever the button is)
      panel.style.transform = '';
      if (narrow()) return;
      const r = panel.getBoundingClientRect(), room = document.documentElement.clientWidth - 12;
      const dx = r.right > room ? room - r.right : r.left < 12 ? 12 - r.left : 0;
      if (dx) panel.style.transform = 'translateX(' + Math.round(dx) + 'px)';
    }
    btn.addEventListener('click', () => show(panel.hidden));
    el.querySelector('[data-clear]').addEventListener('click', () => { chosen = []; write(); render(); });
    el.querySelector('[data-done]').addEventListener('click', () => {
      show(false);
      if (el.hasAttribute('data-submit')) { const f = el.closest('form'); if (f) f.requestSubmit ? f.requestSubmit() : f.submit(); }
      else btn.focus();
    });
    // outside the picker closes it (by the click's path: a button inside may be redrawn away by then)
    document.addEventListener('click', e => { if (!panel.hidden && !e.composedPath().includes(el)) show(false); });
    el.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) { show(false); btn.focus(); } });
    el.addEventListener('rgp:add', e => { if (byId[e.detail]) toggle(+e.detail, true); });
    write();
  });
})();
