// The card stop form (poker.py, card_stops.html): the hint for each way of getting the card, the
// radius stepper (redraws the ring on the map, photo-spot.js), and what a staffed or hidden stop changes.
(function () {
  'use strict';
  const form = document.getElementById('card-form');
  if (!form) return;
  const $ = id => document.getElementById(id);
  const hint = $('how-hint'), hints = JSON.parse(hint.dataset.hints || '{}');
  const shown = form.querySelector('input[name=shown]'), rad = $('radius_ft');
  const how = () => (form.querySelector('input[name=how]:checked') || {}).value || 'auto';

  function update() {
    const h = how();
    hint.textContent = hints[h] || '';
    const staffed = h === 'staff';
    $('radius-fld').hidden = staffed;
    $('staff-note').hidden = !staffed;
    $('shown-warn').hidden = !(h === 'mark' && !shown.checked);
  }
  form.querySelectorAll('input[name=how]').forEach(r => r.addEventListener('change', update));
  shown.addEventListener('change', update);
  update();

  form.querySelectorAll('[data-rstep]').forEach(b => b.addEventListener('click', () => {
    const lo = parseInt(rad.min, 10), hi = parseInt(rad.max, 10);
    rad.value = Math.max(lo, Math.min(hi, (parseInt(rad.value, 10) || 150) + parseInt(b.dataset.rstep, 10)));
    rad.dispatchEvent(new Event('input'));
  }));
})();
