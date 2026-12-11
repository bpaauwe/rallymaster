// The top bar (_nav.html): the menu button, shown where the menu doesn't fit across the bar, and the
// member's account button (their initials), which opens a small menu.
(function () {
  var bar = document.querySelector('.sn-bar');
  if (!bar) return;
  function toggler(btn, box, cls, label) {
    if (!btn || !box) return null;
    function set(open) {
      box.classList.toggle(cls, open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (label) btn.setAttribute('aria-label', open ? label[1] : label[0]);
    }
    btn.addEventListener('click', function (e) { e.stopPropagation(); set(!box.classList.contains(cls)); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && box.classList.contains(cls)) { set(false); btn.focus(); }
    });
    document.addEventListener('click', function (e) {
      if (box.classList.contains(cls) && !box.contains(e.target)) set(false);
    });
    return set;
  }
  toggler(bar.querySelector('.sn-toggle'), bar, 'sn-is-open', ['Menu', 'Close the menu']);
  toggler(bar.querySelector('.sn-avatar'), bar.querySelector('.sn-acct'), 'sn-acct-open');
})();
