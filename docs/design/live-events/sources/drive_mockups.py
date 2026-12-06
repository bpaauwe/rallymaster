"""Drive mode mock-ups (design for 1.2.0, Dec 6, 2026), drawn with the app's own styles (as area_mockups.py).

A group drive read aloud on the driver's phone: each instruction when the car is close and again at
it, with a map of the car's position. Positions for instructions come from a measuring drive (Here
at each instruction) or pins on a map.

usage: python drive_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from poker_mockups import SITE_HEAD, phone_page  # noqa: E402

CSS = """<style>
 .mapbox{position:relative;overflow:hidden;background:#e8ece6;border-radius:12px;border:1px solid var(--line)}
 .mapbox .rd{position:absolute;background:#fff;box-shadow:0 0 0 1px #d6dbd2}
 .route{position:absolute;inset:0;width:100%;height:100%}
 .pin{position:absolute;width:22px;height:22px;border-radius:50%;background:#0f172a;color:#fff;border:2px solid #fff;
   box-shadow:0 1px 3px #0004;font:700 10px/18px Inter,Arial;text-align:center;transform:translate(-50%,-50%)}
 .pin.done{background:#94a3b8} .pin.next{background:#1d4ed8;width:26px;height:26px;line-height:22px;font-size:11px}
 .me{position:absolute;width:0;height:0;transform:translate(-50%,-60%)}
 .me i{position:absolute;left:-13px;top:-13px;width:26px;height:26px;border-radius:50%;background:#2563eb33}
 .me b{position:absolute;left:-8px;top:-10px;width:0;height:0;border-left:8px solid transparent;border-right:8px solid transparent;border-bottom:20px solid #1d4ed8;filter:drop-shadow(0 0 2px #fff)}
 .dist{font:800 44px/1 Inter,Arial;color:#1d4ed8;letter-spacing:-.02em}
 .instr{font:700 26px/1.2 Inter,Arial;color:#0f172a;margin:6px 0 0}
 .speaking{display:inline-flex;gap:6px;align-items:center;font-size:13px;font-weight:600;color:#1d4ed8;background:#eff6ff;border-radius:99px;padding:4px 10px}
 .upnext{border-top:1px solid var(--line);margin-top:14px}
 .upnext div{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--line);font-size:15px}
 .upnext .mi{flex:none;width:58px;color:var(--muted);font-variant-numeric:tabular-nums}
 .bigbtn,.ghost,.here{box-sizing:border-box}
 .bigbtn{display:block;width:100%;text-align:center;font:700 20px/1 Inter,Arial;padding:20px;border-radius:14px;border:0;background:var(--accent);color:#fff}
 .ghost{display:block;width:100%;text-align:center;font-weight:600;padding:12px;border-radius:12px;border:1px solid var(--line2);background:#fff;color:#334155}
 .ctl{display:flex;gap:8px;margin-top:14px} .ctl span{flex:1;text-align:center;padding:12px;border-radius:12px;border:1px solid var(--line2);background:#fff;font-weight:600}
 .boxtxt{border:1px solid var(--line);border-radius:12px;background:#fff;padding:12px 14px;font-size:15px;line-height:1.45}
 .boxtxt b.h{display:block;font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:4px}
 .odo{font:800 40px/1 ui-monospace,Menlo,monospace;letter-spacing:.02em}
 .here{display:block;width:100%;text-align:center;font:800 30px/1 Inter,Arial;padding:30px;border-radius:18px;border:0;background:#15803d;color:#fff}
 .done-row{display:flex;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line);font-size:14px}
 .ok{color:#15803d;font-weight:700} .qr{width:150px;height:150px;background:
   repeating-linear-gradient(90deg,#111 0 6px,#fff 6px 12px),repeating-linear-gradient(0deg,#111 0 6px,#fff 6px 12px);background-blend-mode:difference;border:8px solid #fff;outline:1px solid var(--line)}
 table.pos{width:100%;border-collapse:collapse;font-size:14px} table.pos td{padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
 table.pos tr.sel td{background:#eff6ff} .nopos{color:#b45309;font-size:13px}
</style>"""

ROADS = """<span class="rd" style="left:0;right:0;top:62%;height:9px;transform:rotate(-6deg)"></span>
<span class="rd" style="left:38%;top:0;bottom:0;width:8px;transform:rotate(12deg)"></span>
<span class="rd" style="left:70%;top:0;bottom:0;width:8px;transform:rotate(-4deg)"></span>
<span class="rd" style="left:0;right:0;top:24%;height:7px;transform:rotate(3deg)"></span>"""


def route_map(h, done=2, me=(46, 58), labels=True, sel=None, keys=("1", "2", "3", "4", "5", "6")):
    """The route's line (a measuring drive's track), its instructions' pins, and the car."""
    pts = [(8, 78), (22, 70), (40, 66), (46, 58), (52, 42), (66, 30), (74, 26), (90, 18)]
    line = " ".join(f"{x},{y}" for x, y in pts)
    pins = [(x, y, k) for (x, y), k in zip([(8, 78), (22, 70), (40, 66), (52, 42), (66, 30), (90, 18)], keys)]
    out = f'<div class="mapbox" style="height:{h}px">{ROADS}<svg class="route" viewBox="0 0 100 100" preserveAspectRatio="none">' \
          f'<polyline points="{line}" fill="none" stroke="#1d4ed8" stroke-width="1.6" stroke-opacity=".55" vector-effect="non-scaling-stroke" style="stroke-width:6px"/></svg>'
    for i, (x, y, k) in enumerate(pins):
        cls = ("next" if k == sel else "") if sel else "done" if i < done else "next" if i == done else ""
        out += f'<span class="pin {cls}" style="left:{x}%;top:{y}%">{k if labels else ""}</span>'
    if me:
        out += f'<span class="me" style="left:{me[0]}%;top:{me[1]}%;transform:translate(-50%,-50%) rotate(35deg)"><i></i><b></b></span>'
    return out + "</div>"


# 51. The group drive event's Drive mode section
event = SITE_HEAD + CSS + """<nav class="small muted">My events / Fall Colors Drive</nav>
<h1 style="margin:6px 0 14px">Fall Colors Drive</h1>
<section class="card" style="max-width:920px"><h2 style="margin-top:0">Drive mode</h2>
 <p style="margin:0 0 14px">Participants open this link on their phones. It reads each instruction aloud as they come up to it, and shows a map with their car on it. No account or sign-in, and the phone sends nothing back.</p>
 <div style="display:grid;grid-template-columns:1fr auto;gap:24px;align-items:start">
  <div class="stack" style="gap:12px">
   <label class="f"><span><b>Drive link</b></span>
    <div class="row" style="gap:8px;flex-wrap:nowrap"><input readonly value="https://rally.example.org/drive/K7M2QX" style="flex:1;font-family:ui-monospace,Menlo,monospace;font-size:13px"><button class="small">Copy</button></div></label>
   <div class="row" style="gap:8px"><button>Print QR code cards</button><button class="small">Make a new link</button><button class="small">Turn off</button></div>
   <p class="small muted" style="margin:0">Works from when the event is open until a week after its date. Write the link on an NFC tag to open it with a tap.</p>
   <div class="notice small"><b>12 of 14 instructions have a position</b>, and the route has a line from a measuring drive. Instructions without a position are spoken by mileage. <a href="#">Positions…</a> · <a href="#">Measure on a phone</a></div>
  </div>
  <div style="text-align:center"><div class="qr"></div><div class="small muted" style="margin-top:6px">Scan to open drive mode</div></div>
 </div>
</section></main></body></html>"""

# 52. Phone, start
start = phone_page(CSS + """<div class="eyebrow">Group drive · Saturday, October 17</div>
<h1 style="margin:0 0 12px">Fall Colors Drive</h1>
<div class="boxtxt"><b class="h">Before you go</b>Meet at the Grange hall, 9:30. Drivers' briefing at 9:45; first car leaves at 10:00. Fuel up before: no stations for 40 miles.</div>
<div class="row between" style="margin:16px 0 10px"><b>Read the instructions aloud</b><span class="tog" style="width:46px;height:28px;border-radius:99px;background:var(--accent);position:relative;display:inline-block"></span></div>
<span class="ghost" style="margin-bottom:12px">&#128264; Test the voice</span>
<span class="bigbtn">Start</span>
<p class="small muted" style="margin-top:12px">Put the phone in a mount and keep this page open: it keeps the screen on, and can't speak once the phone is locked. It works without signal once it's open; the map's roads need signal. Your position stays on your phone.</p>""")

# 53. Phone, driving
driving = phone_page(CSS + """<div style="margin:-6px -18px 12px">""" + route_map(300).replace('border-radius:12px;border:1px solid var(--line)', 'border-radius:0;border:0') + """</div>
<div class="row between"><span class="speaking">&#128266; Speaking</span><span class="small muted">4 of 14</span></div>
<div class="dist" style="margin-top:10px">0.3 mi</div>
<div class="instr">Left at the stop sign onto Oak Rd</div>
<div class="upnext">
 <div><span class="mi">2.1 mi</span><span>Right at the T onto County Rd 5</span></div>
 <div><span class="mi">5.6 mi</span><span>Regroup at the Rough and Ready store</span></div>
 <div><span class="mi">7.3 mi</span><span>Straight at the 4-way onto Bitney Springs Rd</span></div>
</div>
<div class="ctl"><span>&#128263; Mute</span><span>&#8635; Repeat</span></div>
<p class="tiny muted" style="margin-top:10px">Said at a quarter mile: "In a quarter mile: left at the stop sign onto Oak Road." Said again at the turn. Tap an instruction in the list if it's on the wrong one.</p>""")

# 54. Phone, at the finish
finish = phone_page(CSS + """<div style="margin:-6px -18px 12px">""" + route_map(220, done=6, me=(90, 18)).replace('border-radius:12px;border:1px solid var(--line)', 'border-radius:0;border:0') + """</div>
<span class="speaking">&#128266; Speaking</span>
<div class="instr" style="margin-top:12px">You've arrived: Bear River park</div>
<div class="boxtxt" style="margin-top:14px"><b class="h">At the finish</b>Lunch under the oaks from 12:30. Results and door prizes at 1:15. Thanks for driving!</div>
<span class="ghost" style="margin-top:16px">Done</span>""")

# 55. Phone, measure mode
measure = phone_page(CSS + """<div class="eyebrow">Measuring · Fall Colors Drive</div>
<div class="row between" style="align-items:flex-end;margin:6px 0 14px"><div><div class="small muted">Trip meter</div><div class="odo">7.284</div></div>
 <div class="small muted" style="text-align:right">mi since the start<br>GPS ±16 ft</div></div>
<div class="boxtxt" style="margin-bottom:12px"><b class="h">Next: instruction 7 · typed 7.30</b><span style="font-size:18px;font-weight:700">Straight at the 4-way onto Bitney Springs Rd</span></div>
<span class="here">Here</span>
<div class="row" style="gap:8px;margin-top:10px"><span class="ghost" style="flex:1">Skip this one</span><span class="ghost" style="flex:1">Undo last</span></div>
<h2 class="list-head" style="margin-top:18px">Measured</h2>
<div class="done-row"><span class="ok">&#10003;</span><b style="width:22px">6</b><span style="flex:1">Regroup at the store</span><span class="small">5.618 <span class="muted">(5.60)</span></span></div>
<div class="done-row"><span class="ok">&#10003;</span><b style="width:22px">5</b><span style="flex:1">Right at the T onto County Rd 5</span><span class="small">2.127 <span class="muted">(none)</span></span></div>
<div class="done-row"><span class="ok">&#10003;</span><b style="width:22px">4</b><span style="flex:1">Left at the stop sign onto Oak Rd</span><span class="small">1.206 <span class="muted">(1.20)</span></span></div>
<p class="tiny muted" style="margin-top:10px">Each Here saves the instruction's position and its mileage, to 1/1000 mile, from the trip meter; it replaces the typed mileage (in brackets). The drive is kept as the route's line. Nothing changes until Save version, back on the route; this works without signal.</p>""")

# 56. Positions page
positions = SITE_HEAD + CSS + """<nav class="small muted">My routes / Fall Colors Drive / positions</nav>
<div class="row between" style="margin:6px 0 14px"><h1 style="margin:0">Positions</h1><div class="row" style="gap:8px"><span class="small muted">3 changes not saved</span><button class="primary">Save version</button></div></div>
<div style="display:grid;grid-template-columns:420px 1fr;gap:18px;align-items:start">
 <section class="card" style="padding:0"><table class="pos">
  <tr><td><b>1</b></td><td>0.00</td><td>Start at the Grange hall</td><td class="small muted">38.9312, −121.0587</td></tr>
  <tr><td><b>2</b></td><td>0.45</td><td>Right onto Main St</td><td class="small muted">38.9340, −121.0551</td></tr>
  <tr><td><b>3</b></td><td>0.90</td><td>Left at the light onto Hwy 49</td><td class="small muted">38.9361, −121.0490</td></tr>
  <tr class="sel"><td><b>4</b></td><td>1.20</td><td>Left at the stop sign onto Oak Rd</td><td class="small" style="color:#1d4ed8">Drag the pin, or click the map</td></tr>
  <tr><td><b>5</b></td><td>2.10</td><td>Right at the T onto County Rd 5</td><td class="small muted">38.9412, −121.0360</td></tr>
  <tr><td><b>6</b></td><td>5.60</td><td>NOTE: Regroup at the store</td><td class="nopos">no position</td></tr>
  <tr><td><b>7</b></td><td>7.30</td><td>Straight at the 4-way</td><td class="nopos">no position</td></tr>
 </table></section>
 <div>""" + route_map(470, me=None, sel="4", keys=("1", "2", "3", "4", "5", "8")) + """
  <p class="small muted">Search for a place, then click or drag the pin for the selected instruction. The line is the route's measuring drive. Or measure the route on a phone: <a href="#">Measure mode</a>.</p></div>
</div></main></body></html>"""

BOARDS = {"51. Group drive event, Drive mode": (event, 1280, 520), "52. Phone, drive mode, start": (start, 390, 844),
          "53. Phone, drive mode, driving": (driving, 390, 844), "54. Phone, drive mode, at the finish": (finish, 390, 844),
          "55. Phone, measure mode": (measure, 390, 844), "56. Positions page": (positions, 1280, 640)}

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
