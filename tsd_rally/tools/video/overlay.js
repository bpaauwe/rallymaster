// Drawn over every page while filming: a pointer, click ripples, a highlight ring, a step caption and
// full-screen cards. Driven from Python through window.tut.
(() => {
  if (window.tut) return;
  const css = `
  #tut-cursor{position:fixed;left:0;top:0;width:30px;height:30px;z-index:2147483647;pointer-events:none;
    transform:translate(-3px,-2px);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  .tut-ripple{position:fixed;z-index:2147483646;pointer-events:none;width:16px;height:16px;margin:-8px 0 0 -8px;
    border-radius:50%;border:3px solid #e8642a;animation:tutr .6s ease-out forwards}
  @keyframes tutr{from{transform:scale(.4);opacity:1}to{transform:scale(3.2);opacity:0}}
  #tut-ring{position:fixed;z-index:2147483640;pointer-events:none;border:3px solid #e8642a;border-radius:10px;
    box-shadow:0 0 0 9999px rgba(10,30,55,.32),0 0 18px rgba(232,100,42,.7);opacity:0;
    transition:opacity .35s, left .45s, top .45s, width .45s, height .45s}
  #tut-cap{position:fixed;left:50%;bottom:26px;transform:translateX(-50%) translateY(20px);z-index:2147483645;
    pointer-events:none;background:#0d3557;color:#fff;font:600 21px/1.25 Inter,system-ui,sans-serif;
    padding:11px 22px 11px 16px;border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.3);opacity:0;
    transition:opacity .35s, transform .35s;display:flex;align-items:center;gap:12px;white-space:nowrap}
  #tut-cap.on{opacity:1;transform:translateX(-50%) translateY(0)}
  #tut-cap.top{bottom:auto;top:84px}
  #tut-cap .n{background:#e8642a;border-radius:8px;padding:2px 10px;font-weight:800}
  #tut-card{position:fixed;inset:0;z-index:2147483644;display:flex;align-items:center;justify-content:center;
    background:radial-gradient(ellipse at 30% 20%,#14466f 0%,#0b2a47 55%,#071d33 100%);opacity:0;pointer-events:none;transition:opacity .5s;font-family:Inter,system-ui,sans-serif}
  #tut-card.on{opacity:1}
  body.tut-carded #tut-cursor{opacity:0}
  #tut-cursor{transition:opacity .4s}
  #tut-card .box{width:1060px;color:#fff}
  #tut-card h1{color:#fff;font:italic 800 58px/1.1 Inter,system-ui,sans-serif;margin:0 0 10px}
  #tut-card h1 em{color:#ff7a3d;font-style:italic}
  #tut-card .sub{font-size:26px;color:#c9d8e8;margin:0 0 6px}
  #tut-card h2{color:#fff;font:800 40px/1.1 Inter,system-ui,sans-serif;margin:0 0 26px;display:flex;align-items:center;gap:14px}
  #tut-card h2 .b{font-size:24px;border-radius:10px;padding:4px 14px}
  #tut-card ol{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:16px}
  #tut-card li{display:flex;gap:18px;align-items:flex-start;font-size:25px;line-height:1.3;opacity:.18;
    transition:opacity .45s, transform .45s;transform:translateX(-14px)}
  #tut-card li.on{opacity:1;transform:none}
  #tut-card li .k{flex:0 0 40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;
    font-weight:800;font-size:21px}
  #tut-card li b{color:#fff}
  #tut-card li .ex{display:block;font-size:21px;color:#c9d8e8;margin-top:5px}
  #tut-card li .ex code{font:600 20px/1.3 "DejaVu Sans Mono",monospace;background:rgba(255,255,255,.1);
    border-radius:6px;padding:1px 8px;color:#fff}
  #tut-card li .ex code.bad{text-decoration:line-through;text-decoration-color:#ff6b6b;color:#ffc9c9}
  #tut-card .logo{height:64px;margin-bottom:26px}
  `;
  const st = document.createElement('style'); st.textContent = css;
  const svg = `<svg id="tut-cursor" viewBox="0 0 24 24"><path d="M3 2 L3 19 L7.6 14.9 L10.6 21.6 L13.6 20.3 L10.7 13.7 L17 13.4 Z"
     fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>`;
  const S = window.sessionStorage;
  let pos = {x: +(S.getItem('tut-x') || 640), y: +(S.getItem('tut-y') || 360)};
  let cur, ring, cap, card;
  function mount() {
    if (document.getElementById('tut-cursor')) return;
    document.head.appendChild(st);
    const w = document.createElement('div'); w.innerHTML = svg;
    cur = w.firstChild; document.body.appendChild(cur);
    ring = document.createElement('div'); ring.id = 'tut-ring'; document.body.appendChild(ring);
    cap = document.createElement('div'); cap.id = 'tut-cap'; document.body.appendChild(cap);
    card = document.createElement('div'); card.id = 'tut-card'; document.body.appendChild(card);
    place();
    if (S.getItem('tut-card')) { card.innerHTML = S.getItem('tut-card'); card.classList.add('on'); document.body.classList.add('tut-carded');
      card.style.transition = 'none'; requestAnimationFrame(() => card.style.transition = ''); }
    if (S.getItem('tut-cap')) { cap.innerHTML = S.getItem('tut-cap'); cap.style.transition = 'none'; cap.classList.add('on');
      requestAnimationFrame(() => cap.style.transition = ''); }
  }
  function place() { cur.style.left = pos.x + 'px'; cur.style.top = pos.y + 'px';
    S.setItem('tut-x', pos.x); S.setItem('tut-y', pos.y); }
  const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  window.tut = {
    mount,
    move(x, y, ms) {
      return new Promise(res => {
        const a = {...pos}, t0 = performance.now();
        // a gentle arc, like a hand
        const dx = x - a.x, dy = y - a.y, bow = Math.min(60, Math.hypot(dx, dy) * .12);
        const step = now => {
          const t = Math.min(1, (now - t0) / ms), e = ease(t), s = Math.sin(Math.PI * e) * bow;
          const len = Math.hypot(dx, dy) || 1;
          pos = {x: a.x + dx * e - dy / len * s, y: a.y + dy * e + dx / len * s}; place();
          t < 1 ? requestAnimationFrame(step) : res();
        };
        requestAnimationFrame(step);
      });
    },
    ripple() { const r = document.createElement('div'); r.className = 'tut-ripple';
      r.style.left = pos.x + 'px'; r.style.top = pos.y + 'px'; document.body.appendChild(r);
      setTimeout(() => r.remove(), 700); },
    ring(sel, pad = 8) {
      const els = typeof sel === 'string' ? [...document.querySelectorAll(sel)] : sel;
      if (!els.length) return false;
      let l = 1e9, t = 1e9, r = -1e9, b = -1e9;
      for (const e of els) { const q = e.getBoundingClientRect(); l = Math.min(l, q.left); t = Math.min(t, q.top);
        r = Math.max(r, q.right); b = Math.max(b, q.bottom); }
      Object.assign(ring.style, {left: (l - pad) + 'px', top: (t - pad) + 'px', width: (r - l + 2 * pad) + 'px',
        height: (b - t + 2 * pad) + 'px', opacity: 1});
      return true;
    },
    ringBox(l, t, w, h) { Object.assign(ring.style, {left: l + 'px', top: t + 'px', width: w + 'px', height: h + 'px', opacity: 1}); },
    unring() { ring.style.opacity = 0; },
    caption(n, text) {
      if (!text) { cap.classList.remove('on'); S.removeItem('tut-cap'); return; }
      const html = (n ? `<span class="n">${n}</span>` : '') + text;
      if (cap.classList.contains('on') && cap.innerHTML !== html) {
        cap.classList.remove('on'); setTimeout(() => { cap.innerHTML = html; cap.classList.add('on'); }, 300);
      } else { cap.innerHTML = html; cap.classList.add('on'); }
      S.setItem('tut-cap', html);
    },
    capTop(on) { cap.classList.toggle('top', !!on); },
    card(html) {
      if (!html) { card.classList.remove('on'); document.body.classList.remove('tut-carded'); S.removeItem('tut-card'); return; }
      card.innerHTML = html; card.classList.add('on'); document.body.classList.add('tut-carded'); S.setItem('tut-card', html);
    },
    lightItem(i) { const li = card.querySelectorAll('li'); if (li[i]) li[i].classList.add('on');
      S.setItem('tut-card', card.innerHTML); },
    scrollTo(y, ms) {
      return new Promise(res => {
        const a = window.scrollY, t0 = performance.now();
        const step = now => { const t = Math.min(1, (now - t0) / ms); window.scrollTo(0, a + (y - a) * ease(t));
          t < 1 ? requestAnimationFrame(step) : res(); };
        requestAnimationFrame(step);
      });
    },
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();
