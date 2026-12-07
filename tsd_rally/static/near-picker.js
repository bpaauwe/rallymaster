// The Near field's instruction picker (templates/_stop_near.html, and the Questions editor): pick the
// instruction a stop comes after. A line with no label of its own gets the stop's key as its label when
// the version is saved, which the note under the list says.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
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

})();
