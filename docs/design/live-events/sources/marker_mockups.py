"""Course marker rally mock-ups (design, Dec 3, 2026), drawn with the app's own styles (as poker_mockups.py).

usage: python marker_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from poker_mockups import SITE_HEAD, phone_page  # noqa: E402

MK_CSS = """<style>
 .mk{display:flex;gap:12px;align-items:flex-start;padding:12px;border:1px solid var(--line);border-radius:10px;background:#fff;margin-top:8px}
 .mk .sign{flex:none;width:52px;height:52px;border-radius:8px;background:#fde047;border:2px solid #111;display:flex;align-items:center;justify-content:center;
   font:800 15px/1 Inter,Arial;color:#111;text-align:center}
 .mk .msg{font-size:15px} .mk .w{font-size:12px;color:var(--muted);margin-top:3px}
 .bigsign{width:200px;height:200px;margin:0 auto;border-radius:18px;background:#fde047;border:5px solid #111;display:flex;align-items:center;justify-content:center;
   font:800 54px/1 Inter,Arial;color:#111}
 .on{color:#15803d} .off{color:#b91c1c} .pts{font-weight:700;font-variant-numeric:tabular-nums}
 .chipon{font-size:12px;font-weight:700;border-radius:99px;padding:2px 8px;background:#dcfce7;color:#166534}
 .chipoff{font-size:12px;font-weight:700;border-radius:99px;padding:2px 8px;background:#fee2e2;color:#991b1b}
 .compass{position:absolute;width:0;height:0}
</style>"""

TRACK = '<div class="track"><span class="dot"></span>Tracking on · keep this screen on</div>'

# 34. Marker editor
editor = phone_page(MK_CSS + """<div class="bar"><a href="#">&larr; Markers</a><span class="keyc">M7</span></div>
<div class="eyebrow">Marker 7 of 14 · off course</div>
<div class="fld"><b>Name teams see</b><input value="CM 7"></div>
<div class="fld"><b>Message <span class="muted" style="font-weight:400">(optional, shown when found)</span></b><textarea rows="2">Turn left at the next stop sign</textarea></div>
<div class="fld"><b>Kind</b><div class="seg3"><span>On course</span><span class="on" style="background:#b91c1c">Off course</span><span>Message only</span></div></div>
<div class="fld"><b>Points</b><div class="row" style="gap:10px;align-items:center"><span class="stepper"><span>−</span><span class="v">−3</span><span>+</span></span>
 <span class="small muted">Trap</span><input value="Mill Rd" style="flex:1;min-width:0;padding:9px;border:1px solid var(--line2);border-radius:8px"></div>
 <span class="hint">The trap groups off-course markers on the same wrong road, for the trap report.</span></div>
<div class="fld"><b>Radius</b><div class="row" style="gap:10px;align-items:center"><span class="stepper"><span>−</span><span class="v">120</span><span>+</span></span><span class="small muted">ft · 50 to 300</span></div></div>
<div class="fld"><b>Direction</b><div class="seg3"><span>Any</span><span class="on">Set</span><span>Use my travel</span></div>
 <span class="hint">Counts only for a car heading 85° (east), give or take 60°. Drag the arrow, or type degrees.</span></div>
<div class="fld"><b>Position</b>
 <div class="gps"><span><b>Captured</b> · ±5 m · 18 readings</span><button style="flex:none">Capture again</button></div>
 <div class="minimap"><span class="rd" style="left:0;right:0;top:46%;height:12px"></span><span class="rd" style="left:62%;top:46%;bottom:0;width:10px"></span>
  <span class="pin" style="background:#b91c1c"></span><span style="position:absolute;left:calc(58% - 44px);top:calc(40% - 36px);width:104px;height:104px;border-radius:50%;border:2px dashed #b91c1c;opacity:.6"></span>
  <span style="position:absolute;left:calc(58% - 6px);top:calc(40% + 2px);font:800 30px/1 Arial;color:#1d4ed8;transform:rotate(85deg)">↑</span></div></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; next marker</button></div>
<div class="savebar"><span><b>2 changes</b> not saved</span><button>Save version</button></div>""")

# 35. Team phone, running
found = [("CM 9", "Bear right at the fork", "10:41"), ("CM 8", "", "10:36"), ("CM 7", "Turn left at the next stop sign", "10:29"),
         ("CM 4", "Count the bridges: you'll need the number at the finish", "10:12"), ("CM 1", "", "9:58")]
running = phone_page(MK_CSS + TRACK + """
<div class="eyebrow">Car 12 · Gravel Travelers</div>
<h1 style="margin:0">Gold Country Markers</h1>
<p class="small muted" style="margin:6px 0 4px">Drive the route with this page open. Markers show here as you pass them; points are revealed with the results.</p>
<h2 class="list-head" style="margin-top:18px">Markers found · 5</h2>""" + "".join(
    f'<div class="mk"><span class="sign">{n}</span><span><div class="msg">{m or "<span class=muted>No message</span>"}</div><div class="w">{t}</div></span></div>'
    for n, m, t in found))

# 36. Marker found
arrive = phone_page(MK_CSS + TRACK + """<div style="text-align:center;margin-top:60px">
 <div class="eyebrow" style="text-align:center">Marker found · 10:41</div>
 <div class="bigsign" style="margin-top:16px">CM 9</div>
 <p style="font-size:24px;font-weight:700;margin:26px 0 4px">Bear right at the fork</p>
 <button class="primary" style="margin-top:30px;height:50px;width:100%">Back to the markers</button>
</div>""")

# 37. Live board
teams = [(n, name, on, off, 5 * on - 3 * off, seen, late) for n, name, on, off, seen, late in (
    ("12", "Gravel Travelers", 5, 1, "1 min ago", ""), ("5", "Dust Devils", 6, 0, "just now", ""),
    ("7", "Map Readers", 4, 2, "2 min ago", ""), ("21", "Rally Rookies", 2, 3, "7 min ago", "late"))]
board = SITE_HEAD + MK_CSS + """<nav class="small muted">My events / Gold Country Markers</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a class="on">Live board</a><a>Results</a><a>Event page</a></nav>
<div class="row between" style="align-items:baseline"><h1 style="margin:0">Live board</h1><span class="muted small">Running · refreshed 10:52:14 · 9 on course, 5 off course</span></div>
<div class="mapbox" style="margin:14px 0">
 <span class="rd" style="left:0;right:0;top:55%;height:10px;transform:rotate(-6deg)"></span><span class="rd" style="left:30%;top:0;bottom:0;width:9px;transform:rotate(12deg)"></span>
 <span class="rd" style="left:68%;top:0;bottom:0;width:9px"></span><span class="rd" style="left:45%;top:20%;width:30%;height:8px;transform:rotate(25deg)"></span>
 """ + "".join(f'<span class="st" style="left:{x}%;top:{y}%;background:{"#16a34a" if on else "#dc2626"}"></span>'
               for x, y, on in ((10, 58, 1), (22, 55, 1), (31, 30, 1), (40, 53, 1), (52, 50, 1), (64, 47, 1), (69, 22, 1), (80, 45, 1), (90, 43, 1),
                                (31, 10, 0), (50, 26, 0), (60, 34, 0), (69, 75, 0), (85, 70, 0))) + """
 <span class="car" style="left:36%;top:44%">12</span><span class="car" style="left:58%;top:49%">5</span><span class="car late" style="left:57%;top:30%">21</span><span class="car" style="left:69%;top:36%">7</span>
</div>
<table class="t"><tr><th>Car</th><th>Team</th><th>On course</th><th>Off course</th><th>Total so far</th><th>Last heard</th><th></th></tr>""" + "".join(
    f'<tr><td><b>{n}</b></td><td>{name}</td><td class="on">{on} found</td><td class="off">{off} found</td><td class="pts">{tot:+d}</td>'
    f'<td>{seen} {"<span class=flag>no position for 7 min</span>" if late else ""}</td><td><button class="small">Award by hand…</button></td></tr>'
    for n, name, on, off, tot, seen, late in teams) + "</table></main></body></html>"

# 38. Results
res = [(p, n, name, on, off, 5 * on - 3 * off) for p, n, name, on, off in (
    (1, "5", "Dust Devils", 6, 0), (2, "12", "Gravel Travelers", 5, 1), (3, "7", "Map Readers", 4, 2), (4, "21", "Rally Rookies", 2, 3))]
results = SITE_HEAD + MK_CSS + """<nav class="small muted">My events / Gold Country Markers</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a>Live board</a><a class="on">Results</a><a>Event page</a></nav>
<h1 style="margin:0 0 4px">Results</h1><p class="muted" style="margin:0 0 14px">9 on-course markers (+5) · 5 off-course (−3) · 4 teams · ties: fewer off-course first</p>
<div style="display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:start">
<table class="t"><tr><th>Place</th><th>Car</th><th>Team</th><th>On course</th><th>Off course</th><th>Total</th></tr>""" + "".join(
    f'<tr><td><b>{p}</b></td><td>{n}</td><td>{name}</td><td class="on">{on} of 9 <span class="small">({on * 5:+d})</span></td>'
    f'<td class="off">{off} <span class="small">({-3 * off:+d})</span></td><td class="pts">{tot}</td></tr>' for p, n, name, on, off, tot in res) + """</table>
<section class="card" style="margin:0"><h2 style="margin-top:0">Trap report</h2>
 <p class="small" style="margin:0 0 4px"><b>Mill Rd</b> (CM 7, CM 12) <span class="chipoff">caught 3</span><br><span class="muted">Gravel Travelers, Map Readers, Rally Rookies</span></p>
 <p class="small" style="margin:10px 0 4px"><b>Quarry Loop</b> (CM 10) <span class="chipoff">caught 2</span><br><span class="muted">Map Readers, Rally Rookies</span></p>
 <p class="small" style="margin:10px 0 4px"><b>Ridge Rd</b> (CM 13, CM 14) <span class="chipon">caught none</span></p>
 <h3 style="margin:16px 0 6px;font-size:15px">On-course markers most missed</h3>
 <p class="small" style="margin:0">CM 8 · missed by 4 <span class="muted">(every team)</span><br>CM 11 · missed by 3 <span class="muted">(all but Dust Devils)</span><br>
  CM 5 · missed by 2 <span class="muted">(Map Readers, Rally Rookies)</span><br><span class="muted">All 9, with each team, in the CSV.</span></p>
</section></div></main></body></html>"""

# 39. Marker rules
rules = SITE_HEAD + """<nav class="small muted">My events / Gold Country Markers</nav>
<h1 style="margin:6px 0 14px">Gold Country Markers</h1>
<section class="card" style="max-width:760px"><h2 style="margin-top:0">Marker rules</h2>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Show points to teams</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> With the results: teams see markers and messages as they find them, points at the end</label>
  <label style="display:block;margin:6px 0"><input type="radio"> As they're found: each marker shows its points, and teams know when they've gone off course</label></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Exact ties</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> Fewer off-course markers first, then share the place</label>
  <label style="display:block;margin:6px 0"><input type="radio"> Share the place</label></fieldset>
 <p class="small muted">Each marker counts once per team. Off-course penalties stand. Markers count in any order. Points, radius and direction are set on each marker in the Markers editor.</p>
 <label><b>Keep positions for</b> <input type="number" value="30" style="width:70px"> days after the event closes</label>
 <p><button class="primary">Save marker rules</button></p></section></main></body></html>"""

BOARDS = {"34. Phone, marker editor": (editor, 390, 844), "35. Phone, course marker rally": (running, 390, 844),
          "36. Phone, marker found": (arrive, 390, 844), "37. Live board, course marker rally": (board, 1280, 820),
          "38. Results, course marker rally": (results, 1280, 560), "39. Marker rules": (rules, 1280, 560)}

if __name__ == "__main__":
    import tempfile
    from playwright.sync_api import sync_playwright
    out = pathlib.Path(sys.argv[1])
    tmp = pathlib.Path(tempfile.mkdtemp())
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, (html, w, h) in BOARDS.items():
            f = tmp / "board.html"
            f.write_text(html)
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1)
            pg.goto(f.as_uri())
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(out / f"{name}.png"), full_page=w > 500)
            pg.close()
            print(name)
        b.close()
