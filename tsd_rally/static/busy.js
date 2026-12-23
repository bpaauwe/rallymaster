// A veil with a spinner while a slow step runs: a form submitted by a button (or a form) with
// data-busy="What's happening" shows it until the next page arrives. data-busy-more adds a second line.
(function () {
  function hide() { document.querySelectorAll('.busy-veil').forEach(v => v.remove()); }
  function show(msg, more) {
    hide();
    const veil = document.createElement('div');
    veil.className = 'busy-veil';
    veil.setAttribute('role', 'status');
    veil.setAttribute('aria-live', 'polite');
    const box = document.createElement('div'); box.className = 'busy-box';
    const spin = document.createElement('div'); spin.className = 'busy-spin';
    const words = document.createElement('div');
    const b = document.createElement('b'); b.textContent = msg; words.append(b);
    if (more) { const s = document.createElement('span'); s.className = 'small muted'; s.textContent = more; words.append(s); }
    box.append(spin, words); veil.append(box);
    document.body.append(veil);
  }
  document.addEventListener('submit', e => {
    const by = e.submitter && e.submitter.dataset.busy ? e.submitter : (e.target.dataset && e.target.dataset.busy ? e.target : null);
    if (!by) return;
    // after the page's own submit handlers, which may stop the submit
    setTimeout(() => { if (!e.defaultPrevented) show(by.dataset.busy, by.dataset.busyMore); }, 0);
  });
  window.addEventListener('pageshow', hide);      // back to this page: no veil left over
  window.carBusy = { show, hide };
})();
