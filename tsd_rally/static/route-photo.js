// A route's photo control (_route_photo.html): Choose / Change photo uploads at once (after the rights box
// is ticked), Remove photo clears it; every picture of the route on the page follows.
(function () {
  document.querySelectorAll('.rp').forEach(function (box) {
    var file = box.querySelector('input[type=file]'), rights = box.querySelector('.rp-rights input');
    var choose = box.querySelector('.rp-choose'), remove = box.querySelector('.rp-remove'), status = box.querySelector('.rp-status');
    function show(r) {
      document.querySelectorAll('img[data-route-photo]').forEach(function (img) {
        img.src = (img.dataset.routePhoto === 'large' ? r.large : r.small) || img.dataset.placeholder;
      });
      choose.textContent = r.large ? 'Change photo' : 'Choose photo';
      remove.hidden = !r.large;
    }
    function send(fd, busy) {
      fd.append('csrf_token', box.dataset.csrf);
      status.textContent = busy;
      choose.disabled = remove.disabled = true;
      return fetch(box.dataset.url, { method: 'POST', body: fd, headers: { 'X-CSRF-Token': box.dataset.csrf } })
        .then(function (resp) { return resp.json().catch(function () { return { error: 'The photo could not be saved (' + resp.status + ').' }; }); })
        .then(function (r) {
          if (r.error) { status.textContent = r.error; return; }
          show(r);
          status.textContent = r.large ? 'Photo saved.' : 'Photo removed: the course shows a stand-in picture.';
        })
        .catch(function () { status.textContent = 'No connection: the photo was not saved. Try again.'; })
        .finally(function () { choose.disabled = remove.disabled = false; file.value = ''; });
    }
    choose.addEventListener('click', function () {
      if (!rights.checked) { status.textContent = 'Tick the box first: you took the photo or have permission to use it.'; rights.focus(); return; }
      file.click();
    });
    file.addEventListener('change', function () {
      if (!file.files.length) return;
      var fd = new FormData(); fd.append('photo', file.files[0]); fd.append('rights', '1');
      send(fd, 'Uploading…');
    });
    remove.addEventListener('click', function () {
      var fd = new FormData(); fd.append('action', 'remove');
      send(fd, 'Removing…');
    });
  });
})();
