// Logo pickers on the route, event and club pages: <span data-logo-picker> holding a file input,
// a hidden input (the logo as a small PNG/JPEG data URL, as the sheets take it) and a [data-name]
// span. The image is shrunk in the browser like the editor's logo control.
(function () {
  function encode(img, maxDim, type) {
    const s = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(img.naturalWidth * s));
    c.height = Math.max(1, Math.round(img.naturalHeight * s));
    const g = c.getContext('2d');
    if (type === 'image/jpeg') { g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); }
    g.drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL(type, 0.88);
  }
  document.querySelectorAll('[data-logo-picker]').forEach(box => {
    const file = box.querySelector('input[type=file]'), field = box.querySelector('input[type=hidden]'),
          name = box.querySelector('[data-name]');
    if (!file) return;                  // a locked event shows its logo with no picker
    file.addEventListener('change', () => {
      const f = file.files[0];
      file.value = '';
      if (!f) return;
      const img = new Image();
      img.onload = () => {
        let url = '';
        for (const dim of [600, 400, 250]) {
          url = encode(img, dim, f.type === 'image/jpeg' ? 'image/jpeg' : 'image/png');
          if (url.length < 400000) break;
        }
        if (url.length >= 400000) url = encode(img, 400, 'image/jpeg');
        field.value = url;
        if (name) name.textContent = f.name;
        box.dispatchEvent(new CustomEvent('logo-chosen', { bubbles: true }));
        URL.revokeObjectURL(img.src);
      };
      img.onerror = () => { if (name) name.textContent = 'Could not read ' + f.name; };
      img.src = URL.createObjectURL(f);
    });
  });
})();
