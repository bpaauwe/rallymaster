// The print form (_print_options.html). The Sheet choice shows its note, and Map turns off the options
// that are only for sheets and the Download PDF button (a map is saved as a PDF from the print dialog).
// On the Print page (data-direct) Print Route goes straight to the browser's print dialog: the sheet or
// map loads in a hidden frame and prints itself (autoprint). Phones and tablets, whose browsers don't all
// print a frame, get it in a new tab instead, which opens the print dialog the same way.
(function () {
  document.querySelectorAll('[data-print-form]').forEach(function (form) {
    var sheetUrl = form.getAttribute('action'), mapUrl = form.dataset.mapUrl,
        pdf = form.querySelector('[data-pdf]'), pdfUrl = pdf ? pdf.getAttribute('formaction') : '',
        go = form.querySelector('[data-print]'),
        label = go && go.querySelector('span'), idle = label ? label.textContent : '',
        note = form.querySelector('.pr-map-note');

    function picked() { return form.querySelector('input[name=mode]:checked'); }
    function mode() { var c = picked(); return c ? c.value : ''; }
    // A sheet of a paper photo, Q&A or poker rally (paper.py) has its own addresses (data-url, data-pdf-url)
    function own() { var c = picked(); return c && c.dataset.url ? c : null; }

    function update() {
      var m = mode(), isMap = m === 'map', other = isMap || !!own();
      form.querySelectorAll('[data-about]').forEach(function (p) { p.hidden = p.dataset.about !== m; });
      form.querySelectorAll('[data-sheet-only] input, [data-sheet-only] select').forEach(function (el) { el.disabled = other; });
      form.querySelectorAll('[data-sheet-only]').forEach(function (el) { el.classList.toggle('pr-off', other); });
      form.querySelectorAll('[data-only]').forEach(function (el) {
        var on = el.dataset.only === m; el.hidden = !on;
        el.querySelectorAll('input').forEach(function (i) { i.disabled = !on; });
      });
      if (pdf) { pdf.hidden = isMap; pdf.setAttribute('formaction', own() ? own().dataset.pdfUrl : pdfUrl); }
      if (note) note.hidden = !other;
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
      form.setAttribute('action', mode() === 'map' ? mapUrl : own() ? own().dataset.url : sheetUrl);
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
