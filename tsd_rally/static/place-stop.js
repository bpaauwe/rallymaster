// The Places editor (trail.py): the points and radius steppers, how the place is found (a check
// question goes with We've found it, so it's hidden for Automatic), and its two photos (the clue's
// and the one shown when it's found), each made smaller on the phone before upload.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);

  function stepper(attr, input, lo, hi, dflt) {
    if (!input) return;
    document.querySelectorAll('[' + attr + ']').forEach(b => b.addEventListener('click', () => {
      const v = parseInt(input.value, 10);
      input.value = Math.max(lo, Math.min(hi, (isNaN(v) ? dflt : v) + parseInt(b.getAttribute(attr), 10)));
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }));
  }
  const rad = $('radius_ft');
  stepper('data-pstep', $('points'), 1, 100, 10);
  if (rad) stepper('data-rstep', rad, parseInt(rad.min, 10), parseInt(rad.max, 10), 60);

  // how it's found
  const check = $('check-fld');
  function found() {
    const v = (document.querySelector('input[name=found]:checked') || {}).value || 'button';
    document.querySelectorAll('[data-found-hint]').forEach(h => { h.hidden = h.dataset.foundHint !== v; });
    if (check) check.hidden = v === 'auto';
  }
  document.querySelectorAll('input[name=found]').forEach(r => r.addEventListener('change', found));
  found();

  // photos: shrunk to 1600 px on the longer side, as photo spots are
  const MAX_SIDE = 1600, touch = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
  function loadImage(file) {
    return new Promise((resolve, reject) => {
      const img = new Image(), url = URL.createObjectURL(file);
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('unreadable')); };
      img.src = url;
    });
  }
  document.querySelectorAll('[data-photo-pick]').forEach(box => {
    const q = s => box.querySelector(s);
    const file = q('[data-file]'), cam = q('[data-camera]'), prev = q('[data-preview]'), stat = q('[data-status]');
    async function take(f) {
      if (!f) return;
      stat.textContent = 'Preparing the photo...';
      let out = f;
      try {
        const img = await loadImage(f);
        const s = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
        const c = document.createElement('canvas');
        c.width = Math.round(img.naturalWidth * s);
        c.height = Math.round(img.naturalHeight * s);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.85));
        if (blob) out = new File([blob], box.dataset.photoPick + '.jpg', { type: 'image/jpeg' });
      } catch (e) { /* send the original */ }
      const dt = new DataTransfer();
      dt.items.add(out);
      file.files = dt.files;
      prev.src = URL.createObjectURL(out);
      prev.hidden = false;
      ['[data-current]', '[data-empty]'].forEach(s => { const el = q(s); if (el) el.hidden = true; });
      stat.textContent = 'New photo ready. It is kept when you save.';
    }
    file.hidden = true;
    q('[data-choose]').hidden = false;
    q('[data-take]').hidden = !touch;                      // no camera to open on a laptop
    q('[data-take]').addEventListener('click', () => cam.click());
    q('[data-choose]').addEventListener('click', () => file.click());
    cam.addEventListener('change', () => take(cam.files[0]));
    file.addEventListener('change', () => take(file.files[0]));
  });
})();
