// The live board (board.py): counts, a map of the stops and teams, and the check-in feed, refreshed
// every few seconds from board.json. Everything here is drawn from that data, so a refresh redraws it.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const cfg = $('board-config').dataset;
  let data = JSON.parse($('board-data').textContent);
  let fetchedAt = Date.now(), failed = false, map = null, layer = null, fitted = false;

  const el = (tag, props, ...kids) => {
    const n = document.createElement(tag);
    Object.entries(props || {}).forEach(([k, v]) => {
      if (k === 'class') n.className = v; else if (k === 'text') n.textContent = v; else n.setAttribute(k, v);
    });
    kids.flat().forEach(k => n.append(k));
    return n;
  };
  const clock = iso => iso ? new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '';
  const word = data.stop_word;

  // a team outside the event area (its last positions), shown with its other flags
  const outFor = t => t.outside_min ? t.outside_min + ' min' : 'just now';
  const outFlag = t => t.outside ? el('span', { class: 'stale out', text: 'outside the area \u00b7 ' + outFor(t) }) : '';

  // ---------- counts ----------
  function tiles() {
    const c = data.counts, box = $('tiles');
    const tile = (label, value, extra, warn) => el('div', { class: 'tile' + (warn ? ' warn' : '') },
      el('span', { text: label }), el('strong', {}, String(value), extra ? el('small', { text: ' ' + extra }) : ''));
    const qa = data.kind === 'hunt', poker = data.kind === 'poker';
    const out = data.area ? tile('Outside the area', c.outside, '', c.outside > 0) : null;
    const put = (...kids) => box.replaceChildren(...kids.filter(Boolean), ...(out ? [out] : []));
    if (data.kind === 'trail') {
      put(tile('Teams', c.teams), tile('Started', c.started, 'of ' + c.teams),
        tile('Finished', c.finished), tile('Asked the way to the finish', c.lost, '', c.lost > 0),
        tile('On one clue ' + 30 + '+ min', c.stuck, '', c.stuck > 0));
      return;
    }
    if (data.kind === 'tsd') {
      put(tile('Cars', c.teams), tile('Phones joined', c.joined, 'of ' + c.teams),
        tile('Checkpoint passes', c.reached), tile('Flagged', c.flagged, '', c.flagged > 0),
        tile('No position ' + data.no_fix_min + '+ min', c.stale, '', c.stale > 0));
      return;
    }
    if (data.kind === 'markers') {
      put(tile('Teams', c.teams), tile('Phones joined', c.joined, 'of ' + c.teams),
        tile('Markers found', c.reached), tile('Off course', c.off, '', false),
        tile('No position ' + data.no_fix_min + '+ min', c.stale, '', c.stale > 0));
      return;
    }
    put(...[
      tile('Teams', c.teams),
      tile('Phones joined', c.joined, 'of ' + c.teams),
      tile(qa ? 'Answers in' : poker ? 'Cards dealt' : word[0].toUpperCase() + word.slice(1) + 's marked', c.reached, c.possible ? 'of ' + c.possible : ''),
      qa ? tile('To grade', c.pending, '', c.pending > 0) : null,
      tile('Finished', c.finished, poker ? '' : 'all ' + word + 's'),
      poker ? tile('Missed stops to decide', c.flagged, '', c.flagged > 0) : null,
      tile(poker ? 'No position ' + data.no_fix_min + '+ min' : 'Not seen ' + data.stale_min + '+ min', c.stale, '', c.stale > 0)].filter(Boolean));
  }

  // ---------- feed ----------
  function post(url, fields, ask) {
    if (ask && !confirm(ask)) return;
    const f = $('action-form');
    f.action = url;
    Object.entries(fields).forEach(([k, v]) => { f.elements[k].value = v; });
    f.submit();
  }
  const linkBtn = (text, fn) => { const b = el('button', { type: 'button', text }); b.addEventListener('click', fn); return b; };

  function feedItem(f) {
    const acts = el('span', { class: 'acts' });
    let what;
    if (f.type === 'answer') {
      const mark = { right: el('span', { style: 'color:var(--ok);font-weight:600', text: ' \u2713' }),
                     wrong: el('span', { style: 'color:var(--danger-ink);font-weight:600', text: ' \u2717' }),
                     pending: el('span', { class: 'badge warn', style: 'margin-left:6px', text: 'To grade' }),
                     replaced: el('span', { class: 'muted', text: ' (replaced by a later answer)' }) }[f.verdict] || '';
      what = el('span', {}, el('strong', { text: f.team }), f.test ? el('span', { class: 'badge warn', style: 'margin-left:6px', text: 'Test' }) : '',
        ' ' + f.stop + ': ', f.plain ? el('em', { text: f.text }) : el('span', { text: '\u201c' + f.text + '\u201d' }), mark,
        el('span', { class: 'muted', text: f.sent_late ? ' · sent ' + clock(f.sent_late) : '' }));
      if (f.grade_url && f.verdict !== 'replaced') {
        const b = linkBtn(f.verdict === 'pending' ? 'Grade' : 'Change', () => openGrade(f.grade_url, f.stop));
        if (f.verdict === 'pending') b.className = 'grade';
        acts.append(b);
      }
      return el('li', { class: f.type + (f.verdict === 'pending' ? ' to-grade' : f.verdict === 'replaced' ? ' replaced' : '') },
                el('span', { class: 't', text: clock(f.time) }), what, acts);
    } else if (f.type === 'signup') {
      what = el('span', {}, el('strong', { text: f.team }), ' signed up');
      if (data.can_edit) {
        acts.append(linkBtn('Rename', () => openRename(f.team_id)), linkBtn('Merge', () => openMerge(f.team_id)),
          linkBtn('Remove', () => post(cfg.teamUrl, { action: 'remove', team_id: f.team_id },
            'Remove ' + f.team + '? Its code stops working and its check-ins are deleted.')));
      }
    } else {
      const how = f.source === 'staff'
        ? 'by hand' + (f.by ? ' (' + f.by + ')' : '') + (f.note ? ': ' + f.note : '')
        : 'mark' + (f.accuracy ? ' ±' + f.accuracy : '');
      what = el('span', {}, el('strong', { text: f.team }), f.test ? el('span', { class: 'badge warn', style: 'margin-left:6px', text: 'Test' }) : '', ' at ' + f.stop + ' ',
        el('span', { class: 'muted', text: f.stop_name !== f.stop ? f.stop_name + ' · ' : '' }),
        el('span', { class: 'muted', text: how + (f.source === 'staff' && /^0 /.test(f.distance) ? ' · at the ' + word
          : f.distance ? ' · ' + f.distance + ' off' : '') +
          (f.sent_late ? ' · sent ' + clock(f.sent_late) : '') }));
      if (f.can_remove) {
        acts.append(linkBtn('Remove', () => post(cfg.removeUrl.replace('/0/remove', '/' + f.id + '/remove'), {},
          'Remove this check-in by hand?')));
      }
    }
    return el('li', { class: f.type }, el('span', { class: 't', text: clock(f.time) }), what, acts);
  }

  function toGrade() {
    const box = $('to-grade');
    if (!box) return;
    const items = (data.to_grade || []).filter(q => q.url);
    if (!items.length) { box.replaceChildren(); return; }
    box.replaceChildren(el('div', { class: 'to-grade-row' }, el('strong', { text: 'To grade:' }),
      ...items.map(q => {
        const b = el('button', { type: 'button', title: q.text, text: q.key + ' \u00b7 ' + q.pending });
        b.addEventListener('click', () => openGrade(q.url, q.key));
        return b;
      })));
  }

  // ---------- grading in a pop-up (Q&A rallies) ----------
  let gradeUrl = null;
  async function loadGrade() {
    const body = $('grade-body');
    try {
      const r = await fetch(gradeUrl, { credentials: 'same-origin' });
      if (!r.ok) throw new Error(r.status);
      body.innerHTML = await r.text();               // our own server's markup for this question
    } catch (e) {
      body.replaceChildren(el('p', { class: 'muted', text: "Couldn't load this question. Check the connection and try again." }));
      return;
    }
    body.querySelectorAll('form[data-rule-form]').forEach(f => f.addEventListener('submit', async ev => {
      ev.preventDefault();
      const fd = new FormData(f);
      if (ev.submitter && ev.submitter.name) fd.set(ev.submitter.name, ev.submitter.value);
      f.querySelectorAll('button').forEach(b => { b.disabled = true; });
      try {
        const r = await fetch(f.action, { method: 'POST', body: fd, credentials: 'same-origin', headers: { Accept: 'application/json' } });
        if (!r.ok) throw new Error(r.status);
      } catch (e) { alert("That wasn't saved. Check the connection and try again."); }
      loadGrade();
    }));
  }
  function openGrade(url, key) {
    const d = $('grade-dialog');
    if (!d) return;
    gradeUrl = url;
    $('grade-title').textContent = 'Grade ' + key;
    const link = $('grade-page-link');
    if (link && data.grading_url) link.href = data.grading_url + '?q=' + encodeURIComponent(key);
    $('grade-body').replaceChildren(el('p', { class: 'muted', text: 'Loading\u2026' }));
    d.showModal();
    loadGrade();
  }
  const gd = $('grade-dialog');
  if (gd) gd.addEventListener('close', () => { gradeUrl = null; refresh(); });

  // ---------- Q&A rallies: one row per team, opened to show its answers ----------
  const openTeams = new Set();
  function teamList() {
    const n = data.questions;
    const rows = data.teams.map(t => {
      const open = openTeams.has(t.id);
      const arrow = el('button', { type: 'button', class: 'expander', 'aria-expanded': String(open),
                                   'aria-label': (open ? 'Hide' : 'Show') + ' answers from ' + t.label });
      const head = el('div', { class: 'team-head' }, arrow,
        el('strong', { class: 'who', text: t.label }),
        t.test ? el('span', { class: 'badge warn', text: 'Test' }) : '',
        t.source === 'self' ? el('span', { class: 'badge plain', text: 'self sign-up' }) : '',
        el('span', { class: 'count', title: 'answers received of ' + n, text: t.reached + '/' + n }),
        t.pending ? el('span', { class: 'badge warn', text: t.pending + ' to grade' }) : '',
        t.stale ? el('span', { class: 'stale', text: 'not seen ' + t.idle_min + ' min' }) : '', outFlag(t),
        el('span', { class: 'pts', text: t.points + ' pt' + (t.points === 1 ? '' : 's') }));
      const toggle = () => { if (openTeams.has(t.id)) openTeams.delete(t.id); else openTeams.add(t.id); feed(); };
      arrow.addEventListener('click', toggle);
      head.querySelector('.who').addEventListener('click', toggle);
      const li = el('li', { class: 'team-row' + (t.pending ? ' to-grade' : '') }, head);
      if (open) {
        const body = el('div', { class: 'team-answers' });
        if (!t.answers.length) body.append(el('p', { class: 'muted', text: 'No answers yet.' }));
        t.answers.forEach(a => {
          const mark = { right: el('span', { class: 'v right', text: '\u2713' }), wrong: el('span', { class: 'v wrong', text: '\u2717' }),
                         pending: el('span', { class: 'badge warn', text: 'To grade' }) }[a.verdict] || '';
          const act = a.grade_url ? linkBtn(a.verdict === 'pending' ? 'Grade' : 'Change', () => openGrade(a.grade_url, a.key)) : '';
          if (act && a.verdict === 'pending') act.className = 'grade';
          body.append(el('div', { class: 'ans' + (a.verdict === 'pending' ? ' to-grade' : '') },
            el('span', { class: 'k', text: a.key }),
            el('span', { class: 'q' }, el('span', { class: 'muted', text: a.question }), el('br'),
              a.plain ? el('em', { text: a.text }) : el('span', { text: '\u201c' + a.text + '\u201d' }), ' ', mark),
            el('span', { class: 't', text: clock(a.time) }), el('span', { class: 'acts' }, act)));
        });
        if (data.can_edit && t.test && data.event.status === 'open' && t.answers.length) {
          body.append(el('div', { class: 'acts', style: 'padding:8px 0 0' },
            linkBtn('Clear test answers', () => post(cfg.teamUrl, { action: 'clear_tests', team_id: t.id },
              'Clear ' + t.label + '\'s test answers, so it can run again?'))));
        }
        if (data.can_edit && t.source === 'self') {
          body.append(el('div', { class: 'acts', style: 'padding:8px 0 0' },
            linkBtn('Rename', () => openRename(t.id)), linkBtn('Merge', () => openMerge(t.id)),
            linkBtn('Remove', () => post(cfg.teamUrl, { action: 'remove', team_id: t.id },
              'Remove ' + t.label + '? Its code stops working and its answers are deleted.'))));
        }
        li.append(body);
      }
      return li;
    });
    return rows.length ? rows : [el('li', { class: 'empty', text: 'No teams yet.' })];
  }

  // ---------- poker runs: one row per team, with its cards and best hand ----------
  function chip(c) { return el('span', { class: 'card-chip' + (c.red ? ' red' : ''), title: c.stop + ' · ' + c.source, text: c.short }); }
  function pokerList() {
    const rows = data.teams.map(t => {
      const flags = el('span', { class: 'flags' }, outFlag(t),
        t.stale ? el('span', { class: 'stale', text: (t.last_fix ? 'no position for ' : 'no positions yet · ') + t.idle_min + ' min' }) : '',
        t.missed_flag ? el('span', { class: 'badge warn', text: 'Missed ' + t.missed + ' stop' + (t.missed === 1 ? '' : 's') }) : '',
        t.finished && !t.missed_flag ? el('span', { class: 'badge ok', text: 'Finished' }) : '');
      const deal = t.deal_url ? el('a', { class: t.missed_flag ? 'btn small primary' : 'small', href: t.deal_url,
                                         text: t.missed_flag ? 'Deal missed cards\u2026' : 'Deal by hand\u2026' }) : '';
      const head = el('div', { class: 'team-head' },
        el('strong', { class: 'who', text: t.label }),
        t.test ? el('span', { class: 'badge warn', text: 'Test' }) : '',
        el('span', { class: 'card-chips' }, ...t.cards.map(chip)),
        el('span', { class: 'hand', text: t.hand }),
        el('span', { class: 'muted small', text: t.last_fix ? 'heard ' + clock(t.last_fix) : '' }),
        flags, el('span', { class: 'acts' }, deal));
      const li = el('li', { class: 'team-row' + (t.missed_flag ? ' to-grade' : '') }, head);
      if (t.evidence && t.evidence.length) {
        li.append(el('div', { class: 'team-answers' }, ...t.evidence.map(v =>
          el('div', { class: 'ev' }, el('span', { class: 'k', text: v.key }), el('span', { text: v.name }),
             el('span', { class: 'what' + (v.what.startsWith('track') ? '' : ' none'), text: v.what })))));
      }
      return li;
    });
    return rows.length ? rows : [el('li', { class: 'empty', text: 'No teams yet.' })];
  }

  // ---------- course marker rallies: one row per team, with its markers found and total ----------
  const signed = p => p > 0 ? '+' + p : p < 0 ? '\u2212' + (-p) : '0';
  function markerChip(m) {
    return el('span', { class: 'mk-chip ' + m.kind + (m.by_hand ? ' hand' : ''),
                        title: m.key + ' · ' + signed(m.points) + (m.by_hand ? ' · by hand' : ''), text: m.name });
  }
  function markersList() {
    const rows = data.teams.map(t => {
      const head = el('div', { class: 'team-head' },
        el('strong', { class: 'who', text: t.label }),
        t.test ? el('span', { class: 'badge warn', text: 'Test' }) : '',
        el('span', { class: 'count', text: t.n_on + ' on' }),
        el('span', { class: 'count' + (t.n_off ? ' off' : ''), text: t.n_off + ' off' }),
        el('span', { class: 'mk-total', text: signed(t.total) + ' pts' }),
        el('span', { class: 'muted small', text: t.last_fix ? 'heard ' + clock(t.last_fix) : '' }),
        el('span', { class: 'flags' }, outFlag(t), t.stale ? el('span', { class: 'stale', text: (t.last_fix ? 'no position for ' : 'no positions yet · ') + t.idle_min + ' min' }) : ''),
        el('span', { class: 'acts' }, t.award_url ? el('a', { class: 'small', href: t.award_url, text: 'Markers\u2026' }) : ''));
      const li = el('li', { class: 'team-row' }, head);
      if (t.found.length) li.append(el('div', { class: 'mk-chips' }, ...t.found.map(markerChip)));
      return li;
    });
    return rows.length ? rows : [el('li', { class: 'empty', text: 'No teams yet.' })];
  }

  // ---------- clue trails: one row per team, a dot per place in its own order ----------
  function trailList() {
    const rows = data.teams.map(t => {
      const head = el('div', { class: 'team-head' },
        el('strong', { class: 'who', text: t.label }),
        t.test ? el('span', { class: 'badge warn', text: 'Test' }) : '',
        el('span', { class: 'tr-dots' }, ...t.trail.map(p => el('i', { class: p.state, title: p.name + (p.help.length ? ' · ' + p.help.join(', ') : '') }))),
        el('span', { class: 'tr-look small', text: t.looking_for }),
        t.show_points ? el('span', { class: 'mk-total', text: t.points + ' pts' }) : el('span', { class: 'small muted', text: t.n_found + ' of ' + t.n_places }),
        el('span', { class: 'muted small', text: t.last_fix ? 'heard ' + clock(t.last_fix) : '' }),
        el('span', { class: 'flags' }, outFlag(t),
          t.stuck ? el('span', { class: 'stale', text: 'on this clue ' + t.since_min + ' min' }) : '',
          t.reason === 'lost' ? el('span', { class: 'stale', text: 'asked the way to the finish' }) : '',
          t.stale ? el('span', { class: 'stale', text: (t.last_fix ? 'no position for ' : 'no positions yet · ') + t.idle_min + ' min' }) : ''),
        el('span', { class: 'acts' }, t.award_url ? el('a', { class: 'small', href: t.award_url, text: 'Places\u2026' }) : ''));
      return el('li', { class: 'team-row' }, head);
    });
    return rows.length ? rows : [el('li', { class: 'empty', text: 'No teams yet.' })];
  }

  // ---------- TSD rallies timed by Car Rallys: one row per car, its last checkpoint and its points ----------
  function tsdLast(t) {
    if (!t.tsd_last) return 'no checkpoints yet';
    const d = t.tsd_last_diff, st = t.tsd_last_state;
    const how = st === 'off' ? 'off course' : st === 'missed' ? 'missed' : st === 'nodue' ? 'passed' :
      d === null || d === undefined ? 'passed' : d === 0 ? 'on time' : Math.abs(d) + ' s ' + (d < 0 ? 'early' : 'late');
    return t.tsd_last + ' \u00b7 ' + how + (t.tsd_last_at ? ' \u00b7 ' + t.tsd_last_at : '');
  }
  function tsdList() {
    const rows = data.teams.map(t => {
      const head = el('div', { class: 'team-head' },
        el('strong', { class: 'who', text: t.label }),
        t.test ? el('span', { class: 'badge warn', text: 'Test' }) : '',
        el('span', { class: 'tr-look small', text: tsdLast(t) }),
        el('span', { class: 'mk-total', text: t.tsd_points + ' pts' }),
        el('span', { class: 'muted small', text: t.last_fix ? 'heard ' + clock(t.last_fix) : '' }),
        el('span', { class: 'flags' }, outFlag(t),
          t.tsd_far ? el('span', { class: 'stale', text: t.tsd_last + ': ' + Math.abs(t.tsd_last_diff) + ' s ' + (t.tsd_last_diff < 0 ? 'early' : 'late') }) : '',
          ...t.tsd_off.map(tag => el('span', { class: 'stale', text: 'passed ' + tag + ' (off course)' })),
          t.tsd_shared ? el('span', { class: 'stale', text: 'shares an out time' }) : '',
          t.tsd_test ? el('span', { class: 'muted small', text: 'test run, started when ready' }) : '',
          t.stale ? el('span', { class: 'stale', text: (t.last_fix ? 'no position for ' : 'no positions yet \u00b7 ') + t.idle_min + ' min' }) : ''),
        el('span', { class: 'acts' }, el('a', { class: 'small', href: t.times_url, text: 'Times\u2026' })));
      return el('li', { class: 'team-row' }, head);
    });
    return rows.length ? rows : [el('li', { class: 'empty', text: 'No cars yet.' })];
  }

  function feed() {
    toGrade();
    const list = $('feed');
    if (data.kind === 'tsd') {
      list.className = 'teams-list';
      list.replaceChildren(...tsdList());
      $('alerts').replaceChildren();
      return;
    }
    if (data.kind === 'trail') {
      list.className = 'teams-list';
      list.replaceChildren(...trailList());
      $('alerts').replaceChildren();
      return;
    }
    if (data.kind === 'markers') {
      list.className = 'teams-list';
      list.replaceChildren(...markersList());
      $('alerts').replaceChildren();
      return;
    }
    if (data.kind === 'poker') {
      list.className = 'teams-list';
      list.replaceChildren(...pokerList());
      $('alerts').replaceChildren();
      const sh = $('shoe-line');
      if (sh) sh.textContent = data.shoe ? '· ' + data.shoe : '';
      return;
    }
    if (data.kind === 'hunt') {
      list.className = 'teams-list';
      list.replaceChildren(...teamList());
      $('alerts').replaceChildren();
      return;
    }
    list.replaceChildren(...(data.feed.length ? data.feed.map(feedItem)
      : [el('li', { class: 'empty', text: 'No check-ins yet.' })]));
    const alerts = $('alerts');
    const outside = data.teams.filter(t => t.outside).map(t => el('div', { class: 'alert' },
      el('strong', { text: t.label + (t.outside_min ? ' has been outside the event area for ' + t.outside_min + ' min.' : ' has just left the event area.') }),
      t.last_fix ? ' Last position ' + clock(t.last_fix) + '.' : ''));
    alerts.replaceChildren(...outside, ...data.stale.map(t => {
      const box = el('div', { class: 'alert' }, el('strong', { text: t.label + ' not seen for ' + t.idle_min + ' min.' }),
        data.kind === 'hunt' ? '' : t.last_stop ? ' Last check-in ' + clock(t.last_time) + ' at ' + t.last_stop + '.' : ' No check-ins yet.');
      if (data.can_check_in) {
        const b = el('button', { type: 'button', class: 'small', text: 'Check in by hand' });
        b.addEventListener('click', () => openCheckin(t.id));
        box.append(el('div', { class: 'row' }, b));
      }
      return box;
    }));
  }

  // ---------- dialogs ----------
  function options(select, items, chosen) {
    select.replaceChildren(...items.map(([v, t]) => { const o = el('option', { value: v, text: t }); if (String(v) === String(chosen)) o.selected = true; return o; }));
  }
  function openCheckin(teamId) {
    const d = $('checkin-dialog');
    options($('checkin-team'), data.teams.map(t => [t.id, t.label]), teamId);
    options($('checkin-stop'), data.stops.filter(s => s.lat !== null).map(s => [s.key, s.key + (s.name !== s.key ? ' · ' + s.name : '')]));
    d.showModal();
  }
  function openRename(teamId) {
    const t = data.teams.find(x => x.id === teamId), d = $('rename-dialog');
    if (!t || !d) return;
    const f = d.querySelector('form:not([method=dialog])');
    f.elements.team_id.value = t.id;
    f.elements.car_no.value = t.car === null ? '' : t.car;
    f.elements.name.value = t.name; f.elements.driver.value = t.driver; f.elements.navigator.value = t.navigator;
    d.showModal();
  }
  function openMerge(teamId) {
    const t = data.teams.find(x => x.id === teamId), d = $('merge-dialog');
    if (!t || !d) return;
    const f = d.querySelector('form:not([method=dialog])');
    f.elements.team_id.value = t.id;
    d.querySelector('[data-merge-name]').textContent = t.label;
    options($('merge-into'), data.teams.filter(x => x.id !== t.id).map(x => [x.id, x.label]));
    d.showModal();
  }
  $('open-checkin').addEventListener('click', () => openCheckin());
  document.querySelectorAll('dialog.popup').forEach(d => d.addEventListener('click', ev => { if (ev.target === d) d.close(); }));

  // ---------- map ----------
  function drawMap() {
    if (data.map === false) return;
    if (typeof L === 'undefined') {
      $('map').replaceChildren(el('p', { class: 'muted', style: 'padding:16px', text: "The map couldn't load. The counts and check-ins still update." }));
      return;
    }
    if (!map) {
      map = L.map('map', { scrollWheelZoom: true });
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
      layer = L.layerGroup().addTo(map);
      map.setView([39.5, -98.35], 4);
    }
    layer.clearLayers();
    const pts = [];
    if (data.area) {
      const [s, w, n, e] = data.area;
      L.rectangle([[s, w], [n, e]], { color: '#1f5f93', weight: 3, dashArray: '8 6', fillOpacity: 0.04, interactive: false }).addTo(layer);
      pts.push([s, w], [n, e]);
    }
    // stops: a dark label on the point; teams: a pin standing above the point, so both stay visible
    data.stops.filter(s => s.lat !== null).forEach(s => {
      const tone = s.points === null || s.points === undefined ? '' : s.points > 0 ? ' on' : s.points < 0 ? ' off' : ' msg';
      const icon = L.divIcon({ className: '', html: '<div class="stop-pin' + tone + '"></div>', iconSize: null, iconAnchor: [0, 0] });
      const m = L.marker([s.lat, s.lon], { icon, keyboard: false, zIndexOffset: -1000 }).addTo(layer);
      m.getElement().firstChild.textContent = s.key;
      m.bindTooltip(s.key + (s.name !== s.key ? ' · ' + s.name : ''));
      pts.push([s.lat, s.lon]);
    });
    data.teams.filter(t => t.lat !== null).forEach(t => {
      const icon = L.divIcon({ className: '', html: '<div class="car-pin' + (t.outside ? ' out' : t.stale ? ' stale' : '') + '"><b></b></div>', iconSize: [28, 36], iconAnchor: [14, 36] });
      const m = L.marker([t.lat, t.lon], { icon, title: t.label }).addTo(layer);
      m.getElement().querySelector('b').textContent = t.car !== null ? t.car : t.name.slice(0, 2);
      m.bindTooltip(t.label + (t.last_fix ? ' · heard ' + clock(t.last_fix) : t.last_stop ? ' · ' + t.last_stop + ' at ' + clock(t.last_time) : ''));
      pts.push([t.lat, t.lon]);
    });
    if (!fitted && pts.length) {
      map.fitBounds(pts, { padding: [40, 40], maxZoom: 16 });
      fitted = true;
    }
  }

  // ---------- refresh ----------
  function draw() { tiles(); feed(); drawMap(); }
  function ago() {
    const s = Math.round((Date.now() - fetchedAt) / 1000);
    $('refreshed').textContent = (failed ? "Couldn't refresh. " : '') + 'Refreshed ' + (s < 5 ? 'just now' : s + ' s ago');
  }
  async function refresh() {
    if (document.hidden || document.querySelector('dialog[open]')) return;
    try {
      const r = await fetch(cfg.jsonUrl, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (!r.ok) throw new Error(r.status);
      data = await r.json();
      fetchedAt = Date.now(); failed = false;
      $('open-checkin').hidden = !data.can_check_in;
      const badge = $('status-badge');
      badge.textContent = data.event.status_label;
      badge.className = 'badge ' + (data.event.running ? 'ok' : 'plain');
      draw();
    } catch (e) {
      failed = true;
    }
    ago();
  }
  draw();
  setInterval(refresh, data.poll_s * 1000);
  setInterval(ago, 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
