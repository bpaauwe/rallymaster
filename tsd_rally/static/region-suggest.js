// Suggest regions from a route's positions (Route details in the editor; library.suggest_regions):
// each suggestion is a button that ticks it in the region picker beside it.
(function () {
  const box = document.querySelector('[data-suggest-url]');
  if (!box) return;
  const picker = box.closest('.rg-field').querySelector('[data-region-picker]');
  const out = box.querySelector('[data-sugs]'), btn = box.querySelector('[data-suggest]');
  const chosen = () => [...picker.querySelectorAll('[data-inputs] input')].map(i => i.value);
  btn.addEventListener('click', async () => {
    btn.disabled = true; out.textContent = 'Looking at the course…';
    try {
      const q = new URLSearchParams(chosen().map(v => ['have', v]));
      const res = await fetch(box.dataset.suggestUrl + '?' + q, { credentials: 'same-origin' });
      const j = await res.json();
      out.replaceChildren();
      if (!j.ok) { out.textContent = j.error || 'No suggestions.'; return; }
      if (!j.suggestions.length) { out.textContent = j.note || 'Nothing to add: the regions ticked already cover the course.'; return; }
      j.suggestions.forEach(s => {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'rg-sug';
        b.textContent = '+ ' + s.name; b.title = s.path.join(' › ') + ' · ' + Math.round(s.share * 100) + '% of the course';
        b.addEventListener('click', () => { picker.dispatchEvent(new CustomEvent('rgp:add', { detail: s.id })); b.remove(); });
        out.append(b);
      });
    } catch (e) { out.textContent = "Suggestions need a connection."; }
    finally { btn.disabled = false; }
  });
})();
