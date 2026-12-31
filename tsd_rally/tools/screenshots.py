"""Real screenshots of the app for the tutorial and the design docs.

Builds demo events of each type (photo rally, Q&A rally, poker run, course marker rally, clue trail) in a throwaway database (an organizer, a club,
routes, teams on phones), walks each event through its stages, and photographs each page with
headless Chrome (Playwright). Run it again whenever those pages change:

    pip install playwright pillow && python -m playwright install chromium
    python tsd_rally/tools/screenshots.py [--chrome /usr/bin/google-chrome] [--leaflet DIR] [--flat-tiles]

--leaflet DIR   serve Leaflet from DIR (leaflet.js, leaflet.css) instead of unpkg.com
--flat-tiles    plain grey map tiles instead of OpenStreetMap's (for machines without network access)
--only SET      take one set: markers, trail, area, routes, registration, drive (the group drive: measuring and drive mode),
                measure (measuring the other route types) or tsdlive (a TSD rally timed by CarRallys)

Writes tsd_rally/static/tutorial/*.png and the "as built" images in docs/design/.
"""
import argparse
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import uuid

HERE = pathlib.Path(__file__).resolve().parent
APP = HERE.parent
REPO = APP.parent
sys.path.insert(0, str(APP))
TUTORIAL = APP / "static" / "tutorial"
LIVE_DOCS = REPO / "docs" / "design" / "live-events"
ROUTE_DOCS = REPO / "docs" / "design"


# ---------------------------------------------------------------- a small test client

class Client:
    def __init__(self, app):
        self.app, self.c = app, app.test_client()

    def token(self):
        with self.c.session_transaction() as s:
            s.setdefault("csrf", "tok-" + os.urandom(6).hex())
            return s["csrf"]

    def get(self, url):
        return self.c.get(url)

    def post(self, url, data=None, **kw):
        data = dict(data or {})
        data.setdefault("csrf_token", self.token())
        return self.c.post(url, data=data, **kw)

    def signup(self, name, email, plan="premium"):
        """An account (Premium unless asked: the organizers in the pictures run events, plans.py)."""
        self.post("/signup", {"name": name, "email": email, "password": "password123", "terms": "1"})
        body = self.app.extensions["outbox"][-1]["body"]          # confirm the address, as the email asks
        self.get(re.search(r"http://localhost(/verify/\S+)", body).group(1))
        if plan != "free":
            with self.app.app_context():
                import db
                db.run("UPDATE users SET plan = ? WHERE email = ?", plan, email)
        return self


# ---------------------------------------------------------------- spot photos (drawn, not real places)

def spot_photo(kind, size=(1200, 900)):
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(h):                                        # sky to haze
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(120 + 90 * t), int(170 + 60 * t), int(225 + 20 * t)))
    d.rectangle([0, int(h * .62), w, h], fill=(96, 138, 74))  # field
    d.polygon([(0, int(h * .62)), (w * .35, int(h * .5)), (w * .7, int(h * .6)), (w, int(h * .52)), (w, int(h * .62))],
              fill=(110, 140, 105))                          # hills
    if kind == "sign":                                        # the mill's sign, for a reference photo
        from PIL import ImageFont
        d.rectangle([w * .47, h * .5, w * .53, h * .95], fill=(92, 64, 40))
        d.rectangle([w * .2, h * .22, w * .8, h * .56], fill=(240, 230, 205), outline=(92, 64, 40), width=14)
        try:
            font = ImageFont.load_default(size=int(h * .1))
        except TypeError:
            font = None
        d.text((w * .5, h * .32), "OLD MILL", fill=(70, 45, 25), font=font, anchor="mm")
        d.text((w * .5, h * .46), "EST. 1887", fill=(70, 45, 25), font=font, anchor="mm")
        return _jpeg(im)
    if kind == "barn":
        x0, y0, x1, y1 = w * .28, h * .38, w * .72, h * .72
        d.rectangle([x0, y0, x1, y1], fill=(170, 40, 35))
        d.polygon([(x0 - 20, y0), ((x0 + x1) / 2, h * .2), (x1 + 20, y0)], fill=(90, 30, 28))
        d.rectangle([w * .44, h * .52, w * .56, y1], fill=(120, 25, 22))
        q = w * .06                                           # quilt block
        cx, cy = (x0 + x1) / 2, h * .31
        d.rectangle([cx - q, cy - q, cx + q, cy + q], fill=(245, 230, 200))
        d.polygon([(cx, cy - q), (cx + q, cy), (cx, cy + q), (cx - q, cy)], fill=(40, 90, 160))
    elif kind == "tower":
        d.rectangle([w * .47, h * .3, w * .53, h * .66], fill=(120, 110, 100))
        d.ellipse([w * .36, h * .14, w * .64, h * .36], fill=(150, 150, 155))
        d.rectangle([w * .36, h * .2, w * .64, h * .3], fill=(150, 150, 155))
        for x in (w * .4, w * .6):
            d.line([(x, h * .3), (w * .5 + (x - w * .5) * 1.6, h * .66)], fill=(110, 100, 90), width=8)
    elif kind == "mailbox":
        d.rectangle([w * .49, h * .45, w * .51, h * .8], fill=(90, 70, 50))
        d.ellipse([w * .3, h * .3, w * .62, h * .48], fill=(240, 150, 40))
        d.polygon([(w * .6, h * .39), (w * .72, h * .29), (w * .72, h * .49)], fill=(240, 150, 40))
        d.ellipse([w * .35, h * .35, w * .38, h * .38], fill=(20, 20, 20))
    elif kind in ("bridge", "selfie"):
        d.rectangle([0, h * .66, w, h], fill=(70, 120, 150))  # creek
        d.rectangle([w * .1, h * .42, w * .9, h * .52], fill=(150, 140, 125))
        for i in range(3):
            x = w * (.14 + i * .25)
            d.rectangle([x, h * .52, x + w * .22, h * .72], fill=(150, 140, 125))
            d.ellipse([x + w * .03, h * .56, x + w * .19, h * .86], fill=(70, 120, 150))
        if kind == "selfie":                                  # a team in front of the bridge (shapes, not people)
            for i, col in enumerate([(46, 82, 130), (150, 52, 80), (60, 115, 70)]):
                x = w * (.2 + i * .2)
                d.rounded_rectangle([x, h * .6, x + w * .17, h + 40], radius=90, fill=col)
                d.ellipse([x + w * .03, h * .36, x + w * .14, h * .6], fill=(226, 186, 156))
    return _jpeg(im)


def _jpeg(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return buf.getvalue()


# ---------------------------------------------------------------- build the demo

def build(tmp):
    os.environ["RALLY_DATABASE"] = str(tmp / "module.sqlite3")
    os.environ.setdefault("SECRET_KEY", "screenshots")
    import app as app_module
    from examples import PHOTO
    app = app_module.create_app({"TESTING": True, "DATABASE": str(tmp / "demo.sqlite3"), "SECRET_KEY": "screenshots",
                                 "ADMIN_EMAIL": "master@example.com", "ADMIN_PASSWORD": "masterpass1",
                                 "ADMIN_NAME": "Site admin", "PUBLIC_URL": "https://rally.example.org",
                                 "PHOTO_DIR": str(tmp / "photos"), "PROOF_DIR": str(tmp / "proof")})
    import db
    master = Client(app)
    master.post("/login", {"email": "master@example.com", "password": "masterpass1"})
    bob = Client(app).signup("Bob Paauwe", "bob@example.com")
    with app.app_context():
        norcal = db.one("SELECT id FROM regions WHERE name = 'Northern California'")["id"]
    master.post("/admin/clubs/new", {"name": "Foothills Sports Car Club", "region": [str(norcal)], "admin_email": "bob@example.com"})
    r = bob.post("/routes/new", {"title": "Foothills Photo Rally", "data": PHOTO, "kind": "photo", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    spots = {"P1": ("barn", 38.93124, -121.05871), "P2": ("tower", 38.94047, -121.03518),
             "P3": ("mailbox", 38.9461, -121.0209), "P4": ("bridge", 38.95882, -121.00188)}
    for key, (kind, lat, lon) in spots.items():
        bob.post(f"/routes/{rid}/photo-spots/{key}",
                 {"lat": str(lat), "lon": str(lon), "accuracy_m": "4.2", "spread_m": "1.8", "samples": "24", "note": "",
                  "then": "list", "photo": (io.BytesIO(spot_photo(kind)), f"{kind}.jpg")},
                 content_type="multipart/form-data")
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Foothills Photo Rally", "event_date": "2027-03-14"})
    with app.app_context():
        eid = db.one("SELECT id FROM events")["id"]
    ann = Client(app).signup("Ann Lee", "ann@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "ann@example.com", "role": "organizer"})
    Client(app).signup("Sue Park", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    # a printed-only event for the route library design (a TSD rally)
    from examples import SAMPLE
    r = bob.post("/routes/new", {"title": "Autumn Classic", "data": SAMPLE, "kind": "tsd", "visibility": "club", "action": "save"})
    tsd_rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    bob.post("/events/new", {"club_id": 1, "route_id": tsd_rid, "title": "Autumn Classic TSD", "event_date": "2027-10-17",
                             "car_count": "24"})
    with app.app_context():
        tsd_eid = db.one("SELECT id FROM events WHERE title = 'Autumn Classic TSD'")["id"]
    return app, bob, ann, rid, eid, tsd_eid


def join(app, code):
    phone = Client(app)
    phone.post(f"/join/{code}")
    return phone


def code_of(app, name):
    import db
    with app.app_context():
        return db.one("SELECT join_code FROM teams WHERE name = ?", name)["join_code"]


def tokens(phone):
    page = phone.get("/team/").data.decode()
    return dict((name, tok) for tok, name in re.findall(r'/team/stop/([0-9a-f]{16})">.*?<span class="name">([^<]+)</span>', page, re.S))


def mark(phone, name, lat, lon, acc=5.0, late=False):
    body = {"spot": tokens(phone)[name], "lat": lat, "lon": lon, "accuracy_m": acc, "n_samples": 18,
            "client_uuid": str(uuid.uuid4())}
    if late:                                                      # queued offline, sent 6 minutes later
        from datetime import datetime, timedelta, timezone
        body["client_ts"] = (datetime.now(timezone.utc) - timedelta(minutes=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    phone.c.post("/team/mark", data=json.dumps(body), content_type="application/json")


# ---------------------------------------------------------------- photographing pages

class Camera:
    def __init__(self, app, args, tmp):
        from playwright.sync_api import sync_playwright
        self.app, self.args, self.tmp = app, args, tmp
        self.pw = sync_playwright().start()
        kw = {"executable_path": args.chrome} if args.chrome else {}
        self.browser = self.pw.chromium.launch(**kw)
        self.static = (APP / "static").as_uri()
        with app.app_context():
            import positions
            import qa
            self.photos = pathlib.Path(positions.photo_dir()).as_uri()
            pathlib.Path(qa.proof_dir()).mkdir(parents=True, exist_ok=True)
            self.proof = pathlib.Path(qa.proof_dir()).as_uri()

    def html(self, client, url):
        html = client.get(url).data.decode()
        html = (html.replace('"/static/', f'"{self.static}/').replace('"/photos/', f'"{self.photos}/')
                .replace('"/proof/', f'"{self.proof}/'))
        return re.sub(r'<p class="flash"[^>]*>.*?</p>', "", html, flags=re.S)

    def shoot(self, client, url, outs, width=1280, height=900, full=True, before=None, clip=None, wait=400, served=False, geo=None):
        """served=True loads the page from the app itself (through `client`, at http://app.test), so
        its scripts can fetch, e.g. the board's grading pop-up; otherwise it's a saved copy. geo=(lat, lon)
        gives the page a GPS position (served from http://localhost, which a browser lets use GPS); `before`
        can move it with pg.context.set_geolocation."""
        phone = width < 500
        host = "http://localhost" if geo else "http://app.test"
        if geo:
            served = True
            ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2 if phone else 1,
                                           is_mobile=phone, has_touch=phone, permissions=["geolocation"],
                                           geolocation={"latitude": geo[0], "longitude": geo[1], "accuracy": 5})
            ctx.add_init_script("""Object.defineProperty(window, 'speechSynthesis', {configurable: true, value: {speaking: false,
                cancel() {}, speak(u) { u.onstart && u.onstart(); u.onend && u.onend(); }}});
                window.SpeechSynthesisUtterance = function (t) { this.text = t; };""")
            pg = ctx.new_page()
        else:
            pg = self.browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=2 if phone else 1)
        if served:
            def answer(route):
                req = route.request
                path = req.url.split(host, 1)[1]
                r = client.c.open(path, method=req.method, data=req.post_data_buffer,
                                  headers={k: v for k, v in req.headers.items()
                                           if k.lower() in ("accept", "content-type", "x-csrf-token")})
                body = r.data
                if r.mimetype == "text/html":
                    body = re.sub(r'<p class="flash"[^>]*>.*?</p>', "", body.decode(), flags=re.S).encode()
                route.fulfill(status=r.status_code, body=body,
                              headers={"Content-Type": r.headers.get("Content-Type", "text/html")})
            pg.route(host + "/**", answer)
        else:
            page_file = self.tmp / f"page-{uuid.uuid4().hex}.html"
            page_file.write_text(self.html(client, url))
        if self.args.leaflet:
            d = pathlib.Path(self.args.leaflet)
            pg.route("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
                     lambda r: r.fulfill(path=str(d / "leaflet.js"), content_type="text/javascript"))
            pg.route("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
                     lambda r: r.fulfill(path=str(d / "leaflet.css"), content_type="text/css"))
        if self.args.flat_tiles:
            from PIL import Image
            buf = io.BytesIO()
            Image.new("RGB", (256, 256), (233, 236, 228)).save(buf, "PNG")
            tile = buf.getvalue()
            pg.route("https://tile.openstreetmap.org/**", lambda r: r.fulfill(body=tile, content_type="image/png"))
        pg.goto(host + url if served else page_file.as_uri())
        pg.wait_for_timeout(wait)
        if phone:          # a saved copy can't register the service worker; show what a phone on https shows
            pg.evaluate("""() => document.querySelectorAll('p, span, div').forEach(el => {
                if (el.children.length === 0 && /^Offline use (isn't available|needs a secure)/.test(el.textContent))
                    el.textContent = 'Saved for offline use \u2713'; })""")
            pg.evaluate("""() => { const b = document.getElementById('track-bar');     // and what a tracking phone shows
                if (b) { b.hidden = false; b.classList.remove('off');
                         b.querySelector('[data-track-text]').textContent = 'Tracking on \u00b7 keep this screen on'; } }""")
            pg.evaluate("""() => { const g = document.getElementById('trail-gps');      // and a phone with a GPS fix
                if (g) g.textContent = 'GPS ready (\u00b116 ft).'; }""")
        if before:
            before(pg)
            pg.wait_for_timeout(250)
        for out in outs:
            out.parent.mkdir(parents=True, exist_ok=True)
            if clip:
                pg.locator(clip).screenshot(path=str(out))
            else:
                pg.screenshot(path=str(out), full_page=full)
        (pg.context.close() if geo else pg.close())
        print("  ", ", ".join(str(o.relative_to(REPO)) for o in outs))

    def timed_phone(self, client, url, clock, geo):
        """A phone page with GPS at `geo` and its clock set to `clock` (an aware datetime), served from the app,
        for a TSD phone driven by hand: move it with pg.context.set_geolocation and pg.clock.run_for. The server's
        time isn't asked for, so the fake clock stays as set; snap() shows the line a phone with signal shows."""
        host = "http://localhost"
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                       has_touch=True, permissions=["geolocation"], timezone_id="America/Los_Angeles",
                                       geolocation={"latitude": geo[0], "longitude": geo[1], "accuracy": 5})
        pg = ctx.new_page()

        def answer(route):
            req = route.request
            r = client.c.open(req.url.split(host, 1)[1], method=req.method, data=req.post_data_buffer,
                              headers={k: v for k, v in req.headers.items() if k.lower() in ("accept", "content-type")})
            route.fulfill(status=r.status_code, body=r.data, headers={"Content-Type": r.headers.get("Content-Type", "text/html")})
        pg.route(host + "/**", answer)
        pg.route(host + "/team/tsd/time", lambda r: r.fulfill(json={"ok": False}))
        pg.clock.install(time=clock)
        pg.goto(host + url)
        pg.wait_for_timeout(500)
        pg.evaluate("""() => { const b = document.getElementById('track-bar');
            if (b) { b.hidden = false; b.classList.remove('off');
                     b.querySelector('[data-track-text]').textContent = 'Tracking on \u00b7 keep this screen on'; } }""")
        return pg

    def snap(self, pg, outs, full=False):
        pg.evaluate("""() => { const s = document.getElementById('tsd-sync');
            if (s) s.textContent = "Your phone's clock is right.";
            document.querySelectorAll('p, span, div').forEach(el => {
                if (el.children.length === 0 && /^Offline use (isn't available|needs a secure)/.test(el.textContent))
                    el.textContent = 'Saved for offline use \u2713'; });
            const b = document.getElementById('track-bar');
            if (b) { b.hidden = false; b.classList.remove('off');
                     b.querySelector('[data-track-text]').textContent = 'Tracking on \u00b7 keep this screen on'; } }""")
        for out in outs:
            out.parent.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(out), full_page=full)
        print("  ", ", ".join(str(o.relative_to(REPO)) for o in outs))

    def close(self):
        self.browser.close()
        self.pw.stop()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--chrome", help="a Chrome or Chromium to use instead of Playwright's own")
    ap.add_argument("--leaflet", help="a directory with leaflet.js and leaflet.css")
    ap.add_argument("--flat-tiles", action="store_true")
    ap.add_argument("--road-map", help="a road map file (mapmiles) for the Mileages from the map pictures; "
                                       "without one they're skipped")
    ap.add_argument("--only", choices=["markers", "trail", "area", "routes", "drive", "measure", "tsdlive", "start",
                                       "mapmiles", "registration"],
                    help="take only these pictures")
    args = ap.parse_args()
    tmp = pathlib.Path(tempfile.mkdtemp())
    app, bob, ann, rid, eid, tsd_eid = build(tmp)
    cam = Camera(app, args, tmp)
    if args.only == "mapmiles":
        map_mileages(app, bob, cam, args.road_map)
        cam.close()
        return
    if args.only == "registration":
        registration(app, bob, cam)
        cam.close()
        return
    if args.only in ("routes", "start"):
        route_guides(app, bob, cam, tsd_eid)
        if args.only == "start":
            getting_started(app, bob, cam)
            events_reuse(app, bob, cam, rid, eid)
        cam.close()
        return
    if args.only in ("markers", "trail", "area", "drive", "measure", "tsdlive"):
        {"markers": marker_rally, "trail": clue_trail, "area": event_area, "drive": drive_mode,
         "measure": measuring_shots, "tsdlive": tsd_live}[args.only](app, bob, cam)
        cam.close()
        return
    T, L = TUTORIAL, LIVE_DOCS
    import db

    def ev(url=""):
        return f"/events/{eid}{url}"

    def set_teams_seen(name, minutes):
        with app.app_context():
            db.run("UPDATE teams SET last_seen_at = datetime('now', ?) WHERE name = ?", f"-{minutes} minutes", name)

    print("Route and photo spots")
    cam.shoot(bob, f"/routes/{rid}/photo-spots/P1", [T / "photo-spots.png", L / "2c. Photo spots page (as built).png"],
              height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/photo-spots", [T / "photo-spots-phone.png"], width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/photo-spots/P1", [T / "photo-capture.png", L / "2b. Organizer phone, capture a photo spot.png"],
              width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/photo-spots/P1", [T / "photo-position.png"], width=390, height=844, full=False, wait=900,
              before=lambda pg: pg.evaluate("document.querySelector('.gpsbox').scrollIntoView({block: 'start'})"))
    cam.shoot(bob, "/editor?example=photo", [T / "photo-editor.png"], height=820, full=False)
    cam.shoot(bob, f"/routes/{rid}/paper/photos?title=Foothills+Photo+Rally&event_date=2027-03-14",
              [T / "photo-paper-sheet.png"], height=900, full=False)

    print("Draft")
    cam.shoot(bob, ev(), [T / "event-draft.png", L / "11. Event page, draft.png"])

    print("Open")
    bob.post(ev("/stage"), {"action": "forward"})
    bob.post(ev("/live"), {"self_signup": "until_live", "live_from": "09:30", "live_until": "14:00"})
    for name, car, extra in (("Course Crew", "1", {"prerun": "1"}), ("Gravel Travelers", "12", {"driver": "Dana", "navigator": "Sam"}),
                             ("Rally Rookies", "21", {}), ("Dust Devils", "5", {}), ("Map Readers", "7", {})):
        bob.post(ev("/teams"), dict(action="add", name=name, car_no=car, **extra))
    phones = {n: join(app, code_of(app, n)) for n in ("Course Crew", "Gravel Travelers", "Rally Rookies", "Dust Devils", "Map Readers")}
    mark(phones["Course Crew"], "Red barn", 38.93131, -121.05866)
    mark(phones["Course Crew"], "Water tower", 38.94055, -121.03530)
    with app.app_context():
        code = db.one("SELECT join_code FROM events WHERE id = ?", eid)["join_code"]
    newcomer = Client(app)
    cam.shoot(newcomer, "/join", [T / "phone-join.png", L / "3. Phone, join with a team code.png"], width=390, height=844, full=False)
    cam.shoot(newcomer, f"/join/{code_of(app, 'Map Readers')}", [T / "phone-join-confirm.png"], width=390, height=700, full=False)
    cam.shoot(newcomer, f"/signup/{code}", [T / "phone-signup.png", L / "3b. Phone, self sign-up.png"], width=390, height=844, full=False)
    newcomer.post(f"/signup/{code}", {"car_no": "23", "name": "Mapless", "driver": "Kim"})
    cam.shoot(newcomer, "/team/?new=1", [T / "phone-signed-up.png", L / "3c. Phone, signed up.png"], width=390, height=844, full=False)
    cam.shoot(phones["Gravel Travelers"], "/team/", [T / "phone-not-active.png", L / "15. Phone, before the event is active.png"],
              width=390, height=844, full=False)
    cam.shoot(bob, ev(), [T / "event-open.png", L / "12. Event page, open.png"])
    cam.shoot(bob, ev(), [L / "12b. Make the event active.png", T / "event-make-active.png"], full=False,
              before=lambda pg: pg.click("[data-open-dialog=make-active]"))
    cam.shoot(bob, ev(), [T / "event-teams.png"], clip="#teams")

    print("Active")
    bob.post(ev("/stage"), {"action": "forward", "tests": "delete"})
    bob.post(ev("/phase"), {"phase": "running"})
    phones["Mapless"] = newcomer
    gt, rr, dd, mr = (phones[n] for n in ("Gravel Travelers", "Rally Rookies", "Dust Devils", "Map Readers"))
    mark(gt, "Red barn", 38.93130, -121.05878)
    mark(gt, "Water tower", 38.94040, -121.03522)
    mark(gt, "Fish mailbox", 38.94622, -121.02097, late=True)
    mark(rr, "Red barn", 38.93160, -121.05860, acc=12)
    mark(rr, "Water tower", 38.94070, -121.03490)
    mark(dd, "Red barn", 38.93118, -121.05880)
    mark(newcomer, "Red barn", 38.93200, -121.05800, acc=30)
    with app.app_context():
        mr_id = db.one("SELECT id FROM teams WHERE name = 'Map Readers'")["id"]
    bob.post(ev("/board/checkin"), {"team_id": mr_id, "stop": "P1", "distance": "40", "note": "Phone battery died"})
    set_teams_seen("Dust Devils", 26)
    cam.shoot(bob, ev(), [T / "event-active.png", L / "13. Event page, active.png"])
    cam.shoot(bob, ev("/board"), [T / "board.png", L / "8b. Live board, photo rally (as built).png"], full=False, wait=900)
    cam.shoot(bob, ev("/board"), [T / "board-checkin.png"], full=False, wait=900,
              before=lambda pg: pg.click("#open-checkin"))
    cam.shoot(gt, "/team/", [T / "phone-list.png", L / "6. Phone, photo rally.png"], width=390, height=844, full=False)
    cam.shoot(gt, f"/team/stop/{tokens(gt)['Fish mailbox']}", [T / "phone-spot.png"], width=390, height=844, full=False)

    print("Scoring and closed")
    bob.post(ev("/phase"), {"phase": "scoring"})
    cam.shoot(bob, ev("/results"), [T / "results.png", L / "9b. Results, photo rally (as built).png"], height=900, full=False)
    cam.shoot(bob, ev("/results"), [T / "results-team.png"], full=False,
              before=lambda pg: pg.click('[data-open-dialog="team-spots-1"]'))
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(bob, ev(), [T / "event-closed.png", L / "14. Event page, closed.png"])
    cam.shoot(gt, "/team/results", [T / "phone-results.png"], width=390, height=844, full=False)

    print("A printed-only event (route management design)")
    bob.post(f"/events/{tsd_eid}/stage", {"action": "forward"})
    cam.shoot(bob, f"/events/{tsd_eid}", [ROUTE_DOCS / "5. Event page.png", T / "event-tsd.png"])
    qa_rally(app, bob, cam)
    poker_run(app, bob, cam)
    marker_rally(app, bob, cam)
    clue_trail(app, bob, cam)
    event_area(app, bob, cam)
    drive_mode(app, bob, cam)
    measuring_shots(app, bob, cam)
    tsd_live(app, bob, cam)
    route_guides(app, bob, cam, tsd_eid)
    getting_started(app, bob, cam)
    events_reuse(app, bob, cam, rid, eid)
    map_mileages(app, bob, cam, args.road_map)
    cam.close()


# ---------------------------------------------------------------- the Q&A rally

def question_tokens(phone):
    page = phone.get("/team/").data.decode()
    return list(dict.fromkeys(re.findall(r'/team/q/([0-9a-f]{16})', page)))


def answer(phone, n, text=None, photo=None):
    import base64
    body = {"question": question_tokens(phone)[n - 1], "client_uuid": str(uuid.uuid4())}
    if photo:
        body["photo"] = "data:image/jpeg;base64," + base64.b64encode(photo).decode()
    else:
        body["text"] = text
    r = phone.c.post("/team/answer", data=json.dumps(body), content_type="application/json")
    assert r.status_code == 200, r.data


def qa_rally(app, bob, cam):
    import db
    from examples import QA
    T, L = TUTORIAL, LIVE_DOCS
    print("Q&A rally")
    r = bob.post("/routes/new", {"title": "Gold Country Q&A Rally", "data": QA, "kind": "hunt", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Q&A Rally", "event_date": "2027-05-16"})
    with app.app_context():
        eid = db.one("SELECT id FROM events WHERE title = 'Gold Country Q&A Rally'")["id"]

    def ev(url=""):
        return f"/events/{eid}{url}"

    cam.shoot(bob, "/editor?example=qa", [T / "qa-editor.png"], height=820, full=False)
    # the Questions editor: question 2 gets a reference photo of the mill's sign, taken "at the place"
    q2 = {"text": "What year is on the mill's sign?", "qtype": "number", "number": "1887", "within": "1", "points": "3",
          "near": "@MILL", "then": "list", "lat": "38.9431", "lon": "-121.0313", "accuracy_m": "5", "samples": "9",
          "ref_photo": (io.BytesIO(spot_photo("sign")), "sign.jpg")}
    bob.post(f"/routes/{rid}/questions/Q2", q2, content_type="multipart/form-data")
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    cam.shoot(bob, f"/routes/{rid}/questions?q=Q2", [T / "qa-questions.png", L / "25b. Question editor on a computer (as built).png"],
              height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/paper/questions?title=Gold+Country+Q%26A+Rally&event_date=2027-05-16",
              [T / "qa-paper-sheet.png"], height=900, full=False)
    cam.shoot(bob, ev(), [T / "qa-print-list.png"], clip="#print",
              before=lambda pg: pg.evaluate("document.querySelector('#print').open = true"))
    cam.shoot(bob, f"/routes/{rid}/questions", [T / "qa-questions-phone.png", L / "20b. Phone, question editor list (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/questions?q=Q2", [T / "qa-question-phone.png", L / "21b. Phone, editing a question (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/questions?q=Q3", [T / "qa-picker.png", L / "22b. Phone, choosing the instruction (as built).png"],
              width=390, height=844, full=False, served=True,
              before=lambda pg: (pg.click("#near-btn"), pg.wait_for_timeout(400)))
    cam.shoot(bob, ev("/doc/participant/print"), [T / "qa-draft-sheet.png", L / "24b. Draft sheet with editor QR (as built).png"],
              width=900, height=560, full=False,
              before=lambda pg: pg.add_style_tag(content=".noprint{display:none!important}"))
    bob.post(ev("/stage"), {"action": "forward"})
    teams = (("Course Crew", "1", {"prerun": "1"}), ("Gravel Travelers", "12", {"driver": "Dana", "navigator": "Sam"}),
             ("Rally Rookies", "21", {}), ("Dust Devils", "5", {}), ("Map Readers", "7", {}))
    for name, car, extra in teams:
        bob.post(ev("/teams"), dict(action="add", name=name, car_no=car, **extra))
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _, _ in teams}
    crew = phones["Course Crew"]
    answer(crew, 1, "red")
    answer(crew, 2, "1887")
    answer(crew, 3, "Blue")
    with app.app_context():
        crew_id = db.one("SELECT id FROM teams WHERE name = 'Course Crew' AND event_id = ?", eid)["id"]
    cam.shoot(bob, ev(), [T / "qa-team-edit.png"], full=False,
              before=lambda pg: pg.click(f'[data-open-dialog="team-edit-{crew_id}"]'))

    bob.post(ev("/stage"), {"action": "forward", "tests": "delete"})
    bob.post(ev("/phase"), {"phase": "running"})
    gt, rr, dd, mr = (phones[n] for n in ("Gravel Travelers", "Rally Rookies", "Dust Devils", "Map Readers"))
    answer(gt, 1, "Maroon")
    answer(gt, 2, "1887")
    answer(gt, 3, "Blue")
    answer(gt, 4, photo=spot_photo("selfie"))
    answer(gt, 5, "A tiger")
    answer(rr, 1, "red")
    answer(rr, 2, "1889")
    answer(rr, 3, "Red")
    answer(rr, 4, photo=spot_photo("bridge"))
    answer(dd, 1, "brick red")
    answer(dd, 2, "1888")
    answer(dd, 5, "Go Tigers")
    answer(mr, 1, "Red")
    answer(mr, 3, "Blue")
    answer(mr, 5, "tiger")

    tok = question_tokens(gt)
    cam.shoot(gt, "/team/", [T / "qa-phone-list.png", L / "16b. Phone, Q&A questions (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(gt, f"/team/q/{tok[0]}", [T / "qa-phone-text.png", L / "17c. Phone, answering a question (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(gt, f"/team/q/{tok[2]}", [T / "qa-phone-choice.png"], width=390, height=844, full=False)
    cam.shoot(gt, f"/team/q/{tok[3]}", [T / "qa-phone-photo.png", L / "17d. Phone, photo proof (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, ev("/board"), [T / "qa-board.png", L / "8c. Live board, Q&A (as built).png"], full=False, wait=900,
              served=True, before=lambda pg: pg.locator("button.expander").nth(0).click())
    cam.shoot(bob, ev("/board"), [T / "qa-grade-popup.png"], full=False, wait=900, served=True,
              before=lambda pg: (pg.locator("#to-grade button", has_text="Q1").first.click(), pg.wait_for_timeout(600)))
    cam.shoot(bob, ev("/grading?q=Q1"), [T / "qa-grading.png", L / "18b. Q&A grading queue (as built).png"])
    cam.shoot(bob, ev("/grading?q=Q4"), [T / "qa-grading-photo.png"], height=760, full=False)

    bob.post(ev("/phase"), {"phase": "scoring"})
    with app.app_context():
        photos = [r["photo"] for r in db.all("SELECT photo FROM answers WHERE photo IS NOT NULL ORDER BY id")]
    for q, key, verdict in (("Q1", "brick red", "right"), ("Q5", "a tiger", "right"), ("Q5", "go tigers", "right"),
                            ("Q5", "tiger", "right"), ("Q4", "photo:" + photos[0], "right"),
                            ("Q4", "photo:" + photos[1], "wrong")):
        bob.post(ev("/grading/rule"), {"q": q, "key": key, "verdict": verdict})
    cam.shoot(bob, ev("/results"), [T / "qa-results.png", L / "19b. Q&A results (as built).png"], height=900, full=False)
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(gt, "/team/results", [T / "qa-phone-results.png"], width=390, height=844, full=False)



# ---------------------------------------------------------------- the poker run

# The cards each team gets, in the order they're dealt (the shoe is stacked to match, so the pictures
# are the same every time): a tie for 3rd between Gravel Travelers and Sidewinders, and Rally Rookies
# finishing with three stops missed.
POKER_DEALS = [("Gravel Travelers", "C1", "QH"), ("Gravel Travelers", "C2", "7S"), ("Gravel Travelers", "C3", "QC"),
               ("Map Readers", "C1", "AH"), ("Map Readers", "C2", "AD"), ("Map Readers", "C3", "AC"), ("Map Readers", "C4", "9S"),
               ("Map Readers", "C5", "9D"),
               ("Dust Devils", "C1", "8D"), ("Dust Devils", "C2", "8S"), ("Dust Devils", "C3", "8C"), ("Dust Devils", "C4", "3C"),
               ("Dust Devils", "C5", "3H"),
               ("Sidewinders", "C1", "QD"), ("Sidewinders", "C2", "QS"), ("Sidewinders", "C3", "7C"), ("Sidewinders", "C4", "4H"),
               ("Sidewinders", "C5", "2H"),
               ("Rally Rookies", "C1", "KS"), ("Rally Rookies", "C5", "10D"),
               ("Gravel Travelers", "C4", "4D"), ("Gravel Travelers", "C5", "2D")]
POKER_SPOTS = {"C1": (38.93124, -121.05871), "C2": (38.94310, -121.03130), "C3": (38.94610, -121.02090),
               "C4": (38.95882, -121.00188), "C5": (38.9658, -120.9902)}


def poker_run(app, bob, cam):
    import random
    import db
    import poker_deal
    import poker_hands
    from examples import POKER
    T, L = TUTORIAL, LIVE_DOCS
    print("Poker run")
    r = bob.post("/routes/new", {"title": "Foothills Poker Run", "data": POKER, "kind": "poker", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Foothills Poker Run", "event_date": "2027-06-12"})
    with app.app_context():
        eid = db.one("SELECT id FROM events WHERE title = 'Foothills Poker Run'")["id"]

    def ev(url=""):
        return f"/events/{eid}{url}"

    # C2 captured standing at the mill, so the editor shows a capture
    bob.post(f"/routes/{rid}/card-stops/C2", {"title": "Old mill", "details": "The red sign by the water wheel", "how": "auto",
                                              "shown": "1", "radius_ft": "150", "lat": "38.9431", "lon": "-121.0313",
                                              "accuracy_m": "4.2", "spread_m": "1.6", "samples": "21", "then": "list"})
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    cam.shoot(bob, "/editor?example=poker", [T / "poker-editor.png"], height=820, full=False)
    cam.shoot(bob, f"/routes/{rid}/card-stops/C2", [T / "poker-stops.png", L / "26b. Card stop editor on a computer (as built).png"],
              height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/card-stops", [T / "poker-stops-phone.png"], width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/paper/scorecard?title=Foothills+Poker+Run&event_date=2027-06-06",
              [T / "poker-paper-scorecard.png"], height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/card-stops/C2", [T / "poker-stop-phone.png", L / "26c. Phone, card stop editor (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, ev(), [T / "poker-rules.png", L / "33b. Poker rules (as built).png"], full=False, clip="#scoring",
              before=lambda pg: pg.evaluate("document.querySelector('#scoring').open = true"))

    bob.post(ev("/stage"), {"action": "forward"})
    teams = (("Gravel Travelers", "12"), ("Dust Devils", "5"), ("Map Readers", "7"), ("Sidewinders", "33"), ("Rally Rookies", "21"))
    for name, car in teams:
        bob.post(ev("/teams"), {"action": "add", "name": name, "car_no": car})
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
        tid = {r["name"]: r["id"] for r in db.all("SELECT name, id FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _ in teams}
    bob.post(ev("/stage"), {"action": "forward"})
    bob.post(ev("/phase"), {"phase": "running"})
    with app.app_context():                     # stack the shoe and the draw-off deck
        order = [c for _, _, c in POKER_DEALS]
        rest = [c for c in poker_hands.deck() if c not in order]
        random.Random(7).shuffle(rest)
        for i, c in enumerate(order + rest, 1):
            db.run("INSERT INTO poker_shoe (event_id, deck_key, seq, card) VALUES (?, 'main', ?, ?)", eid, i, c)
        for i, c in enumerate(["9C", "9H", "KS", "4H"], 1):
            db.run("INSERT INTO poker_shoe (event_id, deck_key, seq, card) VALUES (?, 'drawoff', ?, ?)", eid, i, c)

    clock = iter(range(len(POKER_DEALS), 0, -1))

    def deal(name, key):
        ago_s = next(clock) * 40                # each deal a little later than the one before
        with app.test_request_context():
            e = db.one("SELECT * FROM events WHERE id = ?", eid)
            t = db.one("SELECT * FROM teams WHERE id = ?", tid[name])
            lat, lon = POKER_SPOTS[key]
            source = {"C4": "mark", "C5": "staff"}.get(key, "auto")
            poker_deal.deal(e, t, key, source, lat=lat if key != "C5" else None, lon=lon if key != "C5" else None,
                            user_id=None, finish=False)
            db.run("INSERT OR IGNORE INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) "
                   "VALUES (?, ?, (CAST(strftime('%s','now') AS INTEGER) - ?) * 1000, ?, ?, 5, ?)",
                   eid, tid[name], ago_s, lat + 0.0003, lon + 0.0004, db.now())
            from flask import g
            g.pop("db").close()

    for name, key, _ in POKER_DEALS[:3]:
        deal(name, key)
    gt = phones["Gravel Travelers"]
    cam.shoot(gt, "/team/", [T / "poker-phone-hand.png", L / "27b. Phone, poker run (as built).png"],
              width=390, height=844, full=False)
    dealt = json.dumps({"dealt": [{"id": 99, "title": "Water tower", "card": "QC", "name": "queen of clubs"}]})
    cam.shoot(gt, "/team/", [T / "poker-phone-dealt.png", L / "28b. Phone, card dealt (as built).png"], width=390, height=844,
              full=False, served=True, wait=900,
              before=lambda pg: (pg.evaluate("localStorage.setItem('poker-seen-' + document.getElementById('play-config')"
                                            ".dataset.team, '[]')"),
                                 pg.evaluate(f"document.dispatchEvent(new CustomEvent('run-fixes-sent', {{detail: {dealt}}}))"),
                                 pg.wait_for_timeout(500)))
    tok = re.findall(r'/team/stop/([0-9a-f]{16})', gt.get("/team/").data.decode())[0]
    cam.shoot(gt, f"/team/stop/{tok}", [T / "poker-phone-imhere.png"], width=390, height=844, full=False)
    for name, key, _ in POKER_DEALS[3:20]:
        deal(name, key)
    cam.shoot(bob, ev("/staffed/C5"), [T / "poker-staffed.png", L / "30b. Phone, staffed stop (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, ev("/stop-codes"), [T / "poker-codes.png"], height=760, full=False)
    cam.shoot(bob, ev("/board"), [T / "poker-board.png", L / "31b. Live board, poker run (as built).png"], full=False,
              wait=900, served=True)
    cam.shoot(bob, ev(f"/poker/team/{tid['Rally Rookies']}"), [T / "poker-deal-missed.png"], height=700, full=False)
    for name, key, _ in POKER_DEALS[20:]:
        deal(name, key)
    bob.post(ev("/phase"), {"phase": "scoring"})
    bob.post(ev("/results/tie"), {"tie": "0", "action": "draw"})
    cam.shoot(bob, ev("/results"), [T / "poker-results.png", L / "32b. Results, poker run (as built).png"], height=1000, full=False)
    bob.post(ev("/results/tie"), {"tie": "0", "action": "draw"})
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(gt, "/team/results", [T / "poker-phone-results.png"], width=390, height=844, full=False)



# ---------------------------------------------------------------- the course marker rally

# Which markers each team finds, in order. Gravel Travelers make no mistakes; Dust Devils and Map
# Readers each take one wrong road (tied for 2nd); Sidewinders miss CM 6; Rally Rookies' phone dies
# after CM 7, and CM 8 is awarded by hand.
MARKER_FINDS = [("Gravel Travelers", "M1"), ("Gravel Travelers", "M3"), ("Gravel Travelers", "M5"),
                ("Dust Devils", "M1"), ("Dust Devils", "M2"), ("Dust Devils", "M3"), ("Dust Devils", "M5"),
                ("Map Readers", "M1"), ("Map Readers", "M3"), ("Map Readers", "M4"), ("Map Readers", "M5"),
                ("Sidewinders", "M1"), ("Sidewinders", "M2"), ("Sidewinders", "M3"), ("Sidewinders", "M4"),
                ("Rally Rookies", "M1"), ("Rally Rookies", "M3"), ("Rally Rookies", "M5"), ("Rally Rookies", "M7"),
                ("Dust Devils", "M6"), ("Map Readers", "M6"), ("Sidewinders", "M5"),
                ("Gravel Travelers", "M6"), ("Gravel Travelers", "M8"), ("Dust Devils", "M8"), ("Map Readers", "M8"),
                ("Sidewinders", "M8")]


def marker_rally(app, bob, cam):
    import uuid
    import db
    import markers_play
    import stops as fmt
    from examples import MARKERS
    T, L = TUTORIAL, LIVE_DOCS
    print("Course marker rally")
    where = {}
    for line in MARKERS.split("[STOPS]")[1].splitlines():
        f = [x.strip() for x in line.split("|")]
        if len(f) > 2 and f[1] == "marker" and not f[0].startswith("#"):
            where[f[0]] = tuple(float(v) for v in f[2].split(","))
    r = bob.post("/routes/new", {"title": "Gold Country Markers", "data": MARKERS, "kind": "markers", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Markers", "event_date": "2027-06-19"})
    with app.app_context():
        eid = db.one("SELECT id FROM events WHERE title = 'Gold Country Markers'")["id"]

    def ev(url=""):
        return f"/events/{eid}{url}"

    # CM 4 captured standing on Mill Rd, so the editor shows a capture
    bob.post(f"/routes/{rid}/markers/M4", {"title": "CM 4", "details": "", "kind": "off", "points": "-3", "branch": "Mill Rd",
                                           "radius_ft": "100", "dir_mode": "set", "direction": "315", "lat": "38.9445",
                                           "lon": "-121.0346", "accuracy_m": "3.8", "spread_m": "1.2", "samples": "24",
                                           "then": "list"})
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    cam.shoot(bob, "/editor?example=markers", [T / "markers-editor.png"], height=820, full=False)
    cam.shoot(bob, f"/routes/{rid}/markers/M4", [T / "markers-stops.png", L / "34b. Markers editor on a computer (as built).png"],
              height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/markers", [T / "markers-list-phone.png"], width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/markers/M4", [T / "markers-marker-phone.png", L / "34c. Phone, marker editor (as built).png"],
              width=390, height=844, full=False, wait=900,
              before=lambda pg: pg.evaluate("document.querySelector('[name=kind]').closest('fieldset').scrollIntoView({block: 'start'})"))
    cam.shoot(bob, ev(), [T / "markers-rules.png", L / "39b. Marker rules (as built).png"], full=False, clip="#scoring",
              before=lambda pg: pg.evaluate("document.querySelector('#scoring').open = true"))

    bob.post(ev("/stage"), {"action": "forward"})
    teams = (("Gravel Travelers", "12"), ("Dust Devils", "5"), ("Map Readers", "7"), ("Sidewinders", "33"), ("Rally Rookies", "21"))
    for name, car in teams:
        bob.post(ev("/teams"), {"action": "add", "name": name, "car_no": car})
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
        tid = {r["name"]: r["id"] for r in db.all("SELECT name, id FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _ in teams}
    bob.post(ev("/stage"), {"action": "forward"})
    bob.post(ev("/phase"), {"phase": "running"})
    clock = iter(range(len(MARKER_FINDS) + 2, 0, -1))

    def find(name, key):
        ago_s = next(clock) * 10                # each find a little later than the one before
        lat, lon = where[key]
        with app.test_request_context():
            e = db.one("SELECT * FROM events WHERE id = ?", eid)
            t = db.one("SELECT * FROM teams WHERE id = ?", tid[name])
            at = db.one("SELECT datetime('now', ?) AS t", f"-{ago_s} seconds")["t"]
            cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, client_ts, "
                         "server_ts, client_uuid, note) VALUES (?, ?, ?, ?, ?, 5, 2, 'auto', ?, ?, ?, 'came within 9 m')",
                         eid, t["id"], key, lat, lon, at.replace(" ", "T") + "Z", at, f"auto:{t['id']}:{key}")
            markers_play.award(e, t, key, cid)
            db.run("INSERT OR IGNORE INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) "
                   "VALUES (?, ?, (CAST(strftime('%s','now') AS INTEGER) - ?) * 1000, ?, ?, 5, ?)",
                   eid, t["id"], ago_s, lat + 0.0002, lon + 0.0003, db.now())
            from flask import g
            g.pop("db").close()

    for name, key in MARKER_FINDS[:3]:
        find(name, key)
    gt = phones["Gravel Travelers"]
    cam.shoot(gt, "/team/", [T / "markers-phone-found.png", L / "35b. Phone, course marker rally (as built).png"],
              width=390, height=844, full=False)
    found = json.dumps({"dealt": [{"id": 999, "kind": "marker", "title": "CM 5", "message": "Halfway there", "points": None}]})
    cam.shoot(gt, "/team/", [T / "markers-phone-marker.png", L / "36b. Phone, marker found (as built).png"], width=390,
              height=844, full=False, served=True, wait=1200,
              before=lambda pg: (pg.wait_for_timeout(600),
                                 pg.evaluate(f"document.dispatchEvent(new CustomEvent('run-fixes-sent', {{detail: {found}}}))"),
                                 pg.wait_for_timeout(500)))
    for name, key in MARKER_FINDS[3:22]:
        find(name, key)
    cam.shoot(bob, ev("/board"), [T / "markers-board.png", L / "37b. Live board, course marker rally (as built).png"],
              full=False, wait=900, served=True)
    for name, key in MARKER_FINDS[22:]:
        find(name, key)
    rr = f"/markers/team/{tid['Rally Rookies']}"
    cam.shoot(bob, ev(rr), [T / "markers-by-hand.png"], height=760, full=False,
              before=lambda pg: (pg.check("input[name=stop][value=M8]"),
                                 pg.fill("#award-form label.f input[name=reason]", "Phone battery died after CM 7; seen at the finish")))
    bob.post(ev(rr), {"stop": ["M8"], "reason": "Phone battery died after CM 7; seen at the finish"})
    bob.post(ev("/phase"), {"phase": "scoring"})
    cam.shoot(bob, ev("/results"), [T / "markers-results.png", L / "38b. Results, course marker rally (as built).png"],
              height=1180, full=False)
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(gt, "/team/results", [T / "markers-phone-results.png"], width=390, height=844, full=False)



# ---------------------------------------------------------------- the clue trail

# What happens, minutes before the pictures are taken, in order. "find" finds the team's current
# place (with the button and its check question, or automatically for an automatic place).
# Gravel Travelers find every place without help; Dust Devils need a hint; Map Readers ask the way
# to the finish; Sidewinders are stuck on one clue and use the map; Rally Rookies' phone dies.
TRAIL_PLAY = [(120, "Gravel Travelers", "start"), (118, "Dust Devils", "start"), (116, "Map Readers", "start"),
              (114, "Sidewinders", "start"), (112, "Rally Rookies", "start"),
              (100, "Gravel Travelers", "find"), (99, "Rally Rookies", "find"), (97, "Dust Devils", "find"),
              (94, "Map Readers", "find"), (90, "Sidewinders", "find"), (86, "Dust Devils", "hint"),
              (84, "Gravel Travelers", "find"), (80, "Rally Rookies", "find"), (75, "Dust Devils", "find"),
              (70, "Map Readers", "find"), (68, "Gravel Travelers", "find"), (60, "Sidewinders", "map"),
              (58, "Dust Devils", "find"), (54, "Gravel Travelers", "find"), (50, "Map Readers", "lost"),
              (44, "Dust Devils", "find"), (40, "Gravel Travelers", "find"), (30, "Dust Devils", "find"),
              (4, "Sidewinders", "fix"), (3, "Map Readers", "fix")]
# the pictures taken along the way: (after this many steps, what)
TRAIL_ANSWERS = {"P2": "1891", "P4": "6"}


def clue_trail(app, bob, cam):
    import db
    import positions
    import trail_play
    from examples import TRAIL
    T, L = TUTORIAL, LIVE_DOCS
    print("Clue trail")
    where = {}
    for line in TRAIL.split("[STOPS]")[1].splitlines():
        f = [x.strip() for x in line.split("|")]
        if len(f) > 2 and f[1] == "place" and not f[0].startswith("#"):
            where[f[0]] = tuple(float(v) for v in f[2].split(","))
    r = bob.post("/routes/new", {"title": "Old Auburn Clue Trail", "data": TRAIL, "kind": "trail", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    with app.test_request_context():             # the clue photos, and the mill's sign shown once it's found
        vid = db.one("SELECT current_version_id AS v FROM routes WHERE id = ?", rid)["v"]
        for key, col, kind in (("P2", "photo", "tower"), ("P4", "photo", "barn"), ("P5", "photo", "bridge"),
                               ("P3", "story_photo", "sign")):
            db.run(f"UPDATE route_stops SET {col} = ? WHERE route_version_id = ? AND stop_key = ?",
                   positions.save_photo(spot_photo(kind)), vid, key)
        from flask import g
        g.pop("db").close()
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Old Auburn Clue Trail", "event_date": "2027-09-18"})
    with app.app_context():
        eid = db.one("SELECT id FROM events WHERE title = 'Old Auburn Clue Trail'")["id"]

    def ev(url=""):
        return f"/events/{eid}{url}"

    cam.shoot(bob, "/editor?example=trail", [T / "trail-editor.png"], height=820, full=False)
    cam.shoot(bob, f"/routes/{rid}/places/P2", [T / "trail-places.png"], height=900, full=False)
    cam.shoot(bob, f"/routes/{rid}/places", [T / "trail-list-phone.png"], width=390, height=844, full=False)
    cam.shoot(bob, f"/routes/{rid}/places/P2", [T / "trail-place-phone.png", L / "40b. Phone, place editor (as built).png"],
              width=390, height=844, full=False, wait=900,
              before=lambda pg: pg.evaluate("document.querySelector('[name=story]').scrollIntoView({block: 'center'})"))
    cam.shoot(bob, ev(), [T / "trail-rules.png", L / "45b. Clue trail rules (as built).png"], full=False, clip="#scoring",
              before=lambda pg: pg.evaluate("document.querySelector('#scoring').open = true"))

    bob.post(ev("/stage"), {"action": "forward"})
    teams = (("Gravel Travelers", "12"), ("Dust Devils", "5"), ("Map Readers", "7"), ("Sidewinders", "33"), ("Rally Rookies", "21"))
    for name, car in teams:
        bob.post(ev("/teams"), {"action": "add", "name": name, "car_no": car})
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
        tid = {r["name"]: r["id"] for r in db.all("SELECT name, id FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _ in teams}
    bob.post(ev("/stage"), {"action": "forward"})
    bob.post(ev("/phase"), {"phase": "running"})

    def act(ago, name, what):
        with app.test_request_context():
            e = db.one("SELECT * FROM events WHERE id = ?", eid)
            t = db.one("SELECT * FROM teams WHERE id = ?", tid[name])
            at = db.one("SELECT datetime('now', ?) AS t", f"-{ago} minutes")["t"]
            if what == "start":
                trail_play.start(e, t)
                db.run("UPDATE trail_teams SET started_at = ? WHERE team_id = ?", at, t["id"])
            elif what in ("hint", "map"):
                trail_play.ask_help(e, t, what)
            elif what == "fix":                  # a recent position, some way from the place it's looking for
                v = trail_play.view(e, t)
                lat, lon = where[(v["current"] or v["order"][-1]).key.upper()]
                lat, lon = lat - 0.0031, lon + 0.0042
            elif what == "lost":
                trail_play.lost(e, t)
                db.run("UPDATE trail_teams SET ended_at = ? WHERE team_id = ?", at, t["id"])
            else:
                cur = trail_play.view(e, t)["current"]
                key = cur.key.upper()
                lat, lon = where[key]
                ts = at.replace(" ", "T") + "Z"
                if cur.found == "auto":
                    cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, "
                                 "client_ts, server_ts, client_uuid, note) VALUES (?, ?, ?, ?, ?, 5, 2, 'auto', ?, ?, ?, "
                                 "'came within 11 m')", eid, t["id"], key, lat, lon, ts, at, f"auto:{t['id']}:{key}")
                    trail_play.auto_found(e, t, key, cid)
                else:
                    got = trail_play.claim(e, t, lat, lon, 5, TRAIL_ANSWERS.get(key), ts, str(uuid.uuid4()))
                    assert got["status"] == "found", (name, key, got)
                db.run("UPDATE awards SET created_at = ? WHERE team_id = ? AND stop_key = ?", at, t["id"], key)
            if what in ("find", "fix"):
                db.run("INSERT OR IGNORE INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) "
                   "VALUES (?, ?, (CAST(strftime('%s','now') AS INTEGER) - ?) * 1000, ?, ?, 5, ?)",
                       eid, t["id"], ago * 60 - 30, lat + 0.0002, lon + 0.0003, db.now())
            from flask import g
            g.pop("db").close()

    gt, dd = phones["Gravel Travelers"], phones["Dust Devils"]
    for i, step in enumerate(TRAIL_PLAY):
        act(*step)
        if i == 4:
            cam.shoot(gt, "/team/", [T / "trail-phone-clue.png", L / "41b. Phone, clue trail, the current clue (as built).png"],
                      width=390, height=844, full=False)
        if i == 5:
            cam.shoot(gt, "/team/", [T / "trail-phone-found.png", L / "43b. Phone, place found and the next clue (as built).png"],
                      width=390, height=844, full=True)
        if i == 10:
            cam.shoot(dd, "/team/", [T / "trail-phone-hint.png"], width=390, height=844, full=False, wait=600,
                      before=lambda pg: pg.evaluate("[...document.querySelectorAll('.tr-warn b')].find(b => b.textContent == 'Hint:')"
                                                    ".scrollIntoView({block: 'center'})"))
    cam.shoot(gt, "/team/", [T / "trail-phone-finished.png", L / "44b. Phone, finished (as built).png"],
              width=390, height=844, full=False)
    cam.shoot(bob, ev("/board"), [T / "trail-board.png", L / "46b. Live board, clue trail (as built).png"],
              full=False, wait=900, served=True)
    rr = f"/trail/team/{tid['Rally Rookies']}"
    reason = "Phone battery died; their photo at the bridge shows they found it"
    cam.shoot(bob, ev(rr), [T / "trail-by-hand.png"], height=720, full=False,
              before=lambda pg: pg.fill("details[open] input[name=reason]", reason))
    with app.app_context():
        st = db.one("SELECT order_json FROM trail_teams WHERE team_id = ?", tid["Rally Rookies"])
        done = {r["stop_key"] for r in db.all("SELECT stop_key FROM awards WHERE team_id = ?", tid["Rally Rookies"])}
    nxt = next(k for k in json.loads(st["order_json"])[1:] if k not in done)
    bob.post(ev(rr), {"key": nxt, "reason": reason})
    bob.post(ev("/phase"), {"phase": "scoring"})
    cam.shoot(bob, ev("/results"), [T / "trail-results.png", L / "47b. Results, clue trail (as built).png"],
              height=1100, full=False)
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(dd, "/team/results", [T / "trail-phone-results.png"], width=390, height=844, full=False)



# ---------------------------------------------------------------- a TSD rally timed by CarRallys

def tsd_live(app, bob, cam):
    """A TSD rally timed by CarRallys (1.3.0), from the Gold Country Loop example: the Checkpoints page, club
    classes, the event's Timing and scoring, one car driven on a phone with a fake clock and GPS (a time check at
    the start, its out time, a checkpoint, an off-course checkpoint, a NEXTMIN out, the log), the other cars'
    times seeded, the live board, a time set by hand, a checkpoint thrown out, the results and a team's results."""
    import datetime as dt
    import db
    import tsd_timing
    from examples import TSDLIVE
    T, L = TUTORIAL, LIVE_DOCS
    print("TSD timed by CarRallys")
    r = bob.post("/routes/new", {"title": "Gold Country Loop", "data": TSDLIVE, "kind": "tsd", "visibility": "private",
                                 "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    cam.shoot(bob, "/editor?example=tsdlive", [T / "tsdlive-editor.png"], height=820, full=False)
    bob.post(f"/routes/{rid}/checkpoints/9", {"kind": "last", "message": "Nice driving. Next: watch for the red barn.",
                                             "lat": "38.94057", "lon": "-121.06", "radius_ft": "150", "dir_mode": "set", "direction": "0"})
    bob.post(f"/routes/{rid}/checkpoints/save", {"action": "save"})
    cam.shoot(bob, f"/routes/{rid}/checkpoints/9", [T / "tsdlive-checkpoints.png"], height=900, full=False, wait=900, served=True)
    cam.shoot(bob, f"/routes/{rid}/checkpoints/9", [T / "tsdlive-checkpoints-phone.png"], width=390, height=844, full=False, wait=900,
              served=True, before=lambda pg: pg.evaluate("document.querySelector('#rad-l').scrollIntoView({block: 'start'})"))
    with app.app_context():
        slug = db.one("SELECT slug FROM clubs WHERE id = 1")["slug"]
    for name in ("Equipped", "Unequipped", "Novice"):
        bob.post(f"/clubs/{slug}/classes", {"action": "add", "name": name})
    cam.shoot(bob, f"/clubs/{slug}", [T / "tsdlive-classes.png"], clip="#classes")
    with app.app_context():
        cls = {r["name"]: r["id"] for r in db.all("SELECT id, name FROM club_classes")}
    day = "2027-10-16"
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Loop", "event_date": day,
                             "start_time": "09:30:00"})
    with app.app_context():
        eid = db.one("SELECT MAX(id) AS id FROM events WHERE title = 'Gold Country Loop'")["id"]

    def ev(url=""):
        return f"/events/{eid}{url}"

    bob.post(ev("/timing"), {"action": "switch", "timing": "app"})
    cam.shoot(bob, ev(), [T / "tsdlive-timing.png", L / "63b. TSD event, timing and scoring (as built).png"], clip="#timing",
              before=lambda pg: pg.evaluate("document.querySelector('#timing').open = true"))
    bob.post(ev("/stage"), {"action": "forward"})
    teams = (("Map Readers", 7, "Equipped"), ("Gravel Travelers", 12, "Equipped"), ("Dust Devils", 5, "Equipped"),
             ("Rally Rookies", 21, "Novice"), ("Sidewinders", 33, "Unequipped"))
    for name, car, c in teams:
        bob.post(ev("/teams"), {"action": "add", "name": name, "car_no": str(car), "class_id": str(cls[c])})
    with app.app_context():
        tid = {r["name"]: r["id"] for r in db.all("SELECT id, name FROM teams WHERE event_id = ?", eid)}
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _, _ in teams}
    cam.shoot(phones["Sidewinders"], "/team/", [T / "tsdlive-phone-waiting.png"], width=390, height=844, full=False)

    # a pre-run team's test run, at 13:40 instead of its time on the day: Start when ready, then its out time
    bob.post(ev("/teams"), {"action": "add", "name": "Course Crew", "car_no": "99", "prerun": "1", "class_id": str(cls["Novice"])})
    with app.app_context():
        crew = db.one("SELECT * FROM teams WHERE event_id = ? AND name = 'Course Crew'", eid)
    crew_phone = join(app, crew["join_code"])
    segs0, _ = tsd_timing.timed_route(TSDLIVE, 9 * 3600 + 30 * 60)
    out1 = next(r for sg in segs0 for r in sg.rows if r.is_out).where
    t0 = dt.datetime.fromisoformat(day).replace(hour=13, minute=40, second=20, tzinfo=dt.timezone(dt.timedelta(hours=-7)))
    tp = cam.timed_phone(crew_phone, "/team/", t0, (out1[0] - 60 / 111320, out1[1]))
    tp.context.set_geolocation({"latitude": out1[0] - 60 / 111320, "longitude": out1[1], "accuracy": 5})
    tp.clock.run_for(2000)
    tp.wait_for_timeout(300)
    cam.snap(tp, [T / "tsdlive-phone-test-ready.png", L / "72b. Phone, TSD test run, start when ready (as built).png"])
    tp.get_by_role("button", name="Start when ready").click()
    tp.wait_for_timeout(400)
    tp.clock.run_for(9000)
    tp.wait_for_timeout(300)
    cam.snap(tp, [T / "tsdlive-phone-test-countdown.png", L / "73b. Phone, TSD test run, countdown (as built).png"])
    tp.context.close()
    with app.app_context():                             # the test run done with, the crew isn't in the results
        db.run("DELETE FROM teams WHERE id = ?", crew["id"])
    bob.post(ev("/stage"), {"action": "forward"})
    bob.post(ev("/phase"), {"phase": "running"})

    segs, _ = tsd_timing.timed_route(TSDLIVE, 9 * 3600 + 30 * 60)          # the event's car zero time, 09:30
    rows = {r.line_no: r for s in segs for r in s.rows}
    where = {n: r.where for n, r in rows.items() if r.where}
    TC, OUT1, CP1, CP2, CP3, OUT2, CP4 = 2, 6, 9, 11, 13, 14, 16
    pdt = dt.timezone(dt.timedelta(hours=-7))
    base = dt.datetime.fromisoformat(day).replace(tzinfo=pdt)
    sec = lambda d: (d - base).total_seconds()                                    # noqa: E731
    M = 1 / 111320                                                                # a meter of latitude

    # Sidewinders (car 33), driven on its phone: out at 10:23:00
    car = 33
    clock = {"t": base + dt.timedelta(hours=10, minutes=20, seconds=30)}
    pg = cam.timed_phone(phones["Sidewinders"], "/team/", clock["t"], (where[TC][0] - 300 * M, where[TC][1]))

    def at(lat, lon, secs=1.0):
        pg.context.set_geolocation({"latitude": lat, "longitude": lon, "accuracy": 5})
        pg.clock.run_for(int(secs * 1000))
        clock["t"] += dt.timedelta(seconds=secs)
        pg.wait_for_timeout(120)

    def until(t, lat, lon):
        at(lat, lon, max(1.0, sec(base) + t - sec(clock["t"])))

    def through(line, when, east=0.0):
        """Drive north through a checkpoint at 10 m/s, closest to it at `when` (clock seconds)."""
        lat, lon = where[line]
        until(when - 10, lat - 100 * M, lon + east * M)
        for k in range(-9, 8):
            at(lat + k * 10 * M, lon + east * M)

    def ok():
        if pg.is_visible("#tsd-hit"):
            pg.locator("#tsd-hit button").click()
            pg.wait_for_timeout(150)

    at(where[TC][0] - 10 * M, where[TC][1], 2)                                    # parked at the start's time check
    for _ in range(10):
        at(where[TC][0] - 10 * M, where[TC][1])
    cam.snap(pg, [T / "tsdlive-phone-tc.png"])
    ok()
    at(where[OUT1][0] - 400 * M, where[OUT1][1], 20)
    for k in range(-30, 1, 10):
        at(where[OUT1][0] + k * M, where[OUT1][1])
    for _ in range(6):
        at(where[OUT1][0], where[OUT1][1])
    until(10 * 3600 + 22 * 60 + 18, *where[OUT1])
    cam.snap(pg, [T / "tsdlive-phone-out.png", L / "65b. Phone, TSD out point (as built).png"])
    due = tsd_timing.due_times(segs, car, {}, {})
    through(CP1, due[CP1] - 2)                                                  # the steps take a few seconds
    pg.wait_for_timeout(300)
    cam.snap(pg, [T / "tsdlive-phone-cp.png", L / "66b. Phone, TSD checkpoint result (as built).png"])
    ok()
    through(CP2, due[CP1] + 140)
    pg.wait_for_timeout(300)
    cam.snap(pg, [T / "tsdlive-phone-offcourse.png", L / "70b. Phone, TSD off-course checkpoint (as built).png"])
    ok()
    through(CP3, due[CP3] - 7)
    ok()
    arrive = due[CP3] + 95
    lat, lon = where[OUT2]
    until(arrive - 6, lat - 60 * M, lon)
    for k in range(-50, 1, 10):
        at(lat + k * M, lon)
    for _ in range(8):
        at(lat, lon)
    pg.wait_for_timeout(600)
    pg.clock.run_for(500)
    cam.snap(pg, [T / "tsdlive-phone-nextmin.png"])
    with app.app_context():
        out2 = db.one("SELECT out FROM tsd_outs WHERE team_id = ?", tid["Sidewinders"])
    out2 = out2["out"] if out2 else None
    if out2:
        due = tsd_timing.due_times(segs, car, {OUT2: out2}, {})
        through(CP4, due[CP4] - 10)
        ok()
    pg.clock.run_for(11000)
    pg.wait_for_timeout(800)
    cam.snap(pg, [T / "tsdlive-phone-log.png", L / "64b. Phone, TSD running (as built).png"], full=True)
    pg.context.close()

    # the other cars' times: (CP 1, CP 3, CP 4) seconds off; None: not there yet
    seeded = {"Map Readers": (0, 1, 0), "Gravel Travelers": (1, 0, None), "Dust Devils": (3, 0, 0),
              "Rally Rookies": (-41, None, None)}
    with app.app_context():
        for name, offs in seeded.items():
            t = db.one("SELECT * FROM teams WHERE id = ?", tid[name])
            outs, passed = {}, {}
            for line, off in zip((CP1, CP3, CP4), offs):
                d = tsd_timing.due_times(segs, t["car_no"], outs, passed)[line]
                if off is None:
                    break
                passed[line] = d + off
                db.run("INSERT INTO tsd_times (event_id, team_id, line, kind, at, source, evidence, created_at) "
                       "VALUES (?, ?, ?, 'cp', ?, 'gps', '[]', ?)", eid, t["id"], line, d + off, db.now())
                lat, lon = where[line]
                fix_at = int((base.timestamp() + d + off) * 1000)
                db.run("INSERT INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) "
                       "VALUES (?, ?, ?, ?, ?, 5, ?)", eid, t["id"], fix_at, lat + 0.0004, lon, db.now())
                if line == CP3:                          # on to the Fire Station, out at the next free minute
                    arrived = d + off + 95
                    taken = [r["out"] for r in db.all("SELECT out FROM tsd_outs WHERE event_id = ? AND line = ?", eid, OUT2)]
                    o = tsd_timing.nextmin_out(arrived, 30, taken)
                    db.run("INSERT INTO tsd_outs (event_id, team_id, line, arrived, out, source, created_at) "
                           "VALUES (?, ?, ?, ?, ?, 'server', ?)", eid, t["id"], OUT2, arrived, o, db.now())
                    outs[OUT2] = o
        # where each phone was last heard, a minute or two ago (Rally Rookies' 9 minutes ago, near CP 1)
        db.run("DELETE FROM track_fixes WHERE event_id = ?", eid)
        now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
        last = {"Map Readers": (where[CP4][0] + 0.0050, where[CP4][1] + 0.0060, 1),
                "Dust Devils": (where[CP4][0] + 0.0060, where[CP4][1] - 0.0070, 2),
                "Gravel Travelers": ((where[CP3][0] + where[OUT2][0]) / 2, where[CP3][1] + 0.0004, 1),
                "Rally Rookies": (where[CP1][0] + 0.0020, where[CP1][1] - 0.0006, 9),
                "Sidewinders": (where[CP4][0] - 0.0040, where[CP4][1] - 0.0003, 0)}
        for name, (lat, lon, ago) in last.items():
            db.run("INSERT INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) VALUES (?, ?, ?, ?, ?, 5, ?)",
                   eid, tid[name], now_ms - ago * 60000 - 20000, lat, lon, db.now())
        db.run("UPDATE teams SET joined_at = datetime('now', '-90 minutes'), last_seen_at = datetime('now') WHERE event_id = ?", eid)
        # Gravel Travelers' phone lost GPS in the canyon around CP 4: a fix before it and one after, this morning
        from zoneinfo import ZoneInfo
        la = dt.datetime.now(ZoneInfo("America/Los_Angeles")).replace(hour=0, minute=0, second=0, microsecond=0)
        for mins, back in ((16 * 60 + 9, 0.0080), (20 * 60 + 47, -0.0062), (24 * 60 + 30, -0.0150)):
            db.run("INSERT INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, server_ts) VALUES (?, ?, ?, ?, ?, 6, ?)",
                   eid, tid["Gravel Travelers"], int((la + dt.timedelta(hours=10, seconds=mins)).timestamp() * 1000),
                   where[CP4][0] - back, where[CP4][1], db.now())
    cam.shoot(bob, ev("/board"), [T / "tsdlive-board.png", L / "67b. Live board, TSD (as built).png"], full=False, wait=900, served=True)

    gt = tid["Gravel Travelers"]
    with app.app_context():
        t = db.one("SELECT * FROM teams WHERE id = ?", gt)
        times = {r["line"]: r["at"] for r in db.all("SELECT line, at FROM tsd_times WHERE team_id = ?", gt)}
        outs = {r["line"]: r["out"] for r in db.all("SELECT line, out FROM tsd_outs WHERE team_id = ?", gt)}
        hand = int(tsd_timing.due_times(segs, t["car_no"], outs, times)[CP4] + 2)
    hms = f"{hand // 3600:02d}:{hand // 60 % 60:02d}:{hand % 60:02d}"
    reason = f"Phone lost GPS in the canyon; worker's sheet: {hms}"
    cam.shoot(bob, ev(f"/tsd/team/{gt}?line={CP4}"), [T / "tsdlive-set-by-hand.png", L / "69b. A team's TSD times, set by hand (as built).png"],
              height=760, full=False, served=True,
              before=lambda pg: (pg.fill("#at", hms), pg.fill("#reason", reason)))
    bob.post(ev(f"/tsd/team/{gt}/set"), {"line": CP4, "at": hms, "reason": reason, "action": "set"})
    cam.shoot(bob, ev("/tsd/positions"), [T / "tsdlive-positions.png"], height=1000, full=False, served=True)
    bob.post(ev("/phase"), {"phase": "scoring"})
    bob.post(ev("/tsd/throw"), {"line": CP2, "action": "throw",
                                "reason": "The Mill Rd sign was down, so cars couldn't tell it was the wrong road"})
    cam.shoot(bob, ev("/results"), [T / "tsdlive-results.png", L / "68b. Results, TSD (as built).png"], height=1000, full=False)
    cam.shoot(bob, ev("/results?class=all"), [T / "tsdlive-results-all.png"], height=560, full=False)
    bob.post(ev("/stage"), {"action": "forward"})
    cam.shoot(phones["Sidewinders"], "/team/results", [T / "tsdlive-phone-results.png"], width=390, height=844, full=False)


# ---------------------------------------------------------------- the event area

def event_area(app, bob, cam):
    """The photo rally example with an event area: the event page's section, a phone outside it,
    and the live board with that team flagged."""
    import time

    import db
    from examples import EXAMPLES
    T = TUTORIAL
    print("Event area")
    r = bob.post("/routes/new", {"title": "Foothills Photo Rally (area)", "data": EXAMPLES["photo"]["text"], "kind": "photo",
                                 "visibility": "private", "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Foothills Photo Rally", "event_date": "2027-04-17"})
    with app.app_context():
        eid = db.one("SELECT id FROM events ORDER BY id DESC LIMIT 1")["id"]
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "1"})
    cam.shoot(bob, f"/events/{eid}", [T / "area-section.png"], full=False, clip="#area", wait=900,
              before=lambda pg: pg.evaluate("document.querySelector('#area').open = true"))
    bob.post(f"/events/{eid}/stage", {"action": "forward"})
    teams = (("Gravel Travelers", "12"), ("Dust Devils", "5"), ("Map Readers", "7"), ("Sidewinders", "33"))
    for name, car in teams:
        bob.post(f"/events/{eid}/teams", {"action": "add", "name": name, "car_no": car})
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams WHERE event_id = ?", eid)}
    phones = {name: join(app, codes[name]) for name, _ in teams}
    bob.post(f"/events/{eid}/stage", {"action": "forward"})
    bob.post(f"/events/{eid}/phase", {"phase": "running"})
    now = int(time.time() * 1000)
    # where each phone has been: three inside, and Sidewinders north of the area for the last 8 minutes
    paths = {"Gravel Travelers": [(38.9405, -121.0352)], "Dust Devils": [(38.9330, -121.0560)], "Map Readers": [(38.9560, -121.0060)],
             "Sidewinders": [(38.9500, -121.0200), (38.9870, -121.0150), (38.9900, -121.0140), (38.9930, -121.0130)]}
    for name, pts in paths.items():
        fixes = [{"t": now - (len(pts) - i) * 4 * 60_000 + 30_000, "lat": lat, "lon": lon, "acc": 6, "speed": 12}
                 for i, (lat, lon) in enumerate(pts)]
        phones[name].c.post("/team/fixes", data=json.dumps({"fixes": fixes}), content_type="application/json")
    cam.shoot(phones["Sidewinders"], "/team/", [T / "area-phone.png"], width=390, height=844, full=False,
              before=lambda pg: pg.evaluate("document.getElementById('area-warn').hidden = false"))
    cam.shoot(bob, f"/events/{eid}/board", [T / "area-board.png"], full=False, wait=900, served=True)


# Where each instruction of the group drive example happens (Auburn to Foresthill and back), and the
# road between them, as a measuring drive would record it
DRIVE_WHERE = ((38.9194, -121.0602), (38.9262, -121.0597), (38.9317, -121.0526), None, (38.9113, -121.0386),
               (38.9178, -121.0262), (38.9178, -121.0262), None, (39.0196, -120.8176), (39.0168, -120.8138),
               (39.0479, -120.6603), (39.0168, -120.8141), (39.0189, -120.8167))
DRIVE_ROAD = ((38.9194, -121.0602), (38.9262, -121.0597), (38.9317, -121.0526), (38.9240, -121.0470), (38.9113, -121.0386),
              (38.9150, -121.0320), (38.9178, -121.0262), (38.9460, -120.9800), (38.9800, -120.9100), (39.0050, -120.8500),
              (39.0196, -120.8176), (39.0168, -120.8138), (39.0260, -120.7700), (39.0330, -120.7200), (39.0479, -120.6603))


def drive_mode(app, bob, cam):
    """The group drive example with positions: the Positions page, Measure mode and drive mode on a phone,
    and the event's Drive mode section."""
    import db
    import drive_positions
    from examples import EXAMPLES
    T, L = TUTORIAL, LIVE_DOCS
    print("Drive mode")
    r = bob.post("/routes/new", {"title": "Foresthill Foliage Drive", "data": EXAMPLES["drive"]["text"], "kind": "drive",
                                 "visibility": "private", "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    with app.app_context():
        route = db.one("SELECT * FROM routes WHERE id = ?", rid)
        import routeinfo
        _, body = routeinfo.split_header(db.one("SELECT text FROM route_versions WHERE id = ?", route["current_version_id"])["text"])
        lines = drive_positions.rows("drive", body)
        changes = {x["line"]: "%.5f,%.5f" % w for x, w in zip(lines, DRIVE_WHERE) if w}
        drive_positions.new_version(route, routeinfo.compose("drive", route["name"], drive_positions.set_fields(body, changes)),
                                    "Positions", route["owner_user_id"])
        route = db.one("SELECT * FROM routes WHERE id = ?", rid)
        drive_positions.save_track(rid, route["current_version_id"], [list(p) for p in DRIVE_ROAD], route["owner_user_id"])
    cam.shoot(bob, f"/routes/{rid}/positions", [T / "drive-positions.png", L / "56b. Positions page (as built).png"], full=False, wait=900, served=True)
    start = DRIVE_WHERE[0]

    def measuring(pg):
        pg.tap("#ms-start"); pg.wait_for_timeout(500)
        lat, lon = start
        for i in range(4):                      # at the start: Here
            pg.context.set_geolocation({"latitude": lat, "longitude": lon, "accuracy": 5}); pg.wait_for_timeout(300)
        pg.tap("#ms-here"); pg.wait_for_timeout(800)
        to = DRIVE_WHERE[1]
        for i in range(1, 31):                  # three quarters of the way to Bell Rd
            pg.context.set_geolocation({"latitude": lat + (to[0] - lat) * i / 40, "longitude": lon + (to[1] - lon) * i / 40,
                                        "accuracy": 5, "speed": 13}); pg.wait_for_timeout(120)
        pg.wait_for_timeout(400)
    cam.shoot(bob, f"/routes/{rid}/measure", [T / "drive-measure.png", L / "55b. Phone, measure mode (as built).png"], width=390, height=844, full=False, wait=700,
              geo=start, before=measuring)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Foresthill Foliage Drive", "event_date": "2027-10-23"})
    with app.app_context():
        eid = db.one("SELECT id FROM events ORDER BY id DESC LIMIT 1")["id"]
    bob.post(f"/events/{eid}/drive-link", {"action": "make"})
    bob.post(f"/events/{eid}/stage", {"action": "forward"})
    cam.shoot(bob, f"/events/{eid}", [T / "drive-link.png", L / "51b. Group drive event, Drive mode (as built).png"], full=False, clip="#drive", wait=600,
              before=lambda pg: pg.evaluate("document.querySelector('#drive').open = true"))
    with app.app_context():
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        tok = json.loads(e["settings_json"])["drive"]["token"]
    cam.shoot(bob, f"/drive/{tok}", [T / "drive-start.png", L / "52b. Phone, drive mode, start (as built).png"], width=390, height=844, full=False, wait=600, geo=start)

    def driving(pg):
        pg.tap("#dm-go"); pg.wait_for_timeout(600)
        a, b = DRIVE_WHERE[0], DRIVE_WHERE[1]
        for i in range(1, 24):                  # most of the way to Bell Rd, at 30 mph
            pg.context.set_geolocation({"latitude": a[0] + (b[0] - a[0]) * i / 30, "longitude": a[1] + (b[1] - a[1]) * i / 30,
                                        "accuracy": 5, "speed": 13.4}); pg.wait_for_timeout(150)
        pg.wait_for_timeout(500)
    cam.shoot(bob, f"/drive/{tok}", [T / "drive-mode.png", L / "53b. Phone, drive mode, driving (as built).png"], width=390, height=844, full=False, wait=600, geo=start, before=driving)


def measuring_shots(app, bob, cam):
    """Measure mode on each route type's example (1.2.1): a TSD checkpoint, a photo spot and its held
    capture, a card stop and a marker coming up as the car nears them, and a question along the way."""
    import db
    import measuring
    from examples import EXAMPLES
    T = TUTORIAL
    print("Measuring")
    rids = {}
    for kind, name, ex in (("tsd", "Gold Country Loop", "sample"), ("photo", "Foothills Photo Rally", "photo"),
                           ("poker", "Foothills Poker Run", "poker"), ("markers", "Gold Country Markers", "markers"),
                           ("hunt", "Foothills Q&A Rally", "qa")):
        r = bob.post("/routes/new", {"title": name, "data": EXAMPLES[ex]["text"], "kind": kind, "visibility": "private",
                                     "action": "save"})
        rids[kind] = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))

    def walk_index(kind, text):
        with app.app_context():
            route = db.one("SELECT * FROM routes WHERE id = ?", rids[kind])
            v = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
            walk, _ = measuring.items(route, v["id"], v["text"])
        return next(i for i, x in enumerate(walk) if x.get("text", "").startswith(text))

    def drive(pg, frm, to, n, wait=150, speed=None):
        for i in range(1, n + 1):
            pg.context.set_geolocation({"latitude": frm[0] + (to[0] - frm[0]) * i / n, "longitude": frm[1] + (to[1] - frm[1]) * i / n,
                                        "accuracy": 5, **({"speed": speed} if speed else {})})
            pg.wait_for_timeout(wait)

    def start_at(pg, index):
        pg.select_option("#ms-from", str(index))
        pg.tap("#ms-start"); pg.wait_for_timeout(600)
        pg.locator("#ms-here").dispatch_event("pointerdown"); pg.wait_for_timeout(800)

    a = (38.9300, -121.0400)
    b = (38.9358, -121.0400)                       # about 0.4 mi north

    def tsd(pg):                                   # from Left at Y (7.80), on toward CP 1 (8.40)
        start_at(pg, walk_index("tsd", "Left at Y"))
        drive(pg, a, b, 36, wait=500, speed=20)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-tsd.png"], width=390, height=844, full=False, wait=700,
              geo=a, before=tsd)

    # The Measure on a phone tutorial (1.8.1): starting, pausing, going to, adding, the speed, and Done
    def opened(pg):
        pg.select_option("#ms-from", str(walk_index("tsd", "Left at Y")))
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-start.png"], width=390, height=844, full=False, wait=700,
              geo=a, before=opened)
    mid = (a[0] + (b[0] - a[0]) * 0.4, a[1])
    away = (mid[0] + 0.0058, mid[1] + 0.003)       # about 0.4 mi off, for lunch

    def paused(pg):
        start_at(pg, walk_index("tsd", "Left at Y"))
        drive(pg, a, mid, 16, wait=500, speed=20)
        pg.tap("#ms-pause"); pg.wait_for_timeout(400)
        drive(pg, mid, away, 12, wait=300, speed=15)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-paused.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=paused)

    def more(pg, then=None):
        start_at(pg, walk_index("tsd", "Left at Y"))
        drive(pg, a, mid, 16, wait=500, speed=20)
        pg.tap("#ms-more-b"); pg.wait_for_timeout(400)
        if then:
            then(pg)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-more.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=more)

    def add_cp(pg):
        pg.tap("#ms-add-cp"); pg.wait_for_timeout(400)
        pg.fill("#ms-add-note", "by the red gate, after the bridge"); pg.locator("#ms-add-note").blur(); pg.wait_for_timeout(300)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-add-cp.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=lambda pg: more(pg, add_cp))

    def add_line(pg):
        pg.tap("#ms-add-line"); pg.wait_for_timeout(400)
        pg.fill("#ms-add-instr", "CAS 30 at the 30 mph sign"); pg.fill("#ms-add-speed", "30")
        pg.locator("#ms-add-speed").blur(); pg.wait_for_timeout(300)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-add-line.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=lambda pg: more(pg, add_line))

    def speed(pg):
        pg.tap("#ms-speed"); pg.wait_for_timeout(400)
        pg.fill("#ms-speed-v", "30"); pg.locator("#ms-speed-v").blur(); pg.wait_for_timeout(300)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-speed.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=lambda pg: more(pg, speed))
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-goto.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=lambda pg: more(pg, lambda p: (p.tap("#ms-goto"), p.wait_for_timeout(500))))

    def done(pg):
        pg.on("dialog", lambda d: d.accept())
        more(pg, add_cp)
        pg.tap("#ms-add-save"); pg.wait_for_timeout(500)
        drive(pg, mid, b, 16, wait=500, speed=20)
        pg.locator("#ms-here").dispatch_event("pointerdown"); pg.wait_for_timeout(800)
        pg.tap("#ms-more-b"); pg.wait_for_timeout(300)
        pg.tap("#ms-speed"); pg.wait_for_timeout(300)
        pg.fill("#ms-speed-v", "30"); pg.tap("#ms-speed-save"); pg.wait_for_timeout(400)
        pg.tap("#ms-skip"); pg.wait_for_timeout(300)
        pg.tap("#ms-open"); pg.wait_for_timeout(500)
    cam.shoot(bob, f"/routes/{rids['tsd']}/measure", [T / "measure-done.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=done)

    def photo(pg):                                 # from Christian Valley Rd (3.20), on toward P3 (@CV +1.20)
        start_at(pg, walk_index("photo", "RIGHT onto Christian Valley"))
        drive(pg, a, b, 36, wait=500, speed=20)
    cam.shoot(bob, f"/routes/{rids['photo']}/measure", [T / "measure-photo.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=photo)
    from PIL import Image
    shot = cam.tmp / "mailbox.jpg"
    Image.new("RGB", (1600, 1200), (120, 140, 110)).save(shot)

    def capture(pg):
        photo(pg)
        pg.locator("#ms-here").dispatch_event("pointerdown"); pg.wait_for_timeout(400)
        import random
        rnd = random.Random(3)
        for i in range(14):
            pg.context.set_geolocation({"latitude": b[0] + rnd.uniform(-2e-5, 2e-5), "longitude": b[1] + rnd.uniform(-2e-5, 2e-5),
                                        "accuracy": 4 + i % 3})
            pg.wait_for_timeout(450)
        pg.set_input_files("#ms-cap-file", str(shot)); pg.wait_for_timeout(1200)
    cam.shoot(bob, f"/routes/{rids['photo']}/measure", [T / "measure-capture.png"], width=390, height=844, full=False,
              wait=700, geo=a, before=capture)
    c2 = (38.94310, -121.03130)                    # the examples' C2 card stop, and their M3 marker
    south = (c2[0] - 0.0045, c2[1])               # 500 m short of it, beyond the 300 m it comes up at

    def nearby(pg):                                # driving north toward a stop that has a position
        pg.tap("#ms-start"); pg.wait_for_timeout(600)
        pg.locator("#ms-here").dispatch_event("pointerdown"); pg.wait_for_timeout(600)
        drive(pg, south, (c2[0] - 0.0014, c2[1]), 34, wait=500, speed=20)
    cam.shoot(bob, f"/routes/{rids['poker']}/measure", [T / "measure-poker.png"], width=390, height=844, full=False,
              wait=700, geo=south, before=nearby)
    cam.shoot(bob, f"/routes/{rids['markers']}/measure", [T / "measure-markers.png"], width=390, height=844, full=False,
              wait=700, geo=south, before=nearby)

    def along(pg):
        pg.check("input[name=along][value='1']")
        pg.locator("input[name=along][value='1']").scroll_into_view_if_needed()
        pg.evaluate("window.scrollBy(0, 120)")
    cam.shoot(bob, f"/routes/{rids['hunt']}/questions?q=Q5", [T / "measure-along.png"], width=390, height=844, full=False,
              wait=500, served=True, before=along)


# ---------------------------------------------------------------- the route tutorials

LIBRARY = (("Fall Colors Drive", "drive", "Nevada City; Grass Valley", "Nevada", "novice",
            "A leisurely tour of the back roads at their autumn best, with a regroup at the Rough and Ready store."),
           ("Gold Country Loop", "tsd", "Auburn; Cool; Georgetown", "Placer; El Dorado", "intermediate",
            "A loop through the old mining towns, with two transit zones and a lunch stop in Georgetown."),
           ("Covered Bridges Tour", "drive", "Penn Valley; Bridgeport", "Nevada", "novice",
            "Out to the longest single-span covered bridge in the country and back by the river."))


def route_guides(app, bob, cam, tsd_eid):
    """Find a route (signed out, and Copy Route for a Free member), Your routes (a Free member in no club),
    and the cards for the TSD rally, group drive and events tutorials."""
    import db
    from examples import EXAMPLES
    T = TUTORIAL
    print("Route tutorials")
    with app.app_context():
        tsd_rid = db.one("SELECT id FROM routes WHERE name = 'Autumn Classic'")["id"]
        db.run("UPDATE routes SET visibility = 'public', area_towns = 'Auburn; Newcastle; Loomis', area_counties = 'Placer', "
               "difficulty = 'intermediate', description = ? WHERE id = ?",
               "A classic fall TSD through the orchards of the Placer foothills: an odometer check, two timed sections, "
               "two checkpoints and a lunch stop.", tsd_rid)
    for name, kind, towns, counties, diff, desc in LIBRARY:
        r = bob.post("/routes/new", {"title": name, "data": EXAMPLES["drive" if kind == "drive" else "sample"]["text"],
                                     "kind": kind, "visibility": "public", "action": "save"})
        rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
        with app.app_context():
            db.run("UPDATE routes SET area_towns = ?, area_counties = ?, difficulty = ?, description = ? WHERE id = ?",
                   towns, counties, diff, desc, rid)
    with app.app_context():        # every demo route runs in Northern California
        norcal = db.one("SELECT id FROM regions WHERE name = 'Northern California'")["id"]
        for r in db.all("SELECT id FROM routes"):
            db.run("INSERT OR IGNORE INTO route_regions (route_id, region_id) VALUES (?, ?)", r["id"], norcal)
    # The full run has moved the Autumn Classic TSD event to Open, and an open event holds its route back
    # from visitors and accounts that aren't its editors. Back to Draft for these pictures, then Open again.
    with app.app_context():
        was_open = db.one("SELECT status FROM events WHERE id = ?", tsd_eid)["status"] == "open"
    if was_open:
        bob.post(f"/events/{tsd_eid}/stage", {"action": "back"})
    visitor = Client(app)                 # visitors see the public group drives, and view and print them
    with app.app_context():
        drive_rid = db.one("SELECT id FROM routes WHERE name = 'Fall Colors Drive'")["id"]
    cam.shoot(visitor, "/?q=", [T / "find-library.png"], height=900, full=False)
    cam.shoot(visitor, "/", [T / "card-find.png"], width=1100, height=640, full=False)
    cam.shoot(visitor, f"/routes/{drive_rid}", [T / "find-route.png"], height=820, full=False)
    cam.shoot(visitor, f"/routes/{drive_rid}/print", [T / "find-print.png"], height=900, full=False)
    cam.shoot(bob, "/editor?example=sample", [T / "card-tsd.png"], width=1100, height=640, full=False)
    cam.shoot(bob, "/editor?example=drive", [T / "card-drive.png"], width=1100, height=640, full=False)

    pat = Client(app).signup("Pat Ruiz", "pat@example.com", plan="free")      # a Free member
    cam.shoot(pat, f"/routes/{drive_rid}", [T / "find-copy.png"], clip=".rt-show")
    # Autumn Classic is held back for its event, so Pat copies the Gold Country Loop
    with app.app_context():
        loop_rid = db.one("SELECT id FROM routes WHERE name = 'Gold Country Loop' ORDER BY id DESC LIMIT 1")["id"]
    cam.shoot(pat, f"/routes/{loop_rid}", [T / "routes-copy.png"], clip=".rt-show")
    r = pat.post(f"/routes/{loop_rid}/copy")
    mine = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    cam.shoot(pat, f"/routes/{mine}/edit", [T / "routes-editor.png"], height=820, full=False)
    cam.shoot(pat, f"/routes/{mine}/edit", [T / "routes-details.png"], clip="#route-details",
              before=lambda pg: pg.evaluate("document.querySelector('#route-details').open = true"))
    with app.app_context():
        row = dict(db.one("SELECT * FROM routes WHERE id = ?", mine))
        text = db.one("SELECT text FROM route_versions WHERE id = ?", row["current_version_id"])["text"]
    import routeinfo
    body = routeinfo.body(text).replace("Mile marker 3", "Mile marker 3 (new bridge)")
    fields = {k: row[k] or "" for k in ("description", "author_name", "attribution_note", "start_address", "end_address",
                                        "area_towns", "area_counties", "area_note", "difficulty", "tags")}
    pat.post(f"/routes/{mine}/save", dict(fields, name="Gold Country Loop, Cool start", data=body, visibility="private",
                                          action="new_version", note="Measured again in May"))
    cam.shoot(pat, f"/routes/{mine}", [T / "routes-versions.png"], clip="#versions")
    cam.shoot(pat, f"/routes/{mine}", [T / "card-routes.png"], width=1100, height=640, full=False)
    pat.post(f"/share/route/{mine}/link")
    cam.shoot(pat, f"/share/route/{mine}", [T / "routes-share.png"], height=760, full=False)
    for name in ("Covered Bridges Tour", "Fall Colors Drive"):
        with app.app_context():
            other = db.one("SELECT id FROM routes WHERE name = ?", name)["id"]
        pat.post(f"/routes/{other}/copy")
    cam.shoot(pat, "/dashboard", [T / "routes-dashboard.png"], clip="#my-routes")
    if was_open:       # the event as the rest of the run left it
        bob.post(f"/events/{tsd_eid}/stage", {"action": "forward"})
    cam.shoot(bob, f"/events/{tsd_eid}", [T / "card-events.png"], width=1100, height=640, full=False)


def getting_started(app, bob, cam):
    """Getting Started: the home page, joining (choosing a plan), My Dashboard, Create, My account and a
    club page with its seats; and searching by region for Find a route. Runs after route_guides (its
    library routes)."""
    import db
    T = TUTORIAL
    print("Getting started")
    _show_prices(app)
    import payments
    payments._fake = _StripeStandIn()       # so sign-up and checkout offer the plans (nothing is sent anywhere)
    app.config.update(STRIPE_PUBLISHABLE_KEY="pk_test_tutorial")
    visitor = Client(app)
    cam.shoot(visitor, "/", [T / "start-home.png"], height=900, full=False)
    cam.shoot(visitor, "/login?tab=signup", [T / "start-join.png"], clip=".card:has(.plan-pick)",
              before=lambda pg: pg.check("input[name=plan][value=premium]", force=True))
    cam.shoot(bob, "/create", [T / "start-create.png"], height=820, full=False)
    cam.shoot(bob, "/dashboard", [T / "start-dashboard.png"], height=900, full=False, served=True)
    with app.app_context():
        u = db.one("SELECT id FROM users WHERE email = 'bob@example.com'")
    bob.post("/account/photo", {"file": (io.BytesIO(_jpeg(_portrait())), "me.jpg")}, content_type="multipart/form-data")
    with app.app_context():                 # Bob pays for Premium yearly, so My account shows Manage billing
        db.run("UPDATE users SET plan_source = 'stripe', stripe_customer_id = 'cus_tutorial' WHERE id = ?", u["id"])
        db.insert("subscriptions", stripe_id="sub_tutorial", customer_id="cus_tutorial", owner_kind="user", owner_id=u["id"],
                  status="active", slots="premium:year", period_end="2027-11-02 17:00:00", created_at=db.now(),
                  updated_at=db.now())
    cam.shoot(bob, "/account", [T / "start-account.png"], height=760, full=False, served=True)
    free = Client(app).signup("Dana Fox", "dana@example.com")
    with app.app_context():
        db.run("UPDATE users SET plan = 'free', plan_source = '' WHERE email = 'dana@example.com'")
    cam.shoot(free, "/plans/checkout?plan=premium", [T / "start-checkout.png"], clip="section.card", served=True)
    payments._fake = None
    with app.app_context():
        slug = db.one("SELECT slug FROM clubs WHERE name = 'Foothills Sports Car Club'")["slug"]
    cam.shoot(bob, f"/clubs/{slug}", [T / "start-club.png"], height=900, full=False, served=True)
    cam.shoot(bob, f"/clubs/{slug}", [T / "events-seats.png"], clip="#seats", served=True)
    # Find a route: the region picker in the search, open at California
    def regions_open(pg):
        pg.locator("[data-region-picker] .rgp-open").first.click()
        pg.wait_for_timeout(250)
    cam.shoot(Client(app).signup("Lee Ford", "lee@example.com"), "/?q=", [T / "find-regions.png"], height=760, full=False,
              before=regions_open)


def events_reuse(app, bob, cam, rid, eid):
    """The Events tutorial's Run this course (a public photo rally, As published or Just the roads) and Run
    this event again (the photo event, closed, public, and open to others' reruns), as another member sees
    them. Runs last: it makes the photo rally and its event public."""
    import db
    T = TUTORIAL
    print("Running courses and events again")
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
        db.run("UPDATE events SET status = 'closed', visibility = 'public', allow_rerun = 1 WHERE id = ?", eid)
    kim = Client(app).signup("Kim Ito", "kim@example.com")
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = 'kim@example.com'")
    cam.shoot(kim, f"/routes/{rid}/run", [T / "events-run-course.png"], clip="#rc-form",
              before=lambda pg: pg.check("input[name=start][value=roads]"))
    cam.shoot(kim, f"/events/{eid}", [T / "events-rerun.png"], clip="section.card")


LATROBE = """[ROUTE]
| Start at the park-n-ride, El Dorado Hills Blvd. and HWY 50, El Dorado Hills
| RIGHT out of parking lot onto Post St.
| RIGHT on White Rock Rd.
| LEFT at SIGNAL onto Latrobe Rd.
| STRAIGHT at STOP
| LEFT at STOP onto Jackson Hwy (Next right comes up quick!)
"""


def map_mileages(app, bob, cam, road_map):
    """Your courses' Mileages from the map: a group drive on real roads (Bob's Latrobe sample) followed on
    the road map. Needs the map file (--road-map); skipped without it."""
    import db
    if not road_map or not os.path.exists(road_map):
        print("Mileages from the map: skipped (no --road-map)")
        return
    T = TUTORIAL
    print("Mileages from the map")
    app.config["ROAD_MAP"] = road_map
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = 'bob@example.com'")
    r = bob.post("/routes/new", {"title": "Latrobe Run", "data": LATROBE, "kind": "drive", "visibility": "private",
                                 "action": "save", "description": "South from El Dorado Hills on Latrobe Rd."})
    rid = int(re.search(r"/routes/(\d+)", r.headers["Location"]).group(1))

    def to_start(pg):
        pg.click("text=Mileages from the map >> nth=0")
        pg.wait_for_load_state("load")
        pg.wait_for_timeout(900)

    def set_start(pg):
        to_start(pg)
        # the start: the park-n-ride on Post St. (as a click on the map would set it)
        pg.evaluate("document.getElementById('mm-start').value = '38.64752,-121.06742'; "
                    "document.getElementById('mm-run').disabled = false")

    def to_preview(pg):
        set_start(pg)
        pg.click("#mm-run")
        pg.wait_for_load_state("load")
        pg.wait_for_timeout(2500)

    def to_editor(pg):
        to_preview(pg)
        pg.click("text=Use these in the editor")
        pg.wait_for_load_state("load")
        pg.wait_for_timeout(500)

    cam.shoot(bob, f"/routes/{rid}/edit", [T / "mapmiles-start.png"], height=760, full=False, served=True, before=to_start)
    cam.shoot(bob, f"/routes/{rid}/edit", [T / "mapmiles-preview.png"], height=1100, full=False, served=True,
              before=to_preview)
    cam.shoot(bob, f"/routes/{rid}/edit", [T / "mapmiles-editor.png"], clip="#route-form", served=True, before=to_editor)

    def to_edit(pg):                       # changing a line's wording in the preview, before following again
        to_preview(pg)
        pg.locator("button[data-edit]").nth(2).click()
        pg.keyboard.type("RIGHT on Latrobe Rd. (at the STOP)")
        pg.locator("button[data-add]").nth(3).click()
        pg.keyboard.type("STRAIGHT at the SIGNAL (Golden Foothill Pkwy.)")
        pg.locator("#mm-search").click()
        pg.wait_for_timeout(300)
    cam.shoot(bob, f"/routes/{rid}/edit", [T / "mapmiles-edit.png"], clip=".mm-grid > .stack", served=True, before=to_edit)
    with app.app_context():
        db.run("UPDATE routes SET mileages_from_map = ? WHERE id = ?", db.now()[:10], rid)
    cam.shoot(bob, f"/routes/{rid}", [T / "mapmiles-course.png"], clip=".rt-show", served=True)


def _show_prices(app):
    """The plans' prices (Bob's, Dec 28) for the pictures: rows in plan_prices, no Stripe needed to show them."""
    import db
    with app.app_context():
        for slot, cents, interval in (("premium:month", 99, "month"), ("premium:year", 1099, "year"),
                                      ("level:basic:year", 5000, "year"), ("level:intermediate:year", 7500, "year"),
                                      ("level:top:year", 15000, "year"), ("seat:admin:year", 500, "year"),
                                      ("seat:organizer:year", 500, "year")):
            db.run("INSERT OR REPLACE INTO plan_prices (slot, price_id, product_id, amount_cents, interval, updated_at) "
                   "VALUES (?, ?, '', ?, ?, ?)", slot, "price_tutorial_" + slot.replace(":", "_"), cents, interval, db.now())


class _StripeStandIn:
    """Just enough of Stripe for the club Payments page's pictures (no network): an account that's ready."""
    def __init__(self):
        self.ready = False

    def __getattr__(self, name):
        if name in ("v1", "v2", "core", "accounts", "account_sessions"):
            return self
        raise AttributeError(name)

    def create(self, params, options=None):
        if "components" in params:                 # an account session for the embedded form
            return {"client_secret": "accs_secret_tutorial"}
        return self.retrieve("acct_tutorial")

    def retrieve(self, acct, params=None):
        return {"id": acct, "display_name": "Foothills Sports Car Club",
                "configuration": {"recipient": {"capabilities": {"stripe_balance": {"stripe_transfers": {
                    "status": "active" if self.ready else "restricted"}}}}},
                "requirements": {"entries": []}}


def registration(app, bob, cam):
    """Event registration (the Registration tutorial): settings, the Events list, the public page, the form,
    My registration, releases, the organizers' list, a car, emails, check-in, and the club's Payments page."""
    import argparse  # noqa: F401
    import db
    import payments
    T = TUTORIAL
    with app.app_context():
        for i, n in enumerate(("Novice", "Equipped", "Unlimited")):
            db.insert("club_classes", club_id=1, name=n, position=i)
        eid = db.one("SELECT id FROM events WHERE title = 'Autumn Classic TSD'")["id"]
        db.run("UPDATE events SET status = 'open', event_date = '2027-10-17', checkin_time = '08:00', subtitle = ? "
               "WHERE id = ?", "92 miles of foothill back roads, with lunch at the Old Mill", eid)
    club = "/clubs/foothills-sports-car-club"
    bob.post(f"{club}/waivers", {"name": "Participant release", "kind": "adult", "body": (
        "# Participant release\n\nI am taking part in **{event}** on {date}, run by {club} on public roads. I will "
        "obey all traffic laws and drive at my own risk.\n\nI release {club}, its organizers and volunteers from any "
        "claim arising from the event.\n\n- I hold a valid driver's license and insurance\n"
        "- Photos taken at the event may be used by the club")})
    bob.post(f"{club}/waivers", {"name": "Minor release", "kind": "minor", "ask_relationship": "1", "body": (
        "I am the parent or legal guardian of {child} (age {age}). I agree that {child} may ride in {event} on "
        "{date}, and I accept the release on their behalf.")})
    about = ("Our autumn classic: quiet back roads, two transit zones and lunch at the finish. New to rallying? "
             "There's a novice class and a short talk at check-in.\n\n## What's included\n- Route sheets and general "
             "instructions\n- Scores on the day, results the same afternoon\n- **Lunch** at the Old Mill (choose your "
             "meal when you register)\n- A dash plaque for every car")
    bob.post(f"/events/{eid}/registration", {
        "waiver_id": "1", "minor_waiver_id": "2", "enabled": "1", "max_people": "4", "minors": "allowed",
        "adult_phone": "optional", "ask_car": "1", "ask_emergency": "1", "show_before": "1", "notify_organizers": "1",
        "car_limit": "40", "closes_date": "2027-10-10", "price_entry": "45", "included_people": "2",
        "price_extra": "10", "price_member_off": "5", "remind_week": "1", "remind_day": "1", "about": about,
        "meals": "[Lunch at the Old Mill]\nTri-tip sandwich | $18\nGrilled chicken salad | $16\n"
                 "Vegetarian pasta | $16 | 20\nKids' grilled cheese | $8 | | under 18",
        "questions": "Is this your first rally? | choice | Yes, first one / A few / Lots | required\n"
                     "T-shirt size | choice | S / M / L / XL",
        "codes": "WORKER | entry | 6 | Course workers ride free"})
    bob.post(f"/events/{eid}/registration/photo", {"photo": (io.BytesIO(_landscape()), "oldmill.jpg"), "rights": "1"})
    with app.app_context():
        slug = db.one("SELECT slug FROM event_registration WHERE event_id = ?", eid)["slug"]
    people = [
        {"driver_name": "Jordan Lee", "driver_email": "jordan@example.com", "driver_phone": "(916) 555-0142",
         "adult_name": "Casey Lee", "adult_email": "casey@example.com", "adult_phone": "", "minors": "yes",
         "child_name": "Maya", "child_age": "12", "class_id": "1", "car": "Blue 2019 Subaru Outback",
         "emergency": "Robin Lee (916) 555-0199", "meal_1_driver": "1", "meal_1_adult": "2", "meal_1_child": "4",
         "q1": "A few", "q2": "M"},
        {"driver_name": "Alex Rivera", "driver_email": "alex@example.com", "driver_phone": "916 555 0100",
         "adult_name": "Sam Rivera", "adult_email": "sam@example.com", "adult_phone": "916 555 0101", "minors": "no",
         "class_id": "3", "car": "Red Miata", "emergency": "", "meal_1_driver": "1", "meal_1_adult": "3", "q1": "Lots"},
        {"driver_name": "Pat Kim", "driver_email": "pat@example.com", "driver_phone": "916 555 0123",
         "adult_name": "Lee Patel", "adult_email": "lee@example.com", "adult_phone": "", "minors": "no",
         "class_id": "2", "car": "White Civic", "emergency": "Jo Kim 916 555 0177", "meal_1_driver": "2",
         "q1": "Yes, first one"}]
    team = Client(app)
    team.post(f"/e/{slug}/register", people[0])
    for extra in people[1:]:
        Client(app).post(f"/e/{slug}/register", extra)
    with app.app_context():
        code = db.one("SELECT code FROM registrations WHERE id = 1")["code"]
        code2 = db.one("SELECT code FROM registrations WHERE id = 2")["code"]
        a = db.one("SELECT id FROM registrants WHERE name = 'Alex Rivera'")["id"]
        b = db.one("SELECT id FROM registrants WHERE name = 'Sam Rivera'")["id"]
    Client(app).post(f"/r/{code2}/sign", {f"a{a}_name": "Alex Rivera", f"a{a}_agree": "1",
                                          f"a{b}_name": "Sam Rivera", f"a{b}_agree": "1"})
    anon = Client(app)

    def section(name):
        return f'section:has(h2:has-text("{name}"))'

    print("Registration: settings")
    cam.shoot(bob, f"/events/{eid}/registration", [T / "reg-setup.png"], height=900, full=False, served=True)
    cam.shoot(bob, f"/events/{eid}/registration", [T / "reg-setup-prices.png"], clip=section("4. Prices"), served=True)
    cam.shoot(bob, f"/events/{eid}/registration", [T / "reg-setup-page.png"], clip=section("8. The public page"), served=True)
    cam.shoot(bob, f"{club}/waivers?w=1", [T / "reg-waivers.png"], height=900, full=False, served=True)
    print("Registration: what teams see")
    cam.shoot(anon, "/events", [T / "reg-events.png"], height=760, full=False, served=True)
    cam.shoot(anon, f"/e/{slug}", [T / "reg-public.png"], served=True)

    def fill(pg):
        pg.fill('input[name="driver_name"]', "Dana Fox")
        pg.locator('input[name="adult_name"]').first.fill("Kim Fox")
        pg.click("text=Yes")
        pg.locator('input[name="child_name"]').first.fill("Ava")
        pg.wait_for_timeout(200)
    cam.shoot(anon, f"/e/{slug}/register", [T / "reg-form.png"], width=390, height=844, full=False, served=True, before=fill)
    cam.shoot(team, f"/r/{code}?new=1", [T / "reg-mine.png"], width=390, height=844, full=False, served=True)
    cam.shoot(team, f"/r/{code}/sign?new=1", [T / "reg-sign.png"], width=390, height=844, full=False, served=True)
    print("Registration: organizers")

    def tick(pg):
        pg.locator('input[name="id"]').nth(0).check()
        pg.locator('input[name="id"]').nth(2).check()
        pg.wait_for_timeout(100)
    cam.shoot(bob, f"/events/{eid}/registrations", [T / "reg-list.png"], served=True, before=tick)
    cam.shoot(bob, f"/events/{eid}/registrations/1", [T / "reg-car.png"], height=900, full=False, served=True)
    cam.shoot(bob, f"/events/{eid}/registrations/email?to=selected&ids=1,3", [T / "reg-email.png"], height=900,
              full=False, served=True)
    cam.shoot(bob, f"/checkin/{eid}", [T / "reg-checkin.png"], width=390, height=844, full=False, served=True,
              before=lambda pg: (pg.wait_for_timeout(800), pg.locator(".ci-car").first.click(), pg.wait_for_timeout(300)))
    print("Registration: the club's payments")
    stand_in = _StripeStandIn()
    payments._fake = stand_in
    app.config.update(STRIPE_PUBLISHABLE_KEY="pk_test_tutorial")
    with app.app_context():
        import agreements
        body = ("## About this agreement\nThe text of the CarRallys Club Payment Services Agreement goes here, as "
                "published by the site's admins.")
        db.insert("agreement_versions", kind=agreements.KIND, version=1, title=agreements.TITLE, body=body,
                  body_sha256=agreements.sha(body), must_accept=1, published_at=db.now(), published_by_name="Site admin")
    cam.shoot(bob, f"{club}/payments", [T / "reg-club-agreement.png"], height=760, full=False, served=True,
              before=lambda pg: pg.check("#agree"))
    bob.post(f"{club}/payments", {"agree": "1", "version": "1"})
    stand_in.ready = True
    bob.get(f"{club}/payments")
    cam.shoot(bob, f"{club}/payments", [T / "reg-club-payments.png"], height=760, full=False, served=True,
              before=lambda pg: pg.evaluate("['pay-error', 'pay-banner'].forEach(i => document.getElementById(i).remove())"))
    payments._fake = None


def _landscape():
    """A stand-in event photo: hills under a pale sky."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1600, 600), (170, 200, 230))
    d = ImageDraw.Draw(im)
    d.polygon([(0, 330), (420, 190), (820, 300), (1220, 160), (1600, 280), (1600, 600), (0, 600)], fill=(112, 140, 96))
    d.polygon([(0, 470), (500, 360), (1000, 450), (1600, 380), (1600, 600), (0, 600)], fill=(84, 112, 70))
    d.rectangle((0, 560, 1600, 600), fill=(60, 60, 60))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()



def _portrait():
    """A plain stand-in profile picture: a navy head and shoulders on light blue."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (400, 400), (214, 228, 240))
    d = ImageDraw.Draw(im)
    d.ellipse((145, 85, 255, 195), fill=(14, 58, 95))
    d.ellipse((85, 215, 315, 445), fill=(14, 58, 95))
    d.rectangle((0, 330, 400, 400), fill=(231, 93, 42))
    return im


if __name__ == "__main__":
    main()
