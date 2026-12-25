// The registration form (templates/reg_form.html): add and remove adults and children, show the children
// only when someone under 18 is coming, and keep to the most people a car. Without this script the form
// still works with one adult and one child row.
(function () {
  const form = document.getElementById('reg-form');
  if (!form) return;
  const max = parseInt(document.currentScript.dataset.max, 10) || 4;
  const kids = form.querySelector('[data-children]');
  const minors = form.querySelectorAll('input[name="minors"]');

  function people() {
    let n = 1;                                            // the driver
    form.querySelectorAll('[data-rows="adult"] .reg-person').forEach(r => {
      if (r.querySelector('input[name="adult_name"]').value.trim()) n += 1;
    });
    if (!kids || kids.hidden) return n;
    form.querySelectorAll('[data-rows="child"] .reg-person').forEach(r => {
      if (r.querySelector('input[name="child_name"]').value.trim()) n += 1;
    });
    return n;
  }
  // The estimate (#reg-price): the entry, extra adults, children and the meals chosen. Codes and member
  // prices are the server's to take off.
  const price = document.getElementById('reg-price');
  const money = c => '$' + (c / 100).toFixed(c % 100 ? 2 : 0).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  function estimate() {
    if (!price) return;
    const d = price.dataset;
    let total = 0, adults = 1, kids = 0;
    form.querySelectorAll('[data-rows="adult"] .reg-person').forEach(r => {
      if (r.querySelector('input[name="adult_name"]').value.trim()) adults += 1;
    });
    const kidsOn = kids_shown();
    if (kidsOn) form.querySelectorAll('[data-rows="child"] .reg-person').forEach(r => {
      if (r.querySelector('input[name="child_name"]').value.trim()) kids += 1;
    });
    if (d.entry !== undefined) {
      total += +d.entry + Math.max(adults - (+d.included || 0), 0) * (+d.extra || 0) + kids * (+d.child || 0);
    }
    form.querySelectorAll('select[data-meal]').forEach(sel => {
      if (!kidsOn && sel.closest('[data-children]')) return;
      const o = sel.options[sel.selectedIndex];
      total += o ? +(o.dataset.price || 0) : 0;
    });
    const out = price.querySelector('[data-total]');
    if (out) out.textContent = money(total);
  }
  function kids_shown() { return !!kids && !kids.hidden; }
  function rows(kind) { return form.querySelectorAll(`[data-rows="${kind}"] .reg-person`).length; }
  function refresh() {
    const room = people() < max;
    form.querySelectorAll('[data-add]').forEach(b => {
      b.hidden = false;
      b.disabled = !room;
      b.title = room ? '' : `At most ${max} people a car`;
    });
    if (kids) {
      const yes = form.querySelector('input[name="minors"][value="yes"]');
      kids.hidden = !(yes && yes.checked);
    }
    estimate();
  }
  form.addEventListener('click', ev => {
    const add = ev.target.closest('[data-add]');
    if (add) {
      const kind = add.dataset.add;
      const node = document.getElementById('tpl-' + kind).content.firstElementChild.cloneNode(true);
      form.querySelector(`[data-rows="${kind}"]`).append(node);
      node.querySelector('input').focus();
      refresh();
      return;
    }
    const rm = ev.target.closest('[data-remove]');
    if (rm) {
      const row = rm.closest('.reg-person');
      const kind = row.parentElement.dataset.rows;
      if (rows(kind) > 1) row.remove();
      else {
        row.querySelectorAll('input').forEach(i => { i.value = ''; });
        row.querySelectorAll('select').forEach(sel => { sel.selectedIndex = 0; });
      }
      refresh();
    }
  });
  form.addEventListener('input', refresh);
  form.addEventListener('change', refresh);
  minors.forEach(r => r.addEventListener('change', refresh));
  refresh();
})();
