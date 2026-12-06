"""Mock-ups for tutorials chosen by who's looking (design for 1.1.1, Dec 5, 2026).

usage: python tutorial_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)

Each mock-up is the real page: a demo app with a club, an organizer (Bob), an account in no club
(Ann) and a public route, served locally and opened in Chrome. The tutorial hub is then regrouped
with a little script for each kind of visitor, so everything not being changed is as the app draws it.
"""
import os
import pathlib
import sys
import tempfile
import threading

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tsd_rally"))


def build():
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
    bob = Client(a).signup("Bob Paauwe", "bob@example.com")
    Client(a).signup("Ann Lee", "ann@example.com")
    m.post("/admin/clubs/new", {"name": "Foothills Sports Car Club", "region": "Auburn, CA", "admin_email": "bob@example.com"})
    from examples import EXAMPLES
    rids = [make_route(bob, "Autumn Classic"), make_route(bob, "Fall Colors Drive", EXAMPLES["drive"]["text"], kind="drive"),
            make_route(bob, "Gold Country Loop"), make_route(bob, "Covered Bridges Tour", EXAMPLES["drive"]["text"], kind="drive")]
    with a.app_context():
        for rid in rids:
            db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
        from flask import g
        g.pop("db").close()
    return a, rids[0]


CSS = """
 .grp{margin:26px 0 10px;font-size:20px} .grp+p{margin:0 0 12px}
 .newb{display:inline-block;margin-left:8px;font-size:11px;font-weight:700;color:#166534;background:#dcfce7;border-radius:99px;padding:2px 8px;vertical-align:3px}
 .allx{margin:14px 0 0;font-size:15px}
 .callout{font:600 13px/1.35 Inter,Arial;background:#fef3c7;color:#78350f;border:1px solid #fcd34d;border-radius:8px;padding:6px 10px;margin:10px 0}
"""

# the hub's cards, by guide; the new ones are added
JS_CARDS = """
 const cards = document.querySelector('.cards');
 const by = {}; cards.querySelectorAll('a').forEach(a => by[a.getAttribute('href').split('/').pop()] = a);
 function card(img, title, text, pos) { const a = document.createElement('a'); a.href = '#';
   a.innerHTML = '<img src="' + img + '" alt="" style="object-position:' + (pos || 'top') + '"><b>' + title + '<span class="newb">New</span></b><span>' + text + '</span>'; return a; }
 const find = card('/mock/library.png', 'Find a route and make it yours',
   'Search the library of public routes, print one as it is, or open it in the editor, change it to suit your event, and print your own sheets. No account needed.');
 const yours = card('/mock/route.png', 'Your routes: save, change and share',
   'Copy a public route to My routes, or start one. Every save is a version you can go back to; set who can see it, print, export and share.');
 function group(title, text, list) { const h = document.createElement('h2'); h.className = 'grp'; h.textContent = title;
   const c = document.createElement('div'); c.className = 'cards'; list.forEach(x => c.append(x));
   const frag = [h]; if (text) { const p = document.createElement('p'); p.className = 'muted'; p.textContent = text; frag.push(p); } frag.push(c); return frag; }
 const note = document.querySelector('.note');
 function show(parts, noteHtml, all) { cards.replaceWith(...parts.flat()); note.innerHTML = '<p>' + noteHtml + '</p>';
   if (all) note.insertAdjacentHTML('afterend', '<p class="allx"><a href="#">Show all tutorials</a> <span class="muted">· running events, for club organizers</span></p>'); }
"""
HUBS = {
    "17. Tutorials, signed out": (None, """
 document.querySelector('h1 + p').textContent = "Car Rallys turns a route into printable sheets. Start from one of the library's public routes, or write your own. Each tutorial uses a real example you can open in the app.";
 show([group('Routes', '', [find, by.tsd, by.drive])],
      '<b>Sign up free</b> to save your routes online, with every version, and come back to them from any computer.', true);
"""),
    "18. Tutorials, signed in": ("ann@example.com", """
 show([group('Routes', '', [find, yours, by.tsd, by.drive])],
      'Running an event (a rally day with teams on their phones, live scoring, results) is for club organizers. Ask your club\\'s admin to make you one.', true);
"""),
    "19. Tutorials, club organizer": ("bob@example.com", """
 show([group('Routes', 'Write and keep routes, and print their sheets.', [find, yours, by.tsd, by.drive]),
       group('Events', 'Run a route on a date, with teams on their phones.', [by.events, by.photo, by.qa, by.poker, by.markers, by.trail])],
      'Using the editor without an account? The route tutorials need nothing else.', false);
"""),
}

TUTORIAL_BODY = """
 const m = document.querySelector('h1'); const root = m.parentElement;
 [...root.children].forEach(el => { if (el !== m && !el.matches('.crumbs, nav.guides')) el.remove(); });
 document.querySelectorAll('nav.guides a').forEach(a => a.classList.remove('on'));
 document.querySelector('nav.guides').innerHTML = '<a href="#">All tutorials</a><a class="on" href="#">Find a route</a><a href="#">TSD rally</a><a href="#">Group drive</a>';
 m.textContent = 'Find a route and make it yours';
 m.insertAdjacentHTML('afterend', `
<p>The route library has rally and drive routes that clubs have run and made public. Any of them can be the start of your own event: print it as it is, or change it to suit your roads and your day, and print your own sheets. You don't need an account for any of this.</p>
<nav class="toc"><b>Steps</b><ol><li><a href="#">Search the route library</a></li><li><a href="#">Open a route</a></li><li><a href="#">Print its sheets as they are</a></li>
<li><a href="#">Open it in the editor</a></li><li><a href="#">Change it</a></li><li><a href="#">Print your version and keep it</a></li><li><a href="#">Next time</a></li></ol></nav>
<h2>1. Search the route library</h2>
<p>Choose <b>Route library</b> at the top. Type a few words (a town, a road, a name), or filter by type (TSD rally, group drive...), county, difficulty, or routes that start near a place.</p>
<figure class="shot"><img src="/mock/library.png" alt=""><figcaption>The route library</figcaption></figure>
<h2>2. Open a route</h2>
<p>A route's page shows who wrote it, how long it is, where it starts, and its sheets. <b>Open in the editor</b> puts its text in the editor, ready to change.</p>
<figure class="shot"><img src="/mock/route-open.png" alt=""><figcaption>A public route, and Open in the editor</figcaption></figure>`);
"""


def main(out):
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server
    a, rid = build()
    srv = make_server("localhost", 5096, a, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://localhost:5096"
    shots = pathlib.Path(tempfile.mkdtemp())

    def mock(pg):
        pg.route("**/mock/*.png", lambda r: r.fulfill(path=str(shots / r.request.url.rsplit("/", 1)[1]), content_type="image/png"))

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        anon = b.new_context(viewport={"width": 1280, "height": 900})
        pg = anon.new_page()
        pg.goto(base + "/")
        pg.screenshot(path=str(shots / "library.png"))
        pg.goto(base + f"/routes/{rid}")
        pg.screenshot(path=str(shots / "route.png"))
        # 20. the route page, signed out, with Open in the editor
        pg.add_style_tag(content=CSS)
        pg.evaluate("""() => { const dl = [...document.querySelectorAll('summary.btn')].find(s => s.textContent.includes('Download'));
          const box = dl.closest('details'); const a = document.createElement('a'); a.className = 'btn primary'; a.href = '#';
          a.textContent = 'Open in the editor'; box.before(a);
          const c = document.createElement('div'); c.className = 'callout';
          c.textContent = 'New for everyone on a public route: its text goes into the editor at /editor, with its title, to change and print. Nothing to download first.';
          document.querySelector('h1').closest('.row.between').after(c); }""")
        pg.screenshot(path=str(shots / "route-open.png"))
        pg.screenshot(path=str(out / "20. Route page, signed out, Open in the editor.png"))
        print("20")
        for name, (who, js) in HUBS.items():
            ctx = anon if who is None else b.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            mock(pg)
            if who:
                pg.goto(base + "/login")
                pg.fill("input[name=email]", who)
                pg.fill("input[name=password]", "password123")
                pg.click("main form button")
                pg.wait_for_load_state()
            pg.goto(base + "/tutorial")
            pg.add_style_tag(content=CSS)
            pg.evaluate("() => {" + JS_CARDS + js + "}")
            pg.wait_for_timeout(400)
            pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
            print(name)
        pg = anon.new_page()
        mock(pg)
        pg.goto(base + "/tutorial/drive")
        pg.add_style_tag(content=CSS)
        pg.evaluate("() => {" + TUTORIAL_BODY + "}")
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(out / "21. Tutorial, Find a route and make it yours.png"), full_page=True)
        print("21")
        b.close()
    srv.shutdown()


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
