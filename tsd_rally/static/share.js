/* Share menus (templates/_share_menu.html): Copy link, the device's share sheet, or the share page.
   A private route's link is fetched when the menu opens, so Copy and Share run straight from the
   click (browsers only allow both inside a user's click). */
(function () {
  function linkFor(menu) {
    if (menu.dataset.url) return Promise.resolve(menu.dataset.url);
    if (!menu._pending) {
      var body = new URLSearchParams({ csrf_token: menu.dataset.csrf });
      menu._pending = fetch(menu.dataset.linkUrl, { method: 'POST', body: body, credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(function (j) { menu.dataset.url = j.url; return j.url; })
        .catch(function (e) { menu._pending = null; throw e; });
    }
    return menu._pending;
  }

  function place(menu) {
    var panel = menu.querySelector('div'), r = menu.querySelector('summary').getBoundingClientRect();
    panel.style.position = 'fixed';
    panel.style.right = Math.max(8, window.innerWidth - r.right) + 'px';
    var below = window.innerHeight - r.bottom;
    if (below < 220 && r.top > below) { panel.style.top = ''; panel.style.bottom = (window.innerHeight - r.top + 6) + 'px'; }
    else { panel.style.bottom = ''; panel.style.top = (r.bottom + 6) + 'px'; }
    panel.style.marginTop = '0';
    panel.style.left = '';
    if (panel.getBoundingClientRect().left < 8) { panel.style.right = 'auto'; panel.style.left = '8px'; }
  }

  function flash(btn, text) {
    var old = btn.dataset.label || btn.innerHTML;
    btn.dataset.label = old;
    btn.textContent = text;
    setTimeout(function () { btn.innerHTML = old; }, 1800);
  }

  function closeAll(except) {
    document.querySelectorAll('details[data-share][open]').forEach(function (d) { if (d !== except) d.open = false; });
  }

  document.querySelectorAll('details[data-share]').forEach(function (menu) {
    if (navigator.share) menu.querySelector('[data-share-native]').hidden = false;
    menu.addEventListener('toggle', function () {
      if (!menu.open) return;
      closeAll(menu);
      place(menu);
      linkFor(menu).catch(function () {});
    });
  });

  document.addEventListener('click', function (ev) {
    var copy = ev.target.closest('[data-share-copy]'), native = ev.target.closest('[data-share-native]');
    if (!copy && !native) {
      if (!ev.target.closest('details[data-share]')) closeAll(null);
      return;
    }
    var menu = ev.target.closest('details[data-share]');
    if (copy) {
      var done = function () { flash(copy, 'Link copied'); setTimeout(function () { menu.open = false; }, 900); };
      var fail = function () { flash(copy, 'Could not copy. Use the share page.'); };
      if (menu.dataset.url) {
        navigator.clipboard.writeText(menu.dataset.url).then(done, fail);
      } else if (window.ClipboardItem && navigator.clipboard.write) {
        // keeps the click's permission while the link is still being fetched (Safari)
        var blob = linkFor(menu).then(function (u) { return new Blob([u], { type: 'text/plain' }); });
        navigator.clipboard.write([new ClipboardItem({ 'text/plain': blob })]).then(done, fail);
      } else {
        linkFor(menu).then(function (u) { return navigator.clipboard.writeText(u); }).then(done, fail);
      }
    } else {
      linkFor(menu).then(function (u) {
        return navigator.share({ title: menu.dataset.title, url: u });
      }).then(function () { menu.open = false; }, function (e) {
        if (e && e.name !== 'AbortError') flash(native, 'Could not share. Use Copy link.');
      });
    }
  });

  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') closeAll(null); });
  window.addEventListener('scroll', function () { closeAll(null); }, { passive: true });
  window.addEventListener('resize', function () { closeAll(null); });
})();
