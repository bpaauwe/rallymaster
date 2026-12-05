"""Mock-ups for long lists on My routes & events (design for 1.1.0, Dec 4, 2026).

usage: python dashboard_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)

Each mock-up is the real page: a demo database with 3 clubs, 48 events and 120 routes, the app
served locally, and My routes & events opened in Chrome. Each option then reshapes the page with a
little CSS and script, so everything not being changed is exactly as the app draws it today.
"""
import os
import pathlib
import random
import re
import sys
import tempfile
import threading

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tsd_rally"))

PLACES = ["Auburn", "Grass Valley", "Placerville", "Nevada City", "Colfax", "Folsom", "Lincoln", "Loomis", "Georgetown", "Cool",
          "Foresthill", "Penryn", "Newcastle", "Rocklin", "Sutter Creek", "Jackson", "Volcano", "Plymouth", "Shingle Springs", "Pollock Pines"]
THEMES = ["Autumn Classic", "Gold Country Loop", "Foothill Wander", "River Run", "Night Navigator", "Spring Thaw", "Back Roads",
          "Ridge Rally", "Orchard Tour", "Lakeside Drive", "Covered Bridges", "Mother Lode", "Canyon Twister", "Vineyard Ramble"]
KINDS = ["tsd"] * 5 + ["drive"] * 4 + ["photo", "hunt", "poker", "markers"]
STAGES = ["closed"] * 7 + ["draft", "open", "active"]


def build():
    """A demo app: Bob organizes for 3 clubs, with 48 events and 120 routes."""
    tmp = tempfile.mkdtemp()
    os.environ["RALLY_DATABASE"] = tmp + "/d.sqlite3"
    import app as app_module
    import db
    from conftest import Client
    from test_route_management import make_route
    a = app_module.create_app({"TESTING": True, "DATABASE": tmp + "/t.sqlite3", "SECRET_KEY": "x",
                               "ADMIN_EMAIL": "m@example.com", "ADMIN_PASSWORD": "masterpass1", "ADMIN_NAME": "M"})
    m = Client(a)
    m.login("m@example.com", "masterpass1")
    bob = Client(a).signup("Bob", "bob@example.com")
    for club in ("Example SCC", "Sierra Rally Club", "Valley Road Runners"):
        m.post("/admin/clubs/new", {"name": club, "region": "", "admin_email": "bob@example.com"})
    rnd = random.Random(7)
    names = sorted({f"{rnd.choice(THEMES)} {rnd.choice(PLACES)}" for _ in range(400)})[:120]
    rnd.shuffle(names)
    rids = []
    for i, n in enumerate(names):
        kind = KINDS[i % len(KINDS)]
        text = None
        if kind != "tsd":
            from examples import EXAMPLES
            text = {"drive": EXAMPLES["drive"]["text"], "photo": EXAMPLES["photo"]["text"], "hunt": EXAMPLES["qa"]["text"],
                    "poker": EXAMPLES["poker"]["text"], "markers": EXAMPLES["markers"]["text"]}[kind]
        rids.append(make_route(bob, n, text, kind=kind) if text else make_route(bob, n))
    with a.app_context():
        for i, rid in enumerate(rids):        # spread the last-updated dates over two years
            db.run("UPDATE routes SET updated_at = datetime('2026-12-04', ?) WHERE id = ?", f"-{(i * 6) % 700} days", rid)
        from flask import g
        g.pop("db").close()
    for i in range(48):
        rid = rids[(i * 7) % len(rids)]
        bob.post("/events/new", {"club_id": 1 + i % 3, "route_id": rid, "title": "", "event_date": "2027-01-01"})
    with a.app_context():
        for i, e in enumerate(db.all("SELECT id FROM events ORDER BY id")):
            stage = "closed" if i >= 6 else ["draft", "open", "active", "draft", "open", "draft"][i]
            db.run("UPDATE events SET status = ?, event_date = date('2027-02-20', ?) WHERE id = ?", stage, f"-{i * 23} days", e["id"])
        from flask import g
        g.pop("db").close()
    return a


# Each option: CSS added to the page, and a script that reshapes it (run once the page has loaded).
SEARCH = ('<div class="lt-tools"><input type="search" placeholder="{ph}" aria-label="{ph}">{chips}</div>')
COMMON_CSS = """
 .lt-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
 .lt-tools input[type=search]{flex:1 1 220px;max-width:320px;padding:8px 10px;border:1px solid var(--line2);border-radius:8px;font:inherit}
 .chip{font-size:13px;font-weight:600;border:1px solid var(--line2);border-radius:99px;padding:5px 11px;background:#fff;color:#334155;white-space:nowrap}
 .chip.on{background:var(--accent);border-color:var(--accent);color:#fff}
 .chip .n{opacity:.7;font-weight:500;margin-left:4px}
 select.lt{padding:6px 8px;border:1px solid var(--line2);border-radius:8px;font:inherit;font-size:14px;background:#fff}
 .count{font-size:14px;color:var(--muted);font-weight:500;margin-left:8px}
 .callout{position:relative;font:600 13px/1.3 Inter,Arial;background:#fef3c7;color:#78350f;border:1px solid #fcd34d;border-radius:8px;padding:6px 10px;margin:8px 0}
"""

JS_HELPERS = """
 const ev = document.querySelector('#my-events'), rt = document.querySelector('#my-routes');
 const evRows = [...ev.querySelectorAll('tbody tr')], rtRows = [...rt.querySelectorAll('tbody tr')];
 const nEv = evRows.length, nRt = rtRows.length;
 function head(sec, text, n) { const h = sec.querySelector('h2'); h.innerHTML = text + '<span class="count">' + n + '</span>'; }
 function tools(sec, html) { const t = document.createElement('div'); t.innerHTML = html; sec.querySelector('.scroll').before(t.firstElementChild); }
 function callout(sec, text, where) { const c = document.createElement('div'); c.className = 'callout'; c.textContent = text;
   (where || sec.querySelector('.scroll')).after(c); }
 const stageCount = s => evRows.filter(r => r.textContent.includes(s)).length;
"""

EV_CHIPS = ('<span class="chip on">All<span class="n">{n}</span></span><span class="chip">Upcoming<span class="n">6</span></span>'
            '<span class="chip">Past<span class="n">42</span></span>'
            '<select class="lt" aria-label="Club"><option>All clubs</option></select>')
RT_CHIPS = ('<select class="lt" aria-label="Type"><option>All types</option></select>'
            '<select class="lt" aria-label="Visibility"><option>Any visibility</option></select>')

OPTIONS = {
    # A. Scroll boxes: each list scrolls in its own box past a threshold, with search and filters above it
    "13. Long lists, A: scroll boxes with search": (COMMON_CSS + """
     #my-events .scroll{max-height:372px;overflow:auto;border:1px solid var(--line);border-radius:10px}
     #my-routes .scroll{max-height:640px;overflow:auto;border:1px solid var(--line);border-radius:10px}
     .scroll thead th{position:sticky;top:0;background:#fff;z-index:1;box-shadow:0 1px 0 var(--line)}
     .more{font-size:13px;color:var(--muted);margin-top:6px}
    """, JS_HELPERS + """
     head(ev, 'My events', nEv); head(rt, 'My routes', nRt);
     tools(ev, '""" + SEARCH.format(ph="Search events, clubs, routes", chips=EV_CHIPS) + """'.replace('{n}', nEv));
     tools(rt, '""" + SEARCH.format(ph="Search routes", chips=RT_CHIPS) + """');
     ev.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="more">Showing 6 at a time: scroll the list for the other ' + (nEv - 6) + '. <a href="#">Show all on the page</a></div>');
     rt.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="more">Showing 12 at a time: scroll the list for the other ' + (nRt - 12) + '. <a href="#">Show all on the page</a></div>');
    """),
    # B. Tabs: one list at a time, the whole page for it, with search, filters and pages
    "14. Long lists, B: tabs with search and pages": (COMMON_CSS + """
     .tabs{display:flex;gap:0;border-bottom:1px solid var(--line);margin:0 0 16px}
     .tabs a{padding:10px 18px;font-weight:600;color:#334155;text-decoration:none;border-bottom:3px solid transparent;margin-bottom:-1px}
     .tabs a.on{color:var(--accent);border-color:var(--accent)} .tabs .n{font-weight:500;color:var(--muted);margin-left:6px}
     .pager{display:flex;justify-content:space-between;align-items:center;margin-top:12px;font-size:14px;color:var(--muted)}
     .pager .pg{display:flex;gap:4px} .pager .pg span{padding:5px 10px;border:1px solid var(--line2);border-radius:6px;background:#fff;color:#334155}
     .pager .pg span.on{background:var(--accent);border-color:var(--accent);color:#fff}
     #my-events{display:none} .cols{display:none}
    """, JS_HELPERS + """
     const tabs = document.createElement('nav'); tabs.className = 'tabs';
     tabs.innerHTML = '<a href="#">Events<span class="n">' + nEv + '</span></a><a href="#" class="on">Routes<span class="n">' + nRt + '</span></a><a href="#">Clubs<span class="n">3</span></a><a href="#">Waiting for you<span class="n">0</span></a>';
     document.querySelector('.stack').before(tabs);
     head(rt, 'My routes', nRt);
     tools(rt, '""" + SEARCH.format(ph="Search routes", chips=RT_CHIPS) + """');
     rtRows.slice(25).forEach(r => r.remove());
     rt.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="pager"><span>1–25 of ' + nRt + '</span><span class="pg"><span class="on">1</span><span>2</span><span>3</span><span>4</span><span>5</span><span>Next ›</span></span></div>');
    """),
    # C. Upcoming first: events still to run stay in view; past events fold away; routes show the latest 12
    "15. Long lists, C: upcoming first, the rest folded": (COMMON_CSS + """
     .fold{display:flex;justify-content:space-between;align-items:center;margin-top:10px;padding:10px 12px;border:1px dashed var(--line2);border-radius:10px;background:#f8fafc;font-size:14px}
     .subh{font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:4px 0 6px}
    """, JS_HELPERS + """
     head(ev, 'My events', nEv); head(rt, 'My routes', nRt);
     const up = evRows.filter(r => !r.textContent.includes('Closed'));
     evRows.filter(r => r.textContent.includes('Closed')).forEach(r => r.remove());
     ev.querySelector('.scroll').insertAdjacentHTML('beforebegin', '<div class="subh">Coming up and running · ' + up.length + '</div>');
     ev.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="fold"><span><b>' + (nEv - up.length) + ' past events</b> · closed, newest first</span><span><input type="search" placeholder="Search past events" style="padding:6px 8px;border:1px solid var(--line2);border-radius:8px;font:inherit;font-size:14px;margin-right:8px"><a href="#">Show them</a></span></div>');
     tools(rt, '""" + SEARCH.format(ph="Search all " + "routes", chips=RT_CHIPS) + """');
     rtRows.slice(12).forEach(r => r.remove());
     rt.querySelector('.scroll').insertAdjacentHTML('beforebegin', '<div class="subh">Changed most recently · 12</div>');
     rt.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="fold"><span><b>' + (nRt - 12) + ' more routes</b> · or search above to find any of them</span><a href="#">Show all ' + nRt + '</a></div>');
    """),
}

PHONE_OPTION = ("16. Long lists on a phone", COMMON_CSS + """
     main{padding:16px 12px 40px!important} .row.between{flex-wrap:wrap;gap:10px}
     table.list{min-width:0!important} table.list thead{display:none} table.list tr{display:block;padding:10px 4px;border-bottom:1px solid var(--line)}
     table.list td{display:none;border:0;padding:0}
     #my-events table.list td:first-child{display:block;margin-bottom:4px}
     #my-events table.list td:nth-child(2){display:inline;font-size:14px;color:var(--muted);margin-right:8px}
     #my-events table.list td:nth-child(6){display:inline}
     #my-routes table.list td:nth-child(2){display:block;margin-bottom:2px} #my-routes table.list td:nth-child(3){display:inline;font-size:14px;color:var(--muted)}
     .more{font-size:14px;margin-top:10px} .cols{display:none} .bulkbar,[data-bulk-bar]{display:none!important}
""", JS_HELPERS + """
     head(ev, 'My events', nEv); head(rt, 'My routes', nRt);
     tools(ev, '<div class="lt-tools"><input type="search" placeholder="Search events"><span class="chip on">Upcoming</span><span class="chip">Past</span><span class="chip">All</span></div>');
     tools(rt, '<div class="lt-tools"><input type="search" placeholder="Search routes"><select class="lt"><option>All types</option></select></div>');
     evRows.slice(6).forEach(r => r.remove()); rtRows.slice(8).forEach(r => r.remove());
     ev.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="more"><a href="#">Show 6 more</a> · ' + (nEv - 6) + ' not shown</div>');
     rt.querySelector('.scroll').insertAdjacentHTML('afterend', '<div class="more"><a href="#">Show 12 more</a> · ' + (nRt - 8) + ' not shown</div>');
""")


def main(out):
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server
    a = build()
    srv = make_server("localhost", 5097, a, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://localhost:5097"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        ctx = b.new_context()
        pg = ctx.new_page()
        pg.goto(base + "/login")
        pg.fill("input[name=email]", "bob@example.com")
        pg.fill("input[name=password]", "password123")
        pg.click("main form button")
        pg.wait_for_load_state()
        pg.goto(base + "/dashboard")
        pg.screenshot(path=str(out / "12b. My routes and events today, 48 events and 120 routes.png"), full_page=True)
        print("today")
        for name, (css, js) in list(OPTIONS.items()) + [(PHONE_OPTION[0], (PHONE_OPTION[1], PHONE_OPTION[2]))]:
            phone = name == PHONE_OPTION[0]
            page = ctx.new_page()
            page.set_viewport_size({"width": 390, "height": 844} if phone else {"width": 1280, "height": 900})
            page.goto(base + "/dashboard")
            page.add_style_tag(content=css)
            page.evaluate("() => {" + js + "}")
            page.wait_for_timeout(200)
            kw = {"full_page": True}
            page.screenshot(path=str(out / f"{name}.png"), **kw)
            page.close()
            print(name)
        b.close()
    srv.shutdown()


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
