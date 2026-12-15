// My account: upload or remove the profile picture (avatar.py), and show it here and in the menu.
(function () {
  const box = document.querySelector('[data-avatar-form]');
  if (!box) return;
  const status = box.querySelector('[data-status]'), file = box.querySelector('[data-file]'),
        remove = box.querySelector('[data-remove]'), label = file.closest('label');
  function show(url) {
    if (!url) { location.reload(); return; }        // back to the initials, which the page draws
    document.querySelectorAll('[data-preview] .av, [data-my-avatar]').forEach(el => {
      const img = document.createElement('img'); img.src = url; img.alt = '';
      if (el.matches('[data-my-avatar]')) { img.setAttribute('data-my-avatar', ''); el.replaceWith(img); }
      else el.replaceChildren(img);
    });
    remove.hidden = !url;
    label.firstChild.textContent = url ? 'Change picture' : 'Choose a picture';
  }
  async function send(fd) {
    fd.append('csrf_token', box.dataset.csrf);
    status.textContent = 'Saving…';
    try {
      const res = await fetch(box.dataset.url, { method: 'POST', body: fd, headers: { 'X-CSRF-Token': box.dataset.csrf }, credentials: 'same-origin' });
      const j = await res.json();
      if (!j.ok) { status.textContent = j.error || "That didn't work."; return; }
      status.textContent = j.url ? 'Saved.' : 'Removed.';
      show(j.url);
    } catch (e) { status.textContent = 'No connection: try again.'; }
  }
  file.addEventListener('change', () => {
    if (!file.files[0]) return;
    const fd = new FormData(); fd.append('file', file.files[0]); send(fd); file.value = '';
  });
  remove.addEventListener('click', () => { const fd = new FormData(); fd.append('action', 'remove'); send(fd); });
})();
