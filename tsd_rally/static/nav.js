// The top bar's menu button (_nav.html), shown where the menu doesn't fit across the bar.
(function () {
  var btn = document.querySelector('.sn-toggle'), bar = document.querySelector('.sn-bar');
  if (!btn || !bar) return;
  function set(open) {
    bar.classList.toggle('sn-is-open', open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    btn.setAttribute('aria-label', open ? 'Close the menu' : 'Menu');
  }
  btn.addEventListener('click', function () { set(!bar.classList.contains('sn-is-open')); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && bar.classList.contains('sn-is-open')) { set(false); btn.focus(); }
  });
  document.addEventListener('click', function (e) {
    if (bar.classList.contains('sn-is-open') && !bar.contains(e.target)) set(false);
  });
})();
