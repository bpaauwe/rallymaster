"""Measuring on a phone for every route type (design for 1.2.1, Dec 6, 2026): mock-ups 57 to 62.

Measure mode as built in 1.2.0 (templates/measure.html: dark, one screen, a big Here), with stops between
the instructions, a held capture for photo spots, markers' direction, a detour for off-course markers,
TSD checkpoints, and the Questions editor's "Along the way".

usage: python measure_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from poker_mockups import phone_page  # noqa: E402

DARK = """<!doctype html><html><head><meta charset="utf-8"><style>
 html,body{margin:0;height:100%} body{background:#0f172a;color:#f8fafc;font-family:Inter,system-ui,Arial,sans-serif}
 .s{box-sizing:border-box;height:100vh;display:flex;flex-direction:column;gap:10px;padding:12px 14px 14px}
 .top{display:flex;align-items:center;gap:10px;font-size:14px;color:#cbd5e1;min-height:30px}
 .top .x{font-size:22px} .top .n{flex:1;font-weight:600;color:#f8fafc}
 .odo{display:flex;align-items:baseline;justify-content:space-between}
 .odo .v{font:800 56px/1 ui-monospace,Menlo,Consolas,monospace;color:#fff} .odo .u{font-size:14px;color:#94a3b8;text-align:right}
 .odo .v.held{color:#fbbf24}
 .next{background:#1e293b;border-radius:14px;padding:12px 14px}
 .next .h{display:block;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#94a3b8;margin-bottom:4px}
 .next .t{display:block;font-size:20px;font-weight:700;line-height:1.25}
 .next .d{display:block;font-size:14px;color:#cbd5e1;margin-top:4px}
 .next.stop{background:#2e1065;border:2px solid #a78bfa} .next.stop .h{color:#c4b5fd}
 .next.cp{background:#431407;border:2px solid #fb923c} .next.cp .h{color:#fdba74}
 .tag{display:inline-block;font-size:12px;font-weight:800;border-radius:6px;padding:2px 7px;margin-right:6px;background:#a78bfa;color:#1e1b4b}
 .tag.cp{background:#fb923c;color:#431407} .tag.tr{background:#fbbf24;color:#422006}
 .here{flex:1;min-height:110px;display:flex;flex-direction:column;align-items:center;justify-content:center;border-radius:20px;background:#16a34a;
   color:#fff;font:800 40px/1.1 Inter,Arial;box-shadow:0 4px 0 #14532d;text-align:center}
 .here.stop{background:#7c3aed;box-shadow:0 4px 0 #4c1d95;font-size:34px} .here.cp{background:#ea580c;box-shadow:0 4px 0 #7c2d12;font-size:38px}
 .here small{font-size:15px;font-weight:600;opacity:.9;margin-top:8px}
 .row{display:flex;gap:8px} .row span{flex:1;display:flex;align-items:center;justify-content:center;min-height:50px;border-radius:12px;
   border:1px solid #334155;background:#1e293b;font-size:15px;font-weight:600;text-align:center}
 .row span.save{background:#2563eb;border-color:#2563eb} .row span.warn{background:#422006;border-color:#f59e0b;color:#fde68a}
 .note{font-size:13px;color:#94a3b8;line-height:1.4;margin:0}
 .banner{background:#422006;border:1px solid #f59e0b;color:#fde68a;border-radius:12px;padding:10px 12px;font-size:14px;line-height:1.35}
 .sheet{background:#fff;color:#0f172a;border-radius:18px 18px 0 0;margin:auto -14px -14px;padding:16px 16px 18px;display:flex;flex-direction:column;gap:10px}
 .sheet h2{margin:0;font-size:19px} .sheet p{margin:0;font-size:14px;color:#475569;line-height:1.4}
 .meter{height:10px;border-radius:5px;background:#e2e8f0;overflow:hidden} .meter i{display:block;height:100%;width:58%;background:#16a34a}
 .big{display:flex;align-items:center;justify-content:center;min-height:54px;border-radius:12px;font-weight:700;font-size:17px}
 .big.p{background:#16a34a;color:#fff} .big.g{border:1px solid #cbd5e1;color:#0f172a}
 .list{background:#1e293b;border-radius:14px;padding:4px 12px}
 .li{display:flex;gap:10px;align-items:center;padding:10px 0;border-bottom:1px solid #334155;font-size:15px} .li:last-child{border:0}
 .li .t{flex:1} .li .b{flex:none;background:#7c3aed;border-radius:10px;padding:10px 12px;font-weight:700;font-size:14px}
 .li .ok{color:#4ade80;font-weight:700} .muted{color:#94a3b8}
 .arrow{display:inline-block;width:22px;text-align:center;font-weight:800;color:#c4b5fd}
 .map{position:relative;height:150px;border-radius:14px;background:#e8ece6;overflow:hidden}
 .map .rd{position:absolute;background:#fff;box-shadow:0 0 0 1px #d6dbd2}
</style></head><body><div class="s">"""
END = "</div></body></html>"


def screen(body):
    return DARK + body + END


TOP = '<div class="top"><span class="x">&#10005;</span><span class="n">{name}</span><span>GPS ±{acc} ft</span></div>'

# 57. Measuring a photo rally: a photo spot is next
photo = screen(TOP.format(name="Foothills Photo Rally", acc=13) + """
<div class="odo"><span class="v">6.042</span><span class="u">miles<br>moving</span></div>
<div class="next stop"><span class="h"><span class="tag">P3</span>Photo spot · placed 0.40 after instruction 6</span>
 <span class="t">Old mill</span><span class="d">The water wheel from the footbridge. Park and stand where the photo is taken.</span></div>
<div class="here stop">Spot P3 here<small>Park first: the phone averages its position</small></div>
<div class="row"><span>Skip</span><span>Undo</span><span>Stops…</span><span class="save">Done (9)…</span></div>
<p class="note">Then: instruction 7, LEFT at the stop sign onto Rough and Ready Hwy. Instructions save their mileage; photo spots save where they are.</p>""")

# 58. The held capture for a photo spot
capture = screen(TOP.format(name="Foothills Photo Rally", acc=11) + """
<div class="odo"><span class="v">6.448</span><span class="u">miles<br>stopped</span></div>
<div class="next stop"><span class="h"><span class="tag">P3</span>Photo spot</span><span class="t">Old mill</span></div>
<div class="sheet">
 <h2>Capturing P3</h2>
 <p>Stand where the photo is taken, and hold the phone still. Readings are averaged for up to 30 seconds.</p>
 <div class="meter"><i></i></div>
 <div style="display:flex;justify-content:space-between;font-size:15px"><b>±4 m</b><span class="muted" style="color:#64748b">14 readings · 18 s</span></div>
 <span class="big p">Save the spot</span>
 <span class="big g">Cancel</span>
 <p style="font-size:13px">The trip meter keeps running: a parked car adds nothing to it. Saving early keeps what it has, with its accuracy.</p>
</div>""")

# 59. Measuring a course marker rally
marker = screen(TOP.format(name="Gold Country Markers", acc=10) + """
<div class="odo"><span class="v">12.418</span><span class="u">miles<br>moving · 34 mph</span></div>
<div class="next stop"><span class="h"><span class="tag">M7</span>Marker · +5 · on the route</span>
 <span class="t">Blue sign, right side</span><span class="d">Saves where it is, its mileage, and your direction of travel (it counts for cars heading within 60° of it).</span></div>
<div class="here stop">Marker M7 here<small>heading northeast, 48°</small></div>
<div class="row"><span>Skip</span><span>Undo</span><span class="warn">Off course…</span><span class="save">Done (14)…</span></div>
<div class="list">
 <div class="li"><span class="ok">&#10003;</span><b>M6</b><span class="t">Red sign, left</span><span class="arrow">&#8599;</span><span class="muted">11.902</span></div>
 <div class="li"><span class="ok">&#10003;</span><b>M5</b><span class="t">Mile marker 9</span><span class="arrow">&#8594;</span><span class="muted">9.370</span></div>
</div>""")

# 60. A detour for off-course markers
trap = screen(TOP.format(name="Gold Country Markers", acc=12) + """
<div class="odo"><span class="v held">12.418</span><span class="u">route mileage<br><b style="color:#fbbf24">held</b></span></div>
<div class="banner"><b>Off course.</b> The route's mileage is held where you left it, and this drive isn't part of the route's line. Tap each trap marker as you reach it.</div>
<div class="list">
 <div class="li"><span class="tag tr">Mill-Rd</span><b>M8</b><span class="t">Green sign: wrong way</span><span class="b">Here</span></div>
 <div class="li"><span class="tag tr">Mill-Rd</span><b>M9</b><span class="t">Yellow sign</span><span class="b">Here</span></div>
 <div class="li"><span class="tag tr">Quarry</span><b>M12</b><span class="t">Blue sign at the gate</span><span class="b">Here</span></div>
</div>
<div style="flex:1"></div>
<p class="note">Back on the route: you're 0.6 mi from where you left it.</p>
<div class="row"><span class="save">Back where I left it</span><span>Back at instruction 9</span></div>""")

# 61. Measuring a TSD rally: a checkpoint is next
tsd = screen(TOP.format(name="Gold Country Loop", acc=9) + """
<div class="odo"><span class="v">8.371</span><span class="u">miles<br>moving · 41 mph</span></div>
<div class="next cp"><span class="h"><span class="tag cp">CP 1</span>Checkpoint · hidden from participants · typed 8.40</span>
 <span class="t">Checkpoint 1</span><span class="d">Saves its mileage and where it is, for setting up the checkpoint.</span></div>
<div class="here cp">CP 1 here</div>
<div class="row"><span>Skip</span><span>Undo</span><span class="save">Done (11)…</span></div>
<div class="list">
 <div class="li"><span class="ok">&#10003;</span><b>9</b><span class="t">Left at Y</span><span class="muted">7.792 <span style="opacity:.7">(7.80)</span></span></div>
 <div class="li"><span class="ok">&#10003;</span><b>8</b><span class="t">Pass red barn on right</span><span class="muted">5.118 <span style="opacity:.7">(5.10)</span></span></div>
</div>
<p class="note">Rally section · from the out point at 0.000. Saving changes the perfect times, out times and checkpoint times: check the rally master sheet before printing.</p>""")

# 62. The Questions editor: a question with no one place
questions = phone_page("""<div class="bar"><a href="#">&larr; Questions</a><span class="keyc">Q6</span></div>
<div class="eyebrow">Question 6 of 12</div>
<div class="fld"><b>Question</b><textarea rows="2">How many stop signs are there between the bridge and the store?</textarea></div>
<div class="fld"><b>Kind of answer</b><div class="seg3"><span>Text</span><span class="on">Number</span><span>Photo</span></div></div>
<div class="fld"><b>Where</b><div class="seg3" style="grid-template-columns:1fr 1fr"><span>One place</span><span class="on">Along the way</span></div>
 <span class="hint">Along the way: the answer isn't at one place (counting signs, a picture of a windmill), so Measure mode won't ask for its position.</span></div>
<div class="fld"><b>Near instruction</b><input value="6 · RIGHT into the bridge vista parking"><span class="hint">Shown to teams as "Near instruction 6".</span></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; next question</button></div>
<div class="savebar"><span><b>1 change</b> not saved</span><button>Save version</button></div>""")

BOARDS = {"57. Phone, measuring a photo rally": photo, "58. Phone, photo spot capture": capture,
          "59. Phone, measuring a course marker rally": marker, "60. Phone, measuring a trap": trap,
          "61. Phone, measuring a TSD rally": tsd, "62. Questions editor, along the way": questions}

if __name__ == "__main__":
    import tempfile
    from playwright.sync_api import sync_playwright
    out = pathlib.Path(sys.argv[1])
    tmp = pathlib.Path(tempfile.mkdtemp())
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, html in BOARDS.items():
            f = tmp / "board.html"
            f.write_text(html)
            pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            pg.goto(f.as_uri())
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(out / f"{name}.png"))
            pg.close()
            print(name)
        b.close()
