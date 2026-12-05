// Long lists on My routes & events (design 1.1.0): each list (a section with data-list) can be searched
// and filtered as you type, without asking the server. Past data-box rows, a list scrolls in its own
// box with its headings in view; "Show all on the page" turns the box off. On a phone (where a box
// scrolling inside the page fights the page for the swipe) a list shows data-phone rows, with Show more.
// The filters, and whether the box is off, are remembered for the account (events.save_list_filters);
// the search isn't.
(function () {
  'use strict';
  const phone = window.matchMedia('(max-width: 640px)');
  const saveForm = document.getElementById('lt-save');

  function setup(sec) {
    const table = sec.dataset.list, limit = +sec.dataset.box || 12, phoneStep = +sec.dataset.phone || 8;
    const rows = [...sec.querySelectorAll('tbody tr')];
    const box = sec.querySelector('.lt-box'), foot = sec.querySelector('[data-foot]'), none = sec.querySelector('[data-none]');
    if (!box || !rows.length) return;                      // an empty list: nothing to find
    const count = sec.querySelector('[data-count]'), search = sec.querySelector('[data-search]');
    const chips = [...sec.querySelectorAll('button[data-filter]')], selects = [...sec.querySelectorAll('select[data-filter]')];
    let allRows = sec.hasAttribute('data-all-rows'), shown = phoneStep, timer = null;

    function values() {
      const v = {};
      chips.filter(c => c.getAttribute('aria-pressed') === 'true').forEach(c => { v[c.dataset.filter] = c.dataset.value; });
      selects.forEach(s => { v[s.dataset.filter] = s.value; });
      return v;
    }
    function matches(row, v, skip) {
      const q = search ? search.value.trim().toLowerCase() : '';
      if (q && !q.split(/\s+/).every(w => row.dataset.text.includes(w))) return false;
      for (const [k, want] of Object.entries(v)) {
        if (k === skip || !want || want === 'all') continue;
        if ((row.dataset[k] || '') !== want) return false;
      }
      return true;
    }
    function apply() {
      const v = values();
      const vis = rows.filter(r => matches(r, v));
      rows.forEach(r => { r.hidden = !vis.includes(r); });
      // the chips' counts follow the search and the other filters
      sec.querySelectorAll('[data-n]').forEach(n => {
        const k = n.dataset.n;
        n.textContent = rows.filter(r => matches(r, v, 'when') && (k === 'all' || r.dataset.when === k)).length;
      });
      if (count) count.textContent = vis.length === rows.length ? rows.length : vis.length + ' of ' + rows.length;
      if (none) none.hidden = vis.length > 0;
      layout(vis);
      document.dispatchEvent(new CustomEvent('lists-filtered'));
    }
    function layout(vis) {
      box.classList.remove('boxed');
      box.style.maxHeight = '';
      foot.replaceChildren();
      rows.forEach(r => r.classList.remove('lt-more'));
      if (phone.matches) {                                   // a few rows, and Show more
        vis.slice(shown).forEach(r => r.classList.add('lt-more'));
        const rest = vis.length - Math.min(shown, vis.length);
        if (rest > 0) {
          const b = button('Show ' + Math.min(phoneStep, rest) + ' more', () => { shown += phoneStep; layout(vis); });
          foot.append(b, ' · ' + rest + ' not shown');
        }
        return;
      }
      if (vis.length <= limit) return;
      if (allRows) {
        foot.append(button('Scroll the list in a box', () => { allRows = false; layout(vis); save(); }));
        return;
      }
      const head = box.querySelector('thead');
      let h = head ? head.offsetHeight : 0;
      vis.slice(0, limit).forEach(r => { h += r.offsetHeight; });
      h += Math.round(vis[limit].offsetHeight / 2);          // half a row shows there's more
      box.classList.add('boxed');
      box.style.maxHeight = h + 'px';
      foot.append('Showing ' + limit + ' at a time: scroll the list for the other ' + (vis.length - limit) + '. ',
                  button('Show all on the page', () => { allRows = true; layout(vis); save(); }));
    }
    function button(text, onClick) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'link'; b.textContent = text;
      b.addEventListener('click', onClick);
      return b;
    }
    function save() {
      if (!saveForm) return;
      clearTimeout(timer);
      timer = setTimeout(() => {
        const fd = new FormData(saveForm);
        fd.set('table', table);
        Object.entries(values()).forEach(([k, v]) => fd.set(k, v));
        fd.set('all_rows', allRows ? '1' : '0');
        fetch(saveForm.action, { method: 'POST', body: fd, credentials: 'same-origin' }).catch(() => {});
      }, 400);
    }
    chips.forEach(c => c.addEventListener('click', () => {
      chips.filter(x => x.dataset.filter === c.dataset.filter).forEach(x => x.setAttribute('aria-pressed', x === c ? 'true' : 'false'));
      shown = phoneStep; apply(); save();
    }));
    selects.forEach(s => s.addEventListener('change', () => { shown = phoneStep; apply(); save(); }));
    if (search) search.addEventListener('input', () => { shown = phoneStep; apply(); });
    const clear = sec.querySelector('[data-clear]');
    if (clear) clear.addEventListener('click', () => {
      if (search) search.value = '';
      chips.forEach(x => x.setAttribute('aria-pressed', x.dataset.value === 'all' ? 'true' : 'false'));
      selects.forEach(s => { s.value = ''; });
      apply(); save();
    });
    phone.addEventListener('change', () => { shown = phoneStep; apply(); });
    window.addEventListener('resize', () => { if (!phone.matches) apply(); });
    apply();
  }
  document.querySelectorAll('section[data-list]').forEach(setup);
})();
