// A poker run team's phone (run.py's /team/hand, poker_deal.py): when a card is dealt, show it full
// screen for a few seconds, then the hand. Cards come from the replies to fixes (track.js) and I'm
// here (run.js), and from asking every 20 s, which also catches cards a helper dealt at a staffed stop
// or a QR code. Which cards this phone has shown is kept in localStorage.
(function () {
  'use strict';
  const cfg = document.getElementById('play-config');
  if (!cfg || !cfg.dataset.handUrl) return;
  const URL_ = cfg.dataset.handUrl, KEY = 'poker-seen-' + cfg.dataset.team, onHome = !!document.getElementById('poker-hand');
  const SUIT = { H: '♥', D: '♦', S: '♠', C: '♣' };
  let seen = null, queue = [], showing = false, changed = false;
  try { const v = localStorage.getItem(KEY); if (v) seen = new Set(JSON.parse(v)); } catch (e) { /* ignore */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...seen])); } catch (e) { /* ignore */ } };

  function cardEl(card) {
    const el = document.createElement('span');
    el.className = 'pc big';
    if (card === 'back') { el.classList.add('back'); el.setAttribute('aria-label', 'A card, face down'); return el; }
    const s = card.slice(-1), r = card.slice(0, -1);
    if (s === 'H' || s === 'D') el.classList.add('red');
    const tl = document.createElement('span'); tl.className = 'tl'; tl.append(r, document.createElement('br'), SUIT[s]);
    const mid = document.createElement('span'); mid.className = 'mid'; mid.textContent = SUIT[s];
    el.append(tl, mid);
    return el;
  }

  function next() {
    if (showing) return;
    const c = queue.shift();
    if (!c) { if (changed && onHome) location.reload(); return; }
    showing = true;
    const box = document.createElement('div');
    box.className = 'dealt'; box.setAttribute('role', 'alertdialog'); box.setAttribute('aria-label', 'Card dealt');
    const eb = document.createElement('div'); eb.className = 'eyebrow'; eb.textContent = 'Card dealt';
    const h = document.createElement('h2'); h.textContent = c.title;
    const n = document.createElement('p'); n.className = 'cname'; n.textContent = c.name ? c.name.charAt(0).toUpperCase() + c.name.slice(1) : 'Face down until the results';
    const b = document.createElement('button'); b.className = 'primary big'; b.style.marginTop = '20px'; b.style.maxWidth = '22rem';
    b.textContent = 'Back to the hand';
    box.append(eb, h, cardEl(c.card), n, b);
    document.body.append(box);
    if (navigator.vibrate) navigator.vibrate(120);
    const close = () => { if (!box.isConnected) return; box.remove(); showing = false; next(); };
    b.addEventListener('click', close);
    setTimeout(close, 7000);
  }

  function take(cards, first) {
    if (seen === null) { seen = new Set(cards.map(c => c.id)); save(); return; }   // a new phone: no fanfare for old cards
    cards.filter(c => !seen.has(c.id)).forEach(c => { seen.add(c.id); queue.push(c); changed = true; });
    save();
    next();
  }

  async function ask() {
    try {
      const r = await fetch(URL_, { credentials: 'same-origin', cache: 'no-store' });
      if (r.ok) { const j = await r.json(); take(j.cards || []); }
    } catch (e) { /* no signal */ }
  }
  ['run-fixes-sent', 'run-mark-sent'].forEach(ev => document.addEventListener(ev, e => {
    const d = (e.detail && e.detail.dealt) || [];
    if (d.length) take(d);
  }));
  document.addEventListener('visibilitychange', () => { if (!document.hidden) ask(); });
  setInterval(ask, 20000);
  ask();
})();
