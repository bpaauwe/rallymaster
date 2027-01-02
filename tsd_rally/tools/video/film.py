"""Films the Group Drive tutorial on the local CarRallys (serve.py): a screencast of headless Chrome at
1920x1080 while the steps run, timed to the narration clips. Writes frames/ and timeline.json.

    python3 film.py [--only KEY ...]    (--stills: a screenshot at the end of each clip instead of a film)
"""
import base64
import json
import pathlib
import shutil
import sys
import time

from playwright.sync_api import sync_playwright

import narration as N

from paths import HERE, WORK as V, PORT
L = V / "leaflet/package/dist"
BASE = f"http://127.0.0.1:{PORT}"
LENGTHS = json.loads((V / "audio/lengths.json").read_text())
LEAD = 0.05                      # the clip starts this long after its step does
FINISH = (38.65815, -120.97085)  # Round Table Pizza's lot entrance on Coach Ln. (3370 Coach Ln.)
STILLS = "--stills" in sys.argv
ONLY = [a for a in sys.argv[1:] if not a.startswith("--")]

HOOK = """
(() => { let _L; Object.defineProperty(window, 'L', {configurable: true, get() { return _L; }, set(v) {
  if (v && v.map && !v.__wrapped) { const m = v.map; v.map = function (...a) { const r = m.apply(this, a);
    (window.__maps = window.__maps || []).push(r); return r; }; v.__wrapped = true; } _L = v; }}); })();
"""


class Film:
    def __init__(self, pw):
        self.b = pw.chromium.launch(args=["--font-render-hinting=none", "--force-device-scale-factor=1.5"])
        self.ctx = self.b.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        self.ctx.add_cookies([{"name": "session", "value": (V / "cookie.txt").read_text(), "url": BASE}])
        self.ctx.add_init_script(HOOK)
        self.ctx.add_init_script(path=str(HERE / "overlay.js"))
        self.pg = pg = self.ctx.new_page()
        # Leaflet and the street map: local copies when the work folder has them (tiles.py draws the tiles
        # from the road map), otherwise unpkg.com and OpenStreetMap's own tiles.
        if L.exists():
            pg.route("https://unpkg.com/leaflet@1.9.4/dist/**",
                     lambda r: r.fulfill(path=str(L / r.request.url.rsplit("/dist/", 1)[1])))
        if (V / "tiles" / "blank.png").exists():
            def tile(r):
                p = V / "tiles" / r.request.url.split(".org/", 1)[1]
                r.fulfill(path=str(p if p.exists() else V / "tiles/blank.png"), content_type="image/png")
            pg.route("https://tile.openstreetmap.org/**", tile)
        self.frames, self.timeline = [], []
        self.fdir = V / "frames"
        shutil.rmtree(self.fdir, ignore_errors=True)
        self.fdir.mkdir()

    # ------------------------------------------------------------ recording
    def record(self):
        self.cdp = self.ctx.new_cdp_session(self.pg)

        def frame(ev):
            n = len(self.frames)
            p = self.fdir / f"{n:06d}.jpg"
            p.write_bytes(base64.b64decode(ev["data"]))
            self.frames.append((ev["metadata"]["timestamp"], p.name))
            try:
                self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception:
                pass
        self.cdp.on("Page.screencastFrame", frame)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920,
                                               "maxHeight": 1080, "everyNthFrame": 1})

    def stop(self):
        self.cdp.send("Page.stopScreencast")
        (V / "timeline.json").write_text(json.dumps({"frames": self.frames, "clips": self.timeline}))

    # ------------------------------------------------------------ timing
    def wait(self, s):
        self.pg.wait_for_timeout(max(0, s) * 1000)

    def clip(self, key, fn):
        """Runs a step while its clip plays. The step gets at(when, early=0): wait until a mark in the clip
        (narration.py @mark) or a fraction of it, less `early` seconds."""
        if ONLY and key not in ONLY:
            return
        t0 = time.time()
        d, marks = LENGTHS[key]["d"], LENGTHS[key]["marks"]
        self.timeline.append({"key": key, "t": t0 + LEAD, "d": d})

        def at(when, early=0.0):
            s = marks[when] if isinstance(when, str) else d * when
            self.wait(t0 + LEAD + s - early - time.time())
        fn(at)
        late = time.time() - (t0 + LEAD + d)
        if late > .3:
            print(f"  {key}: the step ran {late:.1f} s past its clip", flush=True)
        self.wait(t0 + LEAD + d + N.GAPS.get(key, N.GAP) - time.time())
        if STILLS:
            self.pg.screenshot(path=str(V / f"still-{len(self.timeline):02d}-{key}.jpg"), type="jpeg", quality=80)

    # ------------------------------------------------------------ actions
    def js(self, code, *a):
        return self.pg.evaluate(code, *a) if a else self.pg.evaluate(code)

    def box(self, sel):
        loc = self.pg.locator(sel).first if isinstance(sel, str) else sel
        return loc.bounding_box()

    def point(self, sel, ms=900, dx=0.5, dy=0.5):
        b = self.box(sel)
        x, y = b["x"] + b["width"] * dx, b["y"] + b["height"] * dy
        self.js("([x, y, ms]) => tut.move(x, y, ms)", [x, y, ms])
        self.pg.mouse.move(x, y)
        return x, y

    def click(self, sel, ms=900, dx=0.5, dy=0.5, nav=False):
        x, y = self.point(sel, ms, dx, dy)
        self.wait(.15)
        self.js("tut.ripple()")
        if nav:
            with self.pg.expect_navigation():
                self.pg.mouse.click(x, y)
            self.pg.wait_for_load_state("load")
            self.wait(.3)
        else:
            self.pg.mouse.click(x, y)

    def type(self, text, total=None, per=45):
        per = per if total is None else max(8, total * 1000 / max(1, len(text)))
        for ch in text:
            self.pg.keyboard.type(ch) if ch != "\n" else self.pg.keyboard.press("Enter")
            self.pg.wait_for_timeout(per if ch not in " \n" else per * 1.6)

    def ring(self, sel, pad=8):
        if not isinstance(sel, list):
            b = self.box(sel)
            sel = [b["x"] - pad, b["y"] - pad, b["width"] + 2 * pad, b["height"] + 2 * pad]
        self.js("([l, t, w, h]) => tut.ringBox(l, t, w, h)", sel)

    def unring(self):
        self.js("tut.unring()")

    def caption(self, n, text=""):
        self.js("([n, t]) => tut.caption(n, t)", [n, text])

    def card(self, html=""):
        self.js("h => tut.card(h)", html)

    def scroll_to(self, sel, top=110, ms=900):
        y = self.js("([s, top]) => { const e = document.querySelector(s); return e.getBoundingClientRect().top + "
                    "window.scrollY - top; }", [sel, top])
        self.js("([y, ms]) => tut.scrollTo(y, ms)", [max(0, y), ms])

    def latlng(self, lat, lon):
        return self.js("""([la, lo]) => { const m = window.__maps[0], p = m.latLngToContainerPoint([la, lo]),
                          r = m.getContainer().getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; }""",
                       [lat, lon])


DOS = """<div class="box"><h2><span class="b" style="background:#2e9e5b">DO</span> Write instructions that are…</h2><ol>
<li><span class="k" style="background:#2e9e5b">1</span><div><b>Clear and short</b><span class="ex">One action per line, in as few words as it takes.</span></div></li>
<li><span class="k" style="background:#2e9e5b">2</span><div><b>Actionable</b><span class="ex">Start with what the driver does: <code>Right</code> <code>Left</code> <code>Bear</code> <code>Straight</code></span></div></li>
<li><span class="k" style="background:#2e9e5b">3</span><div><b>At a landmark that's easy to recognize</b><span class="ex">A road, a sign, an object.</span></div></li>
<li><span class="k" style="background:#2e9e5b">4</span><div><b>Tied to the intersection's traffic control</b><span class="ex"><code>Right at STOP (Elm St.)</code> beats <code>Right at Elm St.</code> · <code>Left at T</code>: drive until the road ends</span></div></li>
<li><span class="k" style="background:#e8642a">✓</span><div><b>Map &amp; Measure looks for these too</b><span class="ex">The STOP sign, the SIGNAL or the T, and the road names you give.</span></div></li>
</ol></div>"""
DONTS = """<div class="box"><h2><span class="b" style="background:#d64545">DON'T</span> Write instructions that are…</h2><ol>
<li><span class="k" style="background:#d64545">1</span><div><b>Verbose</b><span class="ex"><code>Right on Elm St.</code> not <code class="bad">Make a right turn onto Elm St.</code></span></div></li>
<li><span class="k" style="background:#d64545">2</span><div><b>Ambiguous</b><span class="ex"><code class="bad">Continue on Elm St.</code> tells the driver nothing new, and gives the map nothing to follow.</span></div></li>
</ol></div>"""
TITLE = """<div class="box"><img class="logo" src="/static/brand-logo-light.png" onerror="this.remove()">
<h1>Create a <em>Group Drive</em></h1><p class="sub">Let the map do the mileages</p></div>"""
OUTRO = """<div class="box"><h1>That's a <em>group drive</em>.</h1>
<ol style="margin-top:28px"><li class="on"><span class="k" style="background:#e8642a">✓</span><div><b>Clear, actionable driving instructions</b></div></li>
<li class="on"><span class="k" style="background:#e8642a">✓</span><div><b>A starting point with map coordinates</b></div></li>
<li class="on"><span class="k" style="background:#e8642a">✓</span><div><b>Automatic mileages and positions</b></div></li>
<li class="on"><span class="k" style="background:#e8642a">✓</span><div><b>Calculated driving times</b></div></li>
<li class="on"><span class="k" style="background:#2e9e5b">→</span><div><b>Next: Drive &amp; Measure</b><span class="ex">Drive the route to verify the mileages</span></div></li></ol></div>"""


def steps(f):
    pg = f.pg

    def intro(at):
        f.card(TITLE)
        at(1, .6)
        f.card("")
    f.clip("intro", intro)

    def create(at):
        f.caption(1, "Main menu: click <b>Create</b>")
        sel = "header a:has-text('Create'), nav a:has-text('Create')"
        f.ring(sel, 6)
        at("c", 1.1)
        f.point(sel, 950)
        f.unring()
        f.click(sel, 150, nav=True)
    f.clip("create", create)

    def drive(at):
        f.caption(2, "Choose <b>Group Drive</b>")
        sel = ".cr-card:has-text('Group Drive')"
        f.ring(sel, 6)
        at("c", 1.0)
        f.point(sel, 850, .3, .45)
        f.unring()
        f.click(sel, 150, .3, .45, nav=True)
    f.clip("drive", drive)

    def name(at):
        f.caption(3, "Route details: the <b>Route name</b> is the only required field")
        f.ring("#title", 6)
        f.click("#title", 900)
        at("t", .1)
        f.type("Cameron Park Pizza Loop", per=50)
        f.unring()
    f.clip("name", name)

    def optional(at):
        f.caption(3, "Optional: a description, difficulty and tags help people find it")
        sel = "textarea[name=description]"
        at("t", 2.0)
        f.ring(sel, 6)
        f.click(sel, 800)
        f.type("An easy 7-mile loop through Cameron Park, with lunch at Round Table Pizza at the finish.", per=20)
        f.unring()
    f.clip("optional", optional)

    def tags(at):
        sel = "select[name=difficulty]"
        f.ring(sel, 6)
        f.point(sel, 500)
        at("d", -.1)
        pg.select_option(sel, "novice")
        f.js("tut.ripple()")
        at("t", .7)
        f.ring("input[name=tags]", 6)
        f.click("input[name=tags]", 550)
        f.type("loop, easy, lunch", per=30)
        f.unring()
    f.clip("tags", tags)

    def where(at):
        f.caption(3, "Optional: where it runs")
        f.scroll_to("input[name=start_address]", 190, 700)
        for sel, text, mark in (("input[name=start_address]", "McDonald's, 3356 Coach Ln., Cameron Park", "s"),
                                ("input[name=end_address]", "Round Table Pizza, 3370 Coach Ln., Cameron Park", "f"),
                                ("input[name=area_towns]", "Cameron Park", "w"),
                                ("input[name=area_counties]", "El Dorado", "c")):
            at(mark, .55)
            f.ring(sel, 5)
            f.click(sel, 300)
            f.type(text, per=5)
        f.unring()
    f.clip("where", where)

    def who(at):
        f.caption(3, "Who can see it: <b>Private</b> until you choose otherwise")
        f.scroll_to("input[name=visibility]", 210, 800)
        f.wait(.85)
        f.ring(f.js("""() => { const r = document.querySelector('input[name=visibility]').closest('fieldset')
                                .getBoundingClientRect(); return [r.left - 6, r.top - 6, r.width + 12, r.height + 12]; }"""))
        at("p", .9)
        f.point("input[name=visibility][value=private]", 850)
        at(1, .3)
        f.unring()
    f.clip("who", who)

    def dos(at):
        f.caption(4, "Do's and don'ts for route instructions")
        f.card(DOS)
        for i in range(3):
            at(str(i + 1), .1)
            f.js("i => tut.lightItem(i)", i)
    f.clip("dos", dos)

    def controls(at):
        f.js("i => tut.lightItem(i)", 3)
        at("5", .1)
        f.js("i => tut.lightItem(i)", 4)
    f.clip("controls", controls)

    def donts(at):
        f.card(DONTS)
        at("1", .1)
        f.js("i => tut.lightItem(i)", 0)
        at("2", .1)
        f.js("i => tut.lightItem(i)", 1)
    f.clip("donts", donts)

    def routetext(at):
        f.card("")
        f.caption(5, "Add the route text")
        f.wait(.4)
        f.scroll_to("#data", 300, 1100)
        f.wait(1.15)
        tab = pg.locator("text=/^\\s*Group\\s+drive\\s*$/").first
        f.ring(f.js("""() => { const e = [...document.querySelectorAll('a,button,label,span,div')].find(x =>
            /^\\s*Group\\s+drive\\s*$/.test(x.textContent) && x.getBoundingClientRect().width < 200);
            const r = e.getBoundingClientRect(); return [r.left - 4, r.top - 4, r.width + 8, r.height + 8]; }"""))
        at("g", .5)
        f.point(tab, 800)
        at(1, .2)
        f.unring()
    f.clip("routetext", routetext)

    def before(at):
        f.caption(5, "<b>[BEFORE]</b>: where to meet, and when")
        f.ring("#data", 4)
        f.click("#data", 800, .3, .1)
        at("t", .05)
        f.type("[BEFORE]\n", per=55)
        f.type(N.ROUTE_BEFORE[9:], total=4.6)
        f.unring()
    f.clip("before", before)

    def start(at):
        f.caption(5, "<b>[ROUTE]</b>: the start line, with its position after <b>||</b>")
        at("r", .05)
        f.type("[ROUTE]\n", per=55)
        at("b", .05)
        line = N.ROUTE_START.split("\n")[1]
        cut = line.index("||")
        f.type(line[:cut], per=30)
        at("p", .05)
        f.type(line[cut:] + "\n", per=75)
    f.clip("start", start)

    def turns1(at):
        f.caption(5, "The first turn: <b>0.00</b>, where the odometer is zeroed")
        first, second = N.ROUTE_TURNS_1.split("\n")[:2]
        at("a", .05)
        f.type(first[:7], per=120)
        f.type(first[7:] + "\n", per=40)
        f.caption(5, "One instruction per line: short, and at a landmark")
        at("b", .05)
        f.type(second + "\n", per=36)
    f.clip("turns1", turns1)

    def note(at):
        f.caption(5, "<b>NOTE |</b> lines aren't numbered")
        at("n", .05)
        f.type(N.ROUTE_NOTE, per=60)
    f.clip("note", note)

    def turns2(at):
        f.caption(5, "The cross street goes in parentheses")
        parts = N.ROUTE_TURNS_2.split("\n")
        for p, mark in zip(parts, "abcde"):
            at(mark, .05)
            f.type(p + "\n", per=30)
        f.type("\n", per=10)
    f.clip("turns2", turns2)

    def after(at):
        f.caption(5, "<b>[AFTER]</b>: the finish")
        at("a", .05)
        f.type(N.ROUTE_AFTER, total=2.8)
    f.clip("after", after)

    def mileages(at):
        f.caption(6, "Click <b>Map &amp; Measure</b>")
        sel = "a:has-text('Map & Measure'), button:has-text('Map & Measure')"
        f.ring(sel, 6)
        at("c", 1.0)
        f.point(sel, 900)
        f.unring()
        f.click(sel, 100, nav=True)
        f.js("() => window.scrollTo(0, 0)")
        f.wait(.6)
    f.clip("mileages", mileages)

    def result(at):
        f.caption(6, "Followed on the map, turn by turn")
        f.scroll_to("#mm-drive", 300, 900)
        f.wait(.95)
        at("f", .4)
        f.ring(f.js("""() => { const r = document.querySelector('#mm-drive').closest('.card').getBoundingClientRect();
                         return [r.left - 4, r.top - 4, r.width + 8, r.height + 8]; }"""))
        at(1, .1)
        f.unring()
    f.clip("result", result)

    def table(at):
        f.scroll_to("#mm-map", 70, 900)
        f.wait(.95)
        f.ring("#mm-map", 4)
        at("t", .1)
        f.ring(".mm-list", 4)
        at(1, .1)
        f.unring()
    f.clip("table", table)

    def place(at):
        f.caption(6, "A line without a road name: <b>Place</b> it on the map")
        f.wait(.35)
        f.js("tut.capTop(true)")
        f.scroll_to(".mm-list", 70, 900)
        f.wait(1)
        f.js("""() => new Promise(res => { const l = document.querySelector('.mm-list'), a = l.scrollTop,
                 b = l.scrollHeight - l.clientHeight, t0 = performance.now();
                 const step = now => { const t = Math.min(1, (now - t0) / 900); l.scrollTop = a + (b - a) * t * t * (3 - 2 * t);
                   t < 1 ? requestAnimationFrame(step) : res(); }; requestAnimationFrame(step); })""")
        f.wait(.3)
        row = pg.locator("tr:has(button[data-place])").last
        b = row.bounding_box()
        f.ring([b["x"] - 4, b["y"] - 4, b["width"] + 8, b["height"] + 8])
        at("p", .9)
        f.click(pg.locator("button[data-place]").last, 750)
        if "Click the map" not in pg.locator("#mm-placing").inner_text():
            raise SystemExit("Place didn't take the click")
        f.unring()
        f.js("""([la, lo]) => new Promise(res => { const m = window.__maps[0]; m.once('moveend', () => setTimeout(res, 150));
                 m.flyTo([la, lo], 17, {duration: 1.0}); })""", list(FINISH))
        x, y = f.latlng(*FINISH)
        f.js("([x, y, ms]) => tut.move(x, y, ms)", [x, y, 700])
        pg.mouse.move(x, y)
        f.wait(.15)
        f.js("tut.ripple()")
        pg.mouse.click(x, y)
        f.wait(.4)
        if "Measuring" not in pg.locator("#mm-placing").inner_text():
            raise SystemExit("Place didn't take the click")
        pg.wait_for_function("() => document.getElementById('mm-placing').hidden", timeout=20000)
        b = pg.locator("tr:has(button[data-place])").last.bounding_box()
        f.ring([b["x"] - 4, b["y"] - 4, b["width"] + 8, b["height"] + 8])
        at(1, .2)
        f.unring()
        f.js("""() => new Promise(res => { const m = window.__maps[0]; m.once('moveend', () => setTimeout(res, 100));
                 m.flyTo([38.6635, -120.958], 14, {duration: 1.0}); })""")
    f.clip("place", place)

    def use(at):
        f.js("tut.capTop(false)")
        f.caption(6, "Click <b>Use these in the editor</b>")
        f.scroll_to("#mm-use", 330, 900)
        f.wait(.95)
        f.ring(f.js("""() => { const r = document.querySelector('#mm-use').closest('.card, form').getBoundingClientRect();
                         return [r.left - 4, r.top - 4, r.width + 8, r.height + 8]; }"""))
        at("u", .9)
        f.point("#mm-use", 750)
        f.unring()
        f.click("#mm-use", 100, nav=True)
    f.clip("use", use)

    def editor(at):
        f.caption(6, "Mileages and positions are in the editor: click <b>Save</b>")
        f.scroll_to("#data", 160, 900)
        f.wait(.95)
        at("m", .2)
        f.ring("#data", 4)
        at("d", 1.0)
        f.scroll_to("input[name=driving_time]", 260, 800)
        f.wait(.85)
        f.ring(f.js("""() => { const b = document.querySelector('input[name=driving_time]').closest('label').getBoundingClientRect();
                         return [b.left - 6, b.top - 6, b.width + 12, b.height + 12]; }"""))
        at("s", 1.9)
        f.unring()
        f.js("([y, ms]) => tut.scrollTo(y, ms)", [0, 800])
        f.wait(.85)
        save = pg.get_by_role("button", name="Save", exact=True).first
        f.ring(f.js("""() => { const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === 'Save').getBoundingClientRect();
                         return [b.left - 6, b.top - 6, b.width + 12, b.height + 12]; }"""))
        f.point(save, 700)
        at("s", -.1)
        f.unring()
        f.click(save, 100, nav=True)
    f.clip("editor", editor)

    def outro(at):
        f.caption(None, "")
        f.wait(.6)
        f.card(OUTRO)
    f.clip("outro", outro)


if __name__ == "__main__":
    with sync_playwright() as pw:
        f = Film(pw)
        f.pg.goto(BASE + "/")
        f.js("() => { sessionStorage.clear(); }")
        f.pg.goto(BASE + "/")
        f.wait(1.5)
        if not STILLS:
            f.record()
        f.wait(.6)
        if ONLY:
            f.pg.goto(BASE + "/routes/new?kind=drive")
            f.pg.fill("#title", "Cameron Park Pizza Loop")
            f.pg.fill("#data", N.ROUTE_BEFORE + N.ROUTE_START + N.ROUTE_TURNS_1 + N.ROUTE_NOTE + N.ROUTE_TURNS_2 + N.ROUTE_AFTER)
        try:
            steps(f)
        finally:
            f.wait(1.5)
            if not STILLS:
                f.stop()
            else:
                (V / "timeline.json").write_text(json.dumps({"frames": [], "clips": f.timeline}))
        f.b.close()
