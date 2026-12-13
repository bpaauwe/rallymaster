// The print form (_print_options.html). The Sheet choice shows its note, and Map turns off the options
// that are only for sheets and the Download PDF button (a map is saved as a PDF from the print dialog).
// On the Print page (data-direct) Print Route goes straight to the browser's print dialog: the sheet or
// map loads in a hidden frame and prints itself (autoprint). Phones and tablets, whose browsers don't all
// print a frame, get it in a new tab instead, which opens the print dialog the same way.
(function () {
  document.querySelectorAll('[data-print-form]').forEach(function (form) {
    var sheetUrl = form.getAttribute('action'), mapUrl = form.dataset.mapUrl,
        pdf = form.querySelector('[data-pdf]'), go = form.querySelector('[data-print]'),
        label = go && go.querySelector('span'), idle = label ? label.textContent : '',
        note = form.querySelector('.pr-map-note');

    function mode() { var c = form.querySelector('input[name=mode]:checked'); return c ? c.value : ''; }

    function update() {
      var m = mode(), isMap = m === 'map';
      form.querySelectorAll('[data-about]').forEach(function (p) { p.hidden = p.dataset.about !== m; });
      form.querySelectorAll('[data-sheet-only] input, [data-sheet-only] select').forEach(function (el) { el.disabled = isMap; });
      form.querySelectorAll('[data-sheet-only]').forEach(function (el) { el.classList.toggle('pr-off', isMap); });
      if (pdf) pdf.hidden = isMap;
      if (note) note.hidden = !isMap;
    }
    form.addEventListener('change', function (e) { if (e.target.name === 'mode') update(); });
    update();

    function frame() {
      var f = document.querySelector('iframe[name=pr-frame]');
      if (!f) {
        f = document.createElement('iframe');
        f.name = 'pr-frame'; f.className = 'pr-frame'; f.title = 'Printing'; f.setAttribute('aria-hidden', 'true'); f.tabIndex = -1;
        document.body.appendChild(f);
      }
      return f;
    }

    form.addEventListener('submit', function (e) {
      var by = e.submitter;
      if (by && by.hasAttribute('data-pdf')) return;              // Download PDF: its own address and target
      form.setAttribute('action', mode() === 'map' ? mapUrl : sheetUrl);
      if (!form.hasAttribute('data-direct')) return;              // Preview: a new tab (the form's target)
      if (matchMedia('(pointer: coarse)').matches) { form.target = '_blank'; return; }
      form.target = 'pr-frame';
      var f = frame();
      if (label) { label.textContent = 'Opening print…'; go.disabled = true; }
      var done = function () { if (label) { label.textContent = idle; go.disabled = false; } };
      f.onload = function () { setTimeout(done, 1200); };
      setTimeout(done, 15000);                                    // in case the frame never answers
    });
  });
})();
