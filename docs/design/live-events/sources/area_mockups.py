"""Event area mock-ups (design for 1.1.1, Dec 5, 2026), drawn with the app's own styles (as clue_mockups.py).

An event can have an event area: the smallest circle around its stops, plus a margin. A team whose
phone goes outside it is warned on the phone and flagged on the live board. No penalty.

usage: python area_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from poker_mockups import SITE_HEAD, phone_page  # noqa: E402

AREA_CSS = """<style>
 .area{position:absolute;border-radius:50%;border:3px dashed #1d4ed8;background:#1d4ed80d}
 .area.inner{border:2px dotted #64748b;background:none}
 .mk{position:absolute;width:20px;height:20px;border-radius:5px;background:#0f172a;color:#fff;border:2px solid #fff;box-shadow:0 1px 3px #0004;
   font:700 9px/16px Inter,Arial;text-align:center;transform:translate(-50%,-50%)}
 .mapbox .car{transform:translate(-50%,-50%)}
 .ctr{position:absolute;width:10px;height:10px;border-radius:50%;background:#1d4ed8;transform:translate(-50%,-50%)}
 .lab{position:absolute;font:600 12px Inter,Arial;color:#1e3a8a;background:#ffffffd9;border-radius:6px;padding:2px 6px;transform:translate(-50%,-50%)}
 .tog2{display:inline-block;width:46px;height:28px;border-radius:99px;background:var(--accent);position:relative;vertical-align:middle;flex:none}
 .tog2:after{content:"";position:absolute;right:3px;top:3px;width:22px;height:22px;border-radius:50%;background:#fff}
 .out{margin:-4px -16px 14px;padding:14px 16px;background:#b91c1c;color:#fff}
 .out .h{display:block;font-size:18px;font-weight:700;margin-bottom:6px} .out p{margin:0 0 10px;font-size:15px;line-height:1.45}
 .out a{display:block;text-align:center;background:#fff;color:#b91c1c;font-weight:700;border-radius:10px;padding:12px;text-decoration:none}
 .arrow{display:inline-block;transform:rotate(135deg);font-size:20px;margin-right:6px}
 .tiles{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:12px 0 14px}
 .tile{border:1px solid var(--line);border-radius:12px;background:#fff;padding:12px 14px} .tile span{font-size:13px;color:var(--muted)} .tile b{display:block;font-size:26px}
 .tile.warn{background:#fff7ed;border-color:#fdba74} .tile.warn span,.tile.warn b{color:#9a3412}
 .found{display:flex;gap:10px;align-items:center;padding:10px;border:1px solid var(--line);border-radius:10px;background:#fff;margin-top:8px}
 .sign{flex:none;width:52px;height:38px;border-radius:6px;background:#fde047;border:2px solid #111;font:800 13px/34px Inter,Arial;text-align:center}
</style>"""


def stops_map(height, cars=(), center_label=True):
    """The stops (P1..P8), the event area (dashed) and the stops' own circle (dotted), on a plain map."""
    stops = [(30, 70, "S"), (38, 46, "2"), (47, 58, "3"), (55, 34, "4"), (62, 52, "5"), (70, 30, "6"), (64, 70, "7"), (74, 56, "F")]
    roads = """<span class="rd" style="left:0;right:0;top:57%;height:10px;transform:rotate(-8deg)"></span>
 <span class="rd" style="left:34%;top:0;bottom:0;width:9px;transform:rotate(14deg)"></span>
 <span class="rd" style="left:66%;top:0;bottom:0;width:9px;transform:rotate(-6deg)"></span>
 <span class="rd" style="left:0;right:0;top:24%;height:8px;transform:rotate(4deg)"></span>"""
    # the stops' circle, and the area: the same center, plus the margin
    return f"""<div class="mapbox" style="height:{height}px">{roads}
 <span class="area" style="left:calc(52% - {height * .48}px);top:calc(50% - {height * .48}px);width:{height * .96}px;height:{height * .96}px"></span>
 <span class="area inner" style="left:calc(52% - {height * .33}px);top:calc(50% - {height * .33}px);width:{height * .66}px;height:{height * .66}px"></span>
 <span class="ctr" style="left:52%;top:50%"></span>
 """ + "".join(f'<span class="mk" style="left:{x}%;top:{y}%">{k}</span>' for x, y, k in stops) + "".join(
        f'<span class="car{" late" if late else ""}" style="left:{x}%;top:{y}%">{n}</span>' for n, x, y, late in cars) + (
        f'<span class="lab" style="left:52%;top:calc(50% - {height * .48}px)">Event area · 6.4 mi across</span>' if center_label else "") + "</div>"


# 48. The event area on the event page
event = SITE_HEAD + AREA_CSS + """<nav class="small muted">My events / Gold Country Markers</nav>
<h1 style="margin:6px 0 14px">Gold Country Markers</h1>
<section class="card" style="max-width:900px"><h2 style="margin-top:0">Event area</h2>
 <label style="display:flex;gap:12px;align-items:center;margin:0 0 6px"><span class="tog2"></span>
  <span><b>Warn teams that leave the event area</b><br><span class="small muted">A team's phone warns it when it goes outside the circle, and the live board flags the team. Nothing comes off its score.</span></span></label>
 <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:start;margin-top:14px">
  """ + stops_map(360) + """
  <div>
   <p style="margin:0 0 12px">A circle <b>6.4 mi across</b> around the <b>8 markers</b>, with a <b>1 mi</b> margin.</p>
   <label style="display:flex;gap:8px;align-items:center"><b>Margin</b> <input type="number" value="1" step="0.25" style="width:80px"> <span>mi</span></label><p class="small muted" style="margin:4px 0 0">Past the outermost markers, ¼ to 10 miles.</p>
   <p class="small muted" style="margin:12px 0 0">Leave room for wrong turns and for parking near a stop on the edge. The dotted circle is the markers' own; the dashed one, with the margin, is where teams are warned.</p>
   <p class="small muted" style="margin:10px 0 0">The circle follows the route's markers, and is fixed once the event is active. Positions are sent only while the event runs, and only organizers see them.</p>
   <button class="primary" style="margin-top:14px">Save event area</button>
  </div></div>
</section></main></body></html>"""

# 49. The team's phone, outside the area
phone = phone_page(AREA_CSS + """<div class="out"><span class="h">You're outside the event area</span>
 <p><span class="arrow">↑</span>About <b>0.6 mi</b> past the edge. Head <b>southeast</b> to get back.</p>
 <a href="#">Show the way back</a></div>
<div class="track"><span class="dot"></span>Tracking on · keep this screen on</div>
<div class="eyebrow">Car 33 · Sidewinders</div>
<h1 style="margin:0">Gold Country Markers</h1>
<h2 class="list-head" style="margin-top:18px">Markers found · 3</h2>
<div class="found"><span class="sign">CM 3</span><span><b>Count the water wheels at the mill</b><br><span class="small muted">10:31 AM</span></span></div>
<div class="found"><span class="sign">CM 2</span><span><b>Keep going</b><br><span class="small muted">10:22 AM</span></span></div>
<div class="found"><span class="sign">CM 1</span><span class="small muted">10:14 AM</span></div>
<p class="small muted" style="margin-top:16px">The warning goes away once you're back inside. Nothing comes off your score for leaving the area.</p>""")

# 50. The live board
rows = [("12", "Gravel Travelers", "5", "+25", "1 min ago", ""), ("5", "Dust Devils", "4", "+17", "2 min ago", ""),
        ("7", "Map Readers", "4", "+17", "just now", ""), ("33", "Sidewinders", "3", "+12", "just now", "outside the area · 6 min"),
        ("21", "Rally Rookies", "4", "+20", "8 min ago", "")]
board = SITE_HEAD + AREA_CSS + """<nav class="small muted">My events / Gold Country Markers / live board</nav>
<nav class="live-tabs" style="margin:10px 0 4px"><a class="on">Live board</a><a>Results</a><a>Event page</a></nav>
<div class="tiles"><div class="tile"><span>Teams</span><b>5</b></div><div class="tile"><span>Markers found</span><b>20</b></div>
 <div class="tile"><span>Off-course markers</span><b>2</b></div><div class="tile warn"><span>Outside the area</span><b>1</b></div>
 <div class="tile"><span>No position 5+ min</span><b>1</b></div></div>
<div style="display:grid;grid-template-columns:1.2fr 1fr;gap:20px;align-items:start">
""" + stops_map(440, cars=[("12", 60, 40, False), ("5", 48, 62, False), ("7", 66, 64, False), ("33", 94, 16, True), ("21", 36, 52, False)],
               center_label=False) + """
<table class="t"><tr><th>Car</th><th>Team</th><th>Found</th><th>Total</th><th>Heard</th></tr>""" + "".join(
    f'<tr><td>{n}</td><td><b>{name}</b>{f"<div style=margin-top:4px><span class=flag>{flag}</span></div>" if flag else ""}</td>'
    f'<td>{f}</td><td style="font-variant-numeric:tabular-nums">{t}</td><td class="small muted">{h}</td></tr>' for n, name, f, t, h, flag in rows) + """</table>
</div>
<p class="small muted">The dashed circle is the event area. A team is flagged when its last two positions are outside it, and the flag clears when it's back.
 On the team's page: "Outside the area 10:42 to 10:55".</p>
</main></body></html>"""

BOARDS = {"48. Event area on the event page": (event, 1280, 560), "49. Phone, outside the event area": (phone, 390, 844),
          "50. Live board, a team outside the area": (board, 1280, 640)}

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
            pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
            pg.close()
            print(name)
        b.close()
