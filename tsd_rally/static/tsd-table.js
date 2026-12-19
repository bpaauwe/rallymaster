/* The TSD table editor (templates/route_table.html, library.table_view). Rows come from the route
   text (course.table_rows) and go back as JSON; the server writes the text (course.table_text). */
(function () {
  var table = document.getElementById('tt');
  if (!table) return;
  var body = table.querySelector('tbody');
  var locked = table.dataset.locked === '1';
  var rows = JSON.parse(document.getElementById('tt-data').textContent);
  var LABEL = {line: '', out: 'Out', cp: 'CP', note: 'Note', section: 'Section', header: 'Header',
               comment: 'Comment', raw: 'As typed'};
  var ADD = [['line', 'Instruction'], ['cp', 'Checkpoint'], ['out', 'Out point'], ['note', 'Note'], ['section', 'Section']];
  var course = function (r) { return r.type === 'line' || r.type === 'out'; };

  function blank(type) {
    if (type === 'section') return {type: type, raw: 'TRANSIT'};
    if (type === 'note') return {type: type, text: ''};
    if (type === 'cp') return {type: type, mileage: '', text: 'Checkpoint', general: 'CP'};
    return {type: type, mileage: '', text: ''};
  }

  function input(r, key, cls, ro, ph) {
    var i = document.createElement('input');
    i.type = 'text'; i.value = r[key] || ''; i.className = cls || '';
    if (ph) i.placeholder = ph;
    if (ro) i.readOnly = true;
    i.addEventListener('input', function () { r[key] = i.value; });
    var td = document.createElement('td'); td.appendChild(i); return td;
  }

  function span(n, el) { var td = document.createElement('td'); td.colSpan = n; td.appendChild(el); return td; }

  function button(text, title, fn, off) {
    var b = document.createElement('button');
    b.type = 'button'; b.textContent = text; b.title = title; b.className = 'small';
    b.setAttribute('aria-label', title); b.disabled = !!off; b.addEventListener('click', fn); return b;
  }

  function draw(focusAt) {
    body.innerHTML = '';
    rows.forEach(function (r, i) {
      var tr = document.createElement('tr'); tr.className = 't-' + r.type;
      var k = document.createElement('td'); k.className = 'kind'; k.textContent = LABEL[r.type] || ''; tr.appendChild(k);
      var fixed = locked && course(r);
      if (r.type === 'line' || r.type === 'out' || r.type === 'cp') {
        var m = input(r, 'mileage', '', fixed, '0.00');
        var box = document.createElement('div'); box.className = 'mile';
        box.appendChild(m.firstChild);
        var at = button('@', 'Mileage on the rally master sheet only', function () {
          r.hide = !r.hide; at.setAttribute('aria-pressed', r.hide ? 'true' : 'false');
        }, fixed);
        at.className = 'at'; at.setAttribute('aria-pressed', r.hide ? 'true' : 'false');
        box.appendChild(at); m.appendChild(box);
        tr.appendChild(m);
        tr.appendChild(input(r, 'text', '', fixed, r.type === 'cp' ? 'Checkpoint' : 'Instruction'));
        tr.appendChild(input(r, 'speed', 'sm', false, ''));
        tr.appendChild(r.type === 'out' ? input(r, 'outtime', 'sm', false, 'CZT +5') : input(r, 'pause', 'sm', false, ''));
        tr.appendChild(input(r, 'suffix', 'sm', false, ''));
        tr.appendChild(input(r, 'general', '', false, r.type === 'cp' ? 'CP 1' : ''));
        tr.appendChild(input(r, 'message', '', false, ''));
        tr.appendChild(input(r, 'position', '', fixed && r.type !== 'cp', ''));
      } else if (r.type === 'note') {
        tr.appendChild(span(1, document.createTextNode('')));
        var n = input(r, 'text', '', false, 'A note, with no number or mileage'); n.colSpan = 4; tr.appendChild(n);
        var g = input(r, 'general', '', false, ''); g.colSpan = 3; tr.appendChild(g);
      } else {
        var w = input(r, 'raw', '', false, r.type === 'section' ? 'RALLY, TRANSIT: Lunch stop, ODOMETER CHECK' : '');
        w.colSpan = 8; tr.appendChild(w);
      }
      var a = document.createElement('td'); a.className = 'acts';
      var add = document.createElement('select'); add.setAttribute('aria-label', 'Add a row below');
      var o0 = document.createElement('option'); o0.textContent = '+ below'; o0.value = ''; add.appendChild(o0);
      ADD.forEach(function (t) {
        if (locked && (t[0] === 'line' || t[0] === 'out')) return;
        var o = document.createElement('option'); o.value = t[0]; o.textContent = t[1]; add.appendChild(o);
      });
      add.addEventListener('change', function () {
        if (!add.value) return;
        rows.splice(i + 1, 0, blank(add.value)); draw(i + 1);
      });
      a.appendChild(add);
      a.appendChild(button('↑', 'Move up', function () { var t = rows[i - 1]; rows[i - 1] = r; rows[i] = t; draw(i - 1); },
                           i === 0 || fixed || (locked && course(rows[i - 1]))));
      a.appendChild(button('↓', 'Move down', function () { var t = rows[i + 1]; rows[i + 1] = r; rows[i] = t; draw(i + 1); },
                           i === rows.length - 1 || fixed || (locked && course(rows[i + 1]))));
      a.appendChild(button('✕', 'Delete this row', function () { rows.splice(i, 1); draw(Math.min(i, rows.length - 1)); }, fixed));
      tr.appendChild(a);
      body.appendChild(tr);
    });
    if (focusAt != null && body.children[focusAt]) {
      var f = body.children[focusAt].querySelector('input[type=text]:not([readonly])');
      if (f) f.focus();
    }
  }

  document.querySelectorAll('[data-add-end]').forEach(function (b) {
    if (locked && b.dataset.addEnd === 'line') { b.hidden = true; return; }
    b.addEventListener('click', function () { rows.push(blank(b.dataset.addEnd)); draw(rows.length - 1); });
  });
  document.getElementById('tt-form').addEventListener('submit', function () {
    document.getElementById('tt-rows').value = JSON.stringify(rows);
  });
  draw();
})();
