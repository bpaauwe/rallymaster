"""Clue trail mock-ups (design for 1.1.0, Dec 4, 2026; revised Dec 5), drawn with the app's own styles
(as marker_mockups.py).

A clue trail (the club's "hide and seek"): teams start at a place, and each place they find shows the
clue to the next one, until the last clue leads to the finish. Teams pick their own roads, and may have
to leave the car and walk to find a place. It isn't a race: places found earn points, hints cost some.

usage: python clue_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from poker_mockups import SITE_HEAD, phone_page  # noqa: E402

CL_CSS = """<style>
 .photo{width:100%;aspect-ratio:4/3;border-radius:12px;position:relative;overflow:hidden;background:linear-gradient(180deg,#c9dcec 0 52%,#6f8f4e 52%)}
 .photo .oak{position:absolute;left:58%;top:6%;width:46%;height:56%;border-radius:50%;background:radial-gradient(circle at 40% 40%,#4d6b34,#2f4721)}
 .photo .trunk{position:absolute;left:76%;top:48%;width:6%;height:20%;background:#5b4330}
 .photo .stone{position:absolute;left:22%;top:34%;width:30%;height:42%;background:linear-gradient(90deg,#9ca3af,#d1d5db 45%,#9ca3af);border-radius:46% 46% 4px 4px;
   box-shadow:2px 3px 0 #6b7280}
 .photo .stone:before{content:"ELIZA\\A 1831 – 1902";white-space:pre;position:absolute;left:0;right:0;top:34%;text-align:center;font:700 13px/1.3 Georgia,serif;color:#4b5563}
 .photo .s2,.photo .s3{position:absolute;top:50%;width:11%;height:22%;background:#a8aeb6;border-radius:40% 40% 3px 3px}
 .photo .s2{left:6%} .photo .s3{left:62%;top:58%;height:16%}
 .photo.church{background:linear-gradient(180deg,#a9cdea 0 60%,#7c8f5a 60%)}
 .photo.church .nave{position:absolute;left:30%;top:36%;width:42%;height:34%;background:#f3efe6;clip-path:polygon(0 30%,50% 0,100% 30%,100% 100%,0 100%)}
 .photo.church .spire{position:absolute;left:46%;top:6%;width:10%;height:40%;background:#f3efe6;clip-path:polygon(50% 0,100% 40%,100% 100%,0 100%,0 40%)}
 .photo.church .door{position:absolute;left:47%;top:56%;width:8%;height:14%;background:#7c2d12;border-radius:40% 40% 0 0}
 .photo .cap{position:absolute;left:8px;bottom:8px;font-size:11px;font-weight:600;color:#fff;background:#0009;border-radius:5px;padding:2px 6px}
 .clue{font-size:17px;line-height:1.5;margin:14px 0 0}
 .story{font-size:15px;line-height:1.55;color:#334155}
 .prog{display:flex;gap:4px;margin:4px 0 12px} .prog i{flex:1;height:6px;border-radius:9px;background:#e2e8f0} .prog i.d{background:#16a34a} .prog i.c{background:var(--accent)}
 .clock{display:flex;justify-content:space-between;align-items:center;font-size:14px;color:var(--muted);margin:0 0 6px}
 .clock b{font-variant-numeric:tabular-nums;color:#0f172a;font-size:16px}
 .hintbtn{background:#fff;border:1px solid var(--line2);color:#334155}
 .found{border:1px solid #bbf7d0;background:#f0fdf4;border-radius:12px;padding:14px;margin-top:14px}
 .found h2{margin:0 0 6px;font-size:20px} .ok{color:#166534;font-weight:700;font-size:13px;text-transform:uppercase;letter-spacing:.05em}
 .near{border:1px solid #fde68a;background:#fffbeb;border-radius:12px;padding:14px;margin-top:14px}
 .order{display:grid;grid-template-columns:auto repeat(7,1fr);gap:4px;font-size:13px;margin-top:8px}
 .order span{padding:6px 4px;text-align:center;border-radius:6px;background:#f1f5f9} .order .h{background:none;font-weight:700;text-align:left;color:var(--muted)}
 .order .s{background:#dcfce7;color:#166534;font-weight:700} .order .f{background:#1e293b;color:#fff;font-weight:700}
 .dots{display:flex;gap:4px;align-items:center} .dots i{width:16px;height:16px;border-radius:50%;background:#e2e8f0;display:inline-block}
 .dots i.d{background:#16a34a} .dots i.c{background:var(--accent);box-shadow:0 0 0 3px #1d4ed833} .dots i.h{background:#f59e0b}
</style>"""

PHOTO_GRAVE = '<div class="photo"><span class="oak"></span><span class="trunk"></span><span class="s2"></span><span class="stone"></span><span class="s3"></span><span class="cap">Clue photo</span></div>'
PHOTO_CHURCH = '<div class="photo church"><span class="spire"></span><span class="nave"></span><span class="door"></span><span class="cap">Clue photo</span></div>'


# 40. Place editor (phone)
editor = phone_page(CL_CSS + """<div class="bar"><a href="#">&larr; Places</a><span class="keyc">P4</span></div>
<div class="eyebrow">Place 4 of 7</div>
<div class="fld"><b>Name <span class="muted" style="font-weight:400">(teams see it once they find the place)</span></b><input value="Eliza Wren's headstone, Pioneer Cemetery"></div>
<div class="fld"><b>Clue to this place</b><textarea rows="4">She crossed the plains in 1852 and taught the camp's children to read. Find where she rests in the shade of the great oak.</textarea>
 <div class="row" style="gap:10px;align-items:center"><span style="flex:none;width:64px;height:48px;border-radius:8px;background:linear-gradient(180deg,#c9dcec 0 52%,#6f8f4e 52%)"></span><button>Replace photo</button><span class="small muted">optional</span></div>
 <span class="hint">Write the clue so it works from anywhere: teams may come from different places if the order differs per team.</span></div>
<div class="fld"><b>When they find it <span class="muted" style="font-weight:400">(optional)</span></b><textarea rows="3">Eliza Wren ran the first school in Placerville from a tent on Main Street. Her pupils raised this stone.</textarea></div>
<div class="fld"><b>How it's found</b><div class="seg3" style="grid-template-columns:1fr 1fr"><span class="on">We've found it</span><span>Automatic</span></div>
 <span class="hint">The team presses <b>We've found it</b> at the place. Automatic suits a place seen from the road; for one found on foot, the button is surer.</span></div>
<div class="fld"><b>Check question <span class="muted" style="font-weight:400">(optional)</span></b><input value="What year was Eliza born?">
 <div class="row" style="gap:8px;align-items:center"><span class="small muted">Answer</span><input value="1831" style="flex:1;font-size:16px;padding:10px"></div>
 <span class="hint">Asked when they're near. Only someone standing at the stone can answer it.</span></div>
<div class="fld"><b>Hint <span class="muted" style="font-weight:400">(optional, costs points)</span></b><input value="The oak is by the back gate, off Coloma St."></div>
<div class="fld"><b>Radius</b><div class="row" style="gap:10px;align-items:center"><span class="stepper"><span>−</span><span class="v">60</span><span>+</span></span><span class="small muted">ft · on foot</span></div></div>
<div class="fld"><b>Position</b><div class="gps"><span><b>Captured</b> · ±4 m · 22 readings</span><button style="flex:none">Capture again</button></div></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; next place</button></div>
<div class="savebar" style="position:static"><span><b>1 change</b> not saved</span><button>Save version</button></div>""")

# 41. A team's current clue
clue = phone_page(CL_CSS + """<div class="eyebrow">Car 12 · Gravel Travelers</div>
<div class="clock"><span>Clue 4 of 7</span><span><b>28</b> points</span></div>
<div class="prog"><i class="d"></i><i class="d"></i><i class="d"></i><i class="c"></i><i></i><i></i><i></i></div>
""" + PHOTO_GRAVE + """
<p class="clue">She crossed the plains in 1852 and taught the camp's children to read. Find where she rests in the shade of the great oak.</p>
<button class="primary big" style="width:100%;margin-top:18px;height:54px;font-size:17px">We've found it</button>
<div class="row" style="gap:8px;margin-top:10px"><button class="hintbtn" style="flex:1;height:46px">Hint (−2 pts)</button><button class="hintbtn" style="flex:1;height:46px">Show on a map (−6)</button></div>
<p class="small muted" style="margin-top:14px">Take your time, and drive and walk any way you like. Press <b>We've found it</b> when you're standing at the place: your phone checks you're within 60 ft.</p>
<p style="margin-top:18px;text-align:center"><a href="#" style="color:#b91c1c;font-weight:600">Lost? Show us the way to the finish</a></p>""")

# 42. Near the place: the check question
check = phone_page(CL_CSS + """<div class="eyebrow">Car 12 · Gravel Travelers</div>
<div class="clock"><span>Clue 4 of 7</span><span><b>28</b> points</span></div>
<div class="prog"><i class="d"></i><i class="d"></i><i class="d"></i><i class="c"></i><i></i><i></i><i></i></div>
<div class="near"><div class="ok" style="color:#92400e">You're at the place</div>
 <p style="margin:8px 0 10px;font-size:17px"><b>What year was Eliza born?</b></p>
 <input value="1831" style="width:100%;box-sizing:border-box;font-size:20px;padding:12px;border:1px solid var(--line2);border-radius:10px">
 <button class="primary big" style="width:100%;margin-top:12px;height:52px">Check</button>
 <p class="small muted" style="margin:10px 0 0">The answer is at the place itself. Try as often as you like.</p></div>
<div class="near" style="background:#fef2f2;border-color:#fecaca;margin-top:12px"><div class="ok" style="color:#991b1b">Not there yet</div>
 <p class="small" style="margin:6px 0 0">Pressed somewhere else, <b>We've found it</b> says only "Not here yet. Keep looking." It never says how far, so it can't be played as hot and cold.</p></div>""")

# 43. Place found: what it is, then the next clue
found = phone_page(CL_CSS + """<div class="eyebrow">Car 12 · Gravel Travelers</div>
<div class="clock"><span>Found 4 of 7</span><span><b>38</b> points</span></div>
<div class="prog"><i class="d"></i><i class="d"></i><i class="d"></i><i class="d"></i><i></i><i></i><i></i></div>
<div class="found"><div class="ok">Found · +10 points</div><h2>Eliza Wren's headstone</h2>
 <p class="story" style="margin:0">Eliza Wren ran the first school in Placerville from a tent on Main Street. Her pupils raised this stone.</p></div>
<h2 class="list-head" style="margin-top:20px">Your next clue</h2>
""" + PHOTO_CHURCH + """
<p class="clue">Its bell was cast from the miners' own gold pans. Ring it, if you can find the rope.</p>
<button class="primary big" style="width:100%;margin-top:14px;height:52px">We've found it</button>""")

# 44. Finished
done = phone_page(CL_CSS + """<div style="text-align:center;margin-top:40px">
<div class="eyebrow" style="text-align:center">Car 12 · Gravel Travelers</div>
<h1 style="margin:8px 0 2px;font-size:32px">You've finished!</h1>
<p class="muted" style="margin:0">Bear River park · 2 h 41 min on the trail</p>
<div style="font:800 52px/1 Inter,Arial;margin:22px 0 4px;font-variant-numeric:tabular-nums">48</div>
<p class="small muted" style="margin:0">points: 5 places found, 1 with a hint (−2)</p></div>
<h2 class="list-head" style="margin-top:28px">Your places</h2>
""" + "".join(f'<div class="stoprow{" done" if True else ""}"><span><b>{n}</b><div class="w">{w}</div></span><span class="small muted">{t}</span></div>'
             for n, w, t in [("Start · Bel Air Market", "Started 10:04", ""), ("Old Mill wheel", "10:35", "+10"),
                             ("Cooper's Bridge plaque", "11:02 · with a hint", "+8"), ("Eliza Wren's headstone", "11:23", "+10"),
                             ("Miners' church bell", "11:51", "+10"), ("Chinese store ruins", "12:16", "+10"), ("Finish · Bear River park", "12:45", "")]) + """
<p class="small muted" style="margin-top:14px">Results are shown when the organizers close the event.</p>""")

# 45. Clue trail rules (event page)
rules = SITE_HEAD + CL_CSS + """<nav class="small muted">My events / Placerville Pioneers</nav>
<h1 style="margin:6px 0 14px">Placerville Pioneers</h1>
<section class="card" style="max-width:820px"><h2 style="margin-top:0">Clue trail rules</h2>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Order of places</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio"> <b>The same for every team</b>, as listed</label>
  <label style="display:block;margin:6px 0"><input type="radio" checked> <b>Rotated</b>: each team starts at a different place in the list and goes round, so teams spread out</label>
  <label style="display:block;margin:6px 0"><input type="radio"> <b>Shuffled</b>: each team gets its own random order</label>
  <p class="small muted" style="margin:4px 0">The start and the finish are always first and last. Orders are set when the event starts; you can see each team's on the board.</p>
  <div class="order"><span class="h">Car 12</span><span class="s">Start</span><span>P2</span><span>P3</span><span>P4</span><span>P5</span><span>P6</span><span class="f">Finish</span>
   <span class="h">Car 5</span><span class="s">Start</span><span>P3</span><span>P4</span><span>P5</span><span>P6</span><span>P2</span><span class="f">Finish</span>
   <span class="h">Car 7</span><span class="s">Start</span><span>P4</span><span>P5</span><span>P6</span><span>P2</span><span>P3</span><span class="f">Finish</span></div></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Points</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> <b>Points</b>: each place found earns its points (10 unless set on the place); help costs some of them, but never all</label>
  <label style="display:block;margin:6px 0"><input type="radio"> <b>No points</b>: just for fun; results list who found what</label>
  <label style="display:inline-flex;gap:6px;align-items:center;margin:6px 16px 6px 0">Hint <input type="number" value="2" style="width:60px"> points</label>
  <label style="display:inline-flex;gap:6px;align-items:center;margin:6px 16px 6px 0">Show on a map <input type="number" value="6" style="width:60px"> points</label>
  <p class="small muted" style="margin:4px 0">It isn't a race: time doesn't count, so teams can take their time looking. Exact ties share the place.</p></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Getting everyone to the finish</b></legend>
  <label style="display:block;margin:6px 0"><input type="checkbox" checked> <b>Lost? Show us the way to the finish</b>: any team can see the finish on a map, at any time. The places it found still count; the rest stay unfound.</label>
  <label style="display:inline-flex;gap:6px;align-items:center;margin:6px 0">Head to the finish at <input type="time" value="12:30" style="width:110px"> <span class="small muted">(optional: phones then show every team the way to the finish)</span></label></fieldset>
 <p class="small muted" style="margin:0 0 14px">How each place is found (the <b>We've found it</b> button or automatically) is set on the place, in the Places editor.</p>
 <button class="primary">Save clue trail rules</button></section></main></body></html>"""

# 46. Live board
teams = [("12", "Gravel Travelers", "dhddc", "Eliza Wren's headstone", "28", "1 min ago", ""),
         ("5", "Dust Devils", "dddhc", "Miners' church bell", "28", "3 min ago", ""),
         ("7", "Map Readers", "ddc", "Chinese store ruins", "10", "1 min ago", ""),
         ("33", "Sidewinders", "dc", "Cooper's Bridge plaque", "0", "22 min ago", "stuck 32 min on this clue"),
         ("21", "Rally Rookies", "ddddddd", "Finished", "50", "", ""),
         ("9", "Night Owls", "ddx", "Heading to the finish", "10", "2 min ago", "asked the way to the finish")]
board = SITE_HEAD + CL_CSS + """<nav class="small muted">My events / Placerville Pioneers</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a class="on">Live board</a><a>Results</a><a>Event page</a></nav>
<div class="row between" style="align-items:baseline"><h1 style="margin:0">Live board</h1><span class="muted small">Running · refreshed 11:24:02 · rotated order · 1 finished · 1 heading to the finish</span></div>
<div style="display:grid;grid-template-columns:1.25fr 1fr;gap:20px;margin-top:14px;align-items:start">
<table class="t"><tr><th>Car</th><th>Team</th><th>Places</th><th>Looking for</th><th>Points</th><th>Heard</th></tr>""" + "".join(
    f'<tr><td>{n}</td><td><b>{name}</b>{f"<div><span class=flag>{flag}</span></div>" if flag else ""}</td>'
    f'<td><span class="dots">' + "".join('<i class="d"></i>' if ch == "d" else '<i class="h"></i>' if ch == "h" else '<i class="c"></i>' if ch == "c" else '<i style="background:#1e293b"></i>' if ch == "x" else "" for ch in dots)
    + "".join("<i></i>" for _ in range(7 - len(dots.replace(" ", ""))))
    + f'</span></td><td>{look}</td><td style="font-variant-numeric:tabular-nums">{t}</td><td class="small muted">{heard}</td></tr>'
    for n, name, dots, look, t, heard, flag in teams) + """</table>
<div class="mapbox" style="height:420px">
 <span class="rd" style="left:0;right:0;top:55%;height:10px;transform:rotate(-6deg)"></span><span class="rd" style="left:30%;top:0;bottom:0;width:9px;transform:rotate(12deg)"></span>
 <span class="rd" style="left:68%;top:0;bottom:0;width:9px"></span>
 """ + "".join(f'<span class="st" style="left:{x}%;top:{y}%;background:#7c3aed"></span>' for x, y in [(12, 70), (28, 40), (44, 62), (58, 30), (70, 52), (82, 22), (90, 80)]) + """
 """ + "".join(f'<span class="car{" late" if late else ""}" style="left:{x}%;top:{y}%">{n}</span>' for n, x, y, late in [("12", 55, 34, False), ("5", 66, 56, False), ("7", 40, 66, False), ("33", 25, 44, True), ("21", 88, 76, False), ("9", 78, 40, False)]) + """
</div></div>
<p class="small muted">Green: found · amber: found with help · blue: looking now · dark: asked the way to the finish. Each team's order is under Clue trail rules on the event page. <b>Places…</b> on a team lets you mark a place found by hand, with a reason.</p>
</main></body></html>"""

# 47. Results
res = [("1st", "21", "Rally Rookies", "5 of 5", "", "50"), ("2=", "12", "Gravel Travelers", "5 of 5", "1 hint", "48"),
       ("2=", "5", "Dust Devils", "5 of 5", "1 hint", "48"), ("4th", "7", "Map Readers", "4 of 5", "", "40"),
       ("5th", "33", "Sidewinders", "4 of 5", "1 map", "34"), ("6th", "9", "Night Owls", "2 of 5", "the way to the finish", "20")]
results = SITE_HEAD + CL_CSS + """<nav class="small muted">My events / Placerville Pioneers</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a>Live board</a><a class="on">Results</a><a>Event page</a></nav>
<h1 style="margin:0 0 4px">Results</h1><p class="muted" style="margin:0 0 14px">5 places between the start and the finish · 10 points each · hint −2, map −6 · most points wins, ties share</p>
<div style="display:grid;grid-template-columns:1.2fr 1fr;gap:20px;align-items:start">
<table class="t"><tr><th>Place</th><th>Car</th><th>Team</th><th>Found</th><th>Help</th><th>Points</th></tr>""" + "".join(
    f'<tr><td><b>{p}</b></td><td>{n}</td><td>{name}</td><td style="font-variant-numeric:tabular-nums">{raw}</td><td class="small">{h}</td>'
    f'<td class="pts" style="font-variant-numeric:tabular-nums">{tot}</td></tr>' for p, n, name, raw, h, tot in res) + """</table>
<section class="card"><h3 style="margin-top:0">Places</h3>
 <table class="t"><tr><th>Place</th><th>Found by</th><th>Hints</th><th>Maps</th></tr>
 <tr><td>Old Mill wheel</td><td>6 of 6 · avg 18 min</td><td>0</td><td>0</td></tr>
 <tr><td>Cooper's Bridge plaque</td><td>5 of 6 · avg 31 min</td><td>2</td><td>1</td></tr>
 <tr><td>Eliza Wren's headstone</td><td>5 of 6 · avg 24 min</td><td>0</td><td>0</td></tr>
 <tr><td>Miners' church bell</td><td>4 of 6 · avg 16 min</td><td>0</td><td>0</td></tr>
 <tr><td>Chinese store ruins</td><td>4 of 6 · avg 22 min</td><td>0</td><td>0</td></tr></table>
 <p class="small muted" style="margin:8px 0 0">Time doesn't score, but how long a place took, and how much help it needed, shows a clue that may need rewriting.</p></section>
</div></main></body></html>"""

BOARDS = {"40. Phone, place editor": (editor, 390, 844), "41. Phone, clue trail, the current clue": (clue, 390, 844),
          "42. Phone, near the place: check question": (check, 390, 844), "43. Phone, place found and the next clue": (found, 390, 844),
          "44. Phone, finished": (done, 390, 844), "45. Clue trail rules": (rules, 1280, 700),
          "46. Live board, clue trail": (board, 1280, 640), "47. Results, clue trail": (results, 1280, 520)}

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
