// A course marker rally team's phone (run.py's /team/markers, markers_play.py): when the car passes
// a marker, show it full screen for a few seconds (its name, as the sign would show it, and its
// message), then the list. Markers come from the replies to fixes (track.js), and from asking every
// 30 s, which also catches one an organizer awarded by hand. Which this phone has shown is kept in
// localStorage, so a new phone isn't shown every marker again.
(function () {
  'use strict';
  const cfg = document.getElementById('play-config');
  if (!cfg || !cfg.dataset.foundUrl) return;
  const URL_ = cfg.dataset.foundUrl, KEY = 'markers-seen-' + cfg.dataset.team, onHome = !!document.getElementById('markers-found');
  let seen = null, queue = [], showing = false, changed = false;
  try { const v = localStorage.getItem(KEY); if (v) seen = new Set(JSON.parse(v)); } catch (e) { /* ignore */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...seen])); } catch (e) { /* ignore */ } };

  function next() {
    if (showing) return;
    const m = queue.shift();
    if (!m) { if (changed && onHome) location.reload(); return; }
    showing = true;
    const box = document.createElement('div');
    box.className = 'dealt'; box.setAttribute('role', 'alertdialog'); box.setAttribute('aria-label', 'Marker found');
    const eb = document.createElement('div'); eb.className = 'eyebrow'; eb.textContent = 'Marker found';
    const sign = document.createElement('div'); sign.className = 'sign big'; sign.style.marginTop = '16px'; sign.textContent = m.title;
    const msg = document.createElement('p'); msg.className = 'cname'; msg.textContent = m.message || '';
    const pts = document.createElement('p'); pts.className = 'muted';
    if (m.points !== null && m.points !== undefined) pts.textContent = (m.points > 0 ? '+' : '') + m.points + ' point' + (Math.abs(m.points) === 1 ? '' : 's');
    const b = document.createElement('button'); b.className = 'primary big'; b.style.marginTop = '20px'; b.style.maxWidth = '22rem';
    b.textContent = 'Back to the markers';
    box.append(eb, sign, msg, pts, b);
    document.body.append(box);
    if (navigator.vibrate) navigator.vibrate(120);
    const close = () => { if (!box.isConnected) return; box.remove(); showing = false; next(); };
    b.addEventListener('click', close);
    setTimeout(close, 8000);
  }
  function take(list) {
    list = list.filter(m => m.kind === 'marker');
    if (seen === null) { seen = new Set(list.map(m => m.id)); save(); return; }   // a new phone: no fanfare for old ones
    list.slice().reverse().filter(m => !seen.has(m.id)).forEach(m => { seen.add(m.id); queue.push(m); changed = true; });
    save();
    next();
  }
  async function ask() {
    try {
      const r = await fetch(URL_, { credentials: 'same-origin', cache: 'no-store' });
      if (r.ok) { const j = await r.json(); take(j.found || []); }
    } catch (e) { /* no signal */ }
  }
  document.addEventListener('run-fixes-sent', e => {
    const d = (e.detail && e.detail.dealt) || [];
    if (d.length) take(d);
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) ask(); });
  setInterval(ask, 30000);
  ask();
})();
