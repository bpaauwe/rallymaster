"""Stop editor mock-ups (design, Dec 2, 2026), drawn with the app's own site.css and phone styles.

usage: python stop_editor_mockups.py OUT_DIR   (writes the .html boards here and the .png images to OUT_DIR)
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
APP = pathlib.Path(__file__).resolve().parents[4] / "tsd_rally"
sys.path.insert(0, str(APP))
import qr  # noqa: E402  the app's own QR maker

CSS = (APP / "static" / "site.css").as_uri()
play_style = re.search(r"<style>(.*?)</style>", (APP / "templates" / "play" / "base.html").read_text(), re.S).group(1)

EDIT_CSS = """
 .bar{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:-4px 0 12px;font-size:14px}
 .bar a{text-decoration:none} .keyc{font:600 12px/1 ui-monospace,monospace;color:var(--muted);background:#eef0f2;border-radius:5px;padding:3px 5px}
 .ed-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
 .ed-list li{display:flex;gap:10px;align-items:flex-start;padding:12px 10px 12px 6px;background:#fff;border:1px solid var(--line);border-radius:10px}
 .ed-list li.changed{border-color:#fcd34d;background:#fffbeb}
 .grip{flex:none;width:22px;color:#94a3b8;font-size:18px;line-height:34px;text-align:center;letter-spacing:-2px;cursor:grab}
 .num{flex:none;width:34px;height:34px;border-radius:8px;background:var(--accent-bg);color:var(--accent-ink);font-weight:700;display:flex;align-items:center;justify-content:center}
 .ed-list .body{flex:1;min-width:0} .ed-list .q{font-weight:600;line-height:1.3}
 .ed-list .meta{font-size:13px;color:var(--muted);margin-top:4px;line-height:1.4}
 .ed-list .thumb{flex:none;width:52px;height:52px;border-radius:8px;object-fit:cover;background:#cbd5e1}
 .tag{display:inline-block;font-size:11px;font-weight:700;border-radius:99px;padding:2px 7px;margin-left:4px;vertical-align:1px}
 .tag.new{background:#dcfce7;color:#166534} .tag.chg{background:#fef3c7;color:#92400e}
 .savebar{position:sticky;bottom:0;margin:16px -16px -16px;padding:12px 16px calc(12px + env(safe-area-inset-bottom));background:#0f172a;color:#fff;
   display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:14px}
 .savebar button{background:#fff;color:#0f172a;border:0;font-weight:700;padding:10px 16px;border-radius:8px}
 .add{display:block;width:100%;margin:12px 0 0;padding:14px;border:2px dashed var(--line2);border-radius:10px;background:transparent;font:inherit;font-weight:600;color:var(--accent)}
 .seg{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line2);border-radius:10px;overflow:hidden;background:#fff}
 .seg span{padding:11px 4px;text-align:center;font-size:14px;font-weight:600;color:var(--muted);border-left:1px solid var(--line2)}
 .seg span:first-child{border-left:0} .seg span.on{background:var(--accent);color:#fff}
 .fld{display:flex;flex-direction:column;gap:6px;margin:14px 0 0} .fld>b{font-size:14px} .fld .hint{font-size:12px;color:var(--muted)}
 .fld textarea,.fld input{font:inherit;font-size:17px;padding:12px;border:1px solid var(--line2);border-radius:10px;width:100%;box-sizing:border-box;background:#fff}
 .chipin{display:flex;flex-wrap:wrap;gap:6px;padding:8px;border:1px solid var(--line2);border-radius:10px;background:#fff}
 .chipin .c{background:var(--accent-bg);color:var(--accent-ink);border-radius:99px;padding:6px 10px;font-size:15px;font-weight:600}
 .chipin .c i{font-style:normal;color:#64748b;margin-left:6px} .chipin .ph{color:#94a3b8;padding:6px 4px;font-size:15px}
 .stepper{display:inline-flex;align-items:center;border:1px solid var(--line2);border-radius:10px;overflow:hidden;background:#fff}
 .stepper span{min-width:48px;height:46px;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:600}
 .stepper span.v{border-left:1px solid var(--line2);border-right:1px solid var(--line2);font-size:18px}
 .pick{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:12px;border:1px solid var(--line2);border-radius:10px;background:#fff}
 .pick .n{font-weight:700} .pick .chev{color:#94a3b8;font-size:20px}
 .here{border:1px solid #bbf7d0;background:#f0fdf4;border-radius:10px;padding:12px;margin-top:16px}
 .here h3{margin:0 0 8px;font-size:14px;color:#166534;text-transform:uppercase;letter-spacing:.04em}
 .here .row2{display:flex;gap:10px;align-items:center}
 .ref{width:76px;height:76px;border-radius:8px;flex:none;background:linear-gradient(160deg,#7a5c3c,#a47b4f 40%,#e7dcc2 41%,#e7dcc2 70%,#7a5c3c 71%);position:relative;overflow:hidden}
 .ref.b{background:linear-gradient(180deg,#9cc6ea 0 45%,#8c8577 45% 62%,#4f7fa0 62%)} .ref.b:after{content:"";}
 .ref:not(.b):after{content:"1887";position:absolute;left:12px;top:30px;font:700 18px Georgia,serif;color:#3b2a1a}
 .foot{display:flex;gap:10px;margin-top:20px} .foot button{flex:1;height:50px;font-size:16px}
 .danger{color:#b91c1c}
 .sheet-dim{position:absolute;inset:0;background:#0f172a80}
 .sheet{position:absolute;left:0;right:0;bottom:0;background:#fff;border-radius:16px 16px 0 0;padding:10px 16px 24px;max-height:82%;overflow:hidden;box-shadow:0 -8px 24px #0003}
 .sheet .handle{width:40px;height:5px;border-radius:9px;background:#cbd5e1;margin:0 auto 12px}
 .ins{list-style:none;margin:8px 0 0;padding:0} .ins li{display:flex;gap:12px;align-items:baseline;padding:12px 4px;border-bottom:1px solid var(--line);font-size:15px}
 .ins .n{flex:none;width:26px;font-weight:700;text-align:right} .ins .mi{flex:none;width:44px;color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
 .ins .t{flex:1} .ins .lb{font:600 11px ui-monospace,monospace;color:#047857;background:#ecfdf5;border-radius:4px;padding:2px 5px}
 .ins li.on{background:var(--accent-bg);border-radius:8px;border-bottom-color:transparent} .ins li.on .t{font-weight:600} .ins .ck{color:var(--accent);font-weight:700}
 .spotphoto{width:100%;aspect-ratio:4/3;border-radius:10px;background:linear-gradient(170deg,#8fc1ea,#d5e8f6 50%,#7fa35f 51%);position:relative;overflow:hidden}
 .spotphoto .barn{position:absolute;left:22%;top:26%;width:46%;height:42%;background:#9f2a24;clip-path:polygon(0 30%,50% 0,100% 30%,100% 100%,0 100%)}
 .spotphoto .quilt{position:absolute;left:39%;top:44%;width:12%;height:16%;background:conic-gradient(#fff 0 25%,#f2c94c 0 50%,#fff 0 75%,#2f6db3 0);transform:rotate(45deg)}
 .minimap{height:150px;border-radius:10px;background:#e8efe3;position:relative;overflow:hidden;border:1px solid var(--line)}
 .minimap .rd{position:absolute;background:#fff} .minimap .pin{position:absolute;left:58%;top:40%;width:16px;height:16px;border-radius:50%;background:var(--accent);border:3px solid #fff;box-shadow:0 0 0 18px #1d4ed826}
 .gps{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px;border:1px solid #bbf7d0;background:#f0fdf4;border-radius:10px;font-size:14px}
"""

PHONE = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}"><style>
body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
{play_style}
{EDIT_CSS}
</style></head><body class="site play"><main style="position:relative;min-height:844px;box-sizing:border-box">"""
END = "</main></body></html>"

QUESTIONS = [
    ("Q1", "What color is the barn at the corner?", "Near 2 · text · 2 pts · red, maroon", "", None),
    ("Q2", "What year is on the mill's sign?", "Near 4 · number ±1 · 3 pts · 1887", "chg", "ref"),
    ("Q3", "What color is the church door?", "Near 5 · choice · 1 pt · Blue", "", None),
    ("Q4", "Selfie of your whole team on the stone bridge", "Near 6 · photo · 5 pts", "", None),
    ("Q6", "How many arches does the old bridge have?", "Near 6 · number · 2 pts · 3", "new", "b"),
    ("Q5", "Bonus: what is painted on the water tower?", "Anywhere · text · 4 pts · graded by hand", "", None),
]
items = "".join(
    f'<li class="{"changed" if t else ""}"><span class="grip" aria-label="Drag to reorder">⋮⋮</span><span class="num">{i}</span>'
    f'<span class="body"><span class="q">{q}</span>{"<span class=\"tag new\">New</span>" if t == "new" else ""}{"<span class=\"tag chg\">Changed</span>" if t == "chg" else ""}'
    f'<span class="meta" style="display:block"><span class="keyc">{k}</span> {m}</span></span>'
    f'{f"<span class=\"ref {ref if ref == chr(98) else str()}\" style=\"width:52px;height:52px\"></span>" if ref else ""}</li>'
    for i, (k, q, m, t, ref) in enumerate(QUESTIONS, 1))
qlist = PHONE + f"""<div class="bar"><a href="#">&larr; Gold Country Q&amp;A Rally</a><a href="#">Route text</a></div>
<h1 style="margin:0">Questions</h1>
<p class="small muted" style="margin:4px 0 14px">Version 3 · teams see them in this order. Drag <b>⋮⋮</b> to move one.</p>
<ul class="ed-list">{items}</ul>
<button class="add">+ Add a question</button>
<p class="note" style="margin-top:14px">Changes are kept as drafts, on this phone if there's no signal, until you save them as a new version of the route.</p>
<div class="savebar"><span><b>2 changes</b> not saved</span><button>Save version</button></div>{END}"""

qform = PHONE + """<div class="bar"><a href="#">&larr; Questions</a><span class="keyc">Q2</span></div>
<div class="eyebrow">Question 2 of 6</div>
<div class="fld"><b>Question</b><textarea rows="2">What year is on the mill's sign?</textarea></div>
<div class="fld"><b>Kind of answer</b><div class="seg"><span>Text</span><span class="on">Number</span><span>Choice</span><span>Photo</span></div></div>
<div class="fld"><b>Right answer</b><div class="row" style="gap:10px;flex-wrap:nowrap"><input value="1887" inputmode="decimal" style="flex:1">
 <span class="small muted" style="flex:none">give or take</span><input value="1" inputmode="decimal" style="width:64px;flex:none"></div>
 <span class="hint">1886 to 1888 score by themselves. Anything else is graded by hand.</span></div>
<div class="row between" style="margin-top:14px;align-items:center"><b class="small">Points</b><span class="stepper"><span>−</span><span class="v">3</span><span>+</span></span></div>
<div class="fld"><b>Near</b><div class="pick"><span><span class="n">4</span> · Right onto Mill Rd <span class="small muted">(4.6 mi)</span></span><span class="chev">›</span></div></div>
<div class="here"><h3>At the location</h3>
 <div class="row2"><span class="ref"></span><div class="small"><b>Reference photo</b><br><span class="muted">For grading and disputes. Only organizers see it.</span><br><a href="#">Retake</a> · <a href="#">Remove</a></div></div>
 <div class="row2" style="margin-top:12px"><span style="font-size:22px">📍</span><div class="small"><b>Spot saved</b> · ±6 m<br><span class="muted">Optional: later types can open a question when a team gets here.</span></div></div></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; add next</button></div>
<p class="small" style="text-align:center;margin:14px 0 0"><a href="#" class="danger">Delete this question</a></p>
""" + END

INS = [(1, "0.00", "Left out of the Safeway lot", "START"), (2, "1.20", "Right at the red barn onto Carson Rd", "CH"),
       (3, "2.85", "Straight at the stop sign", ""), (4, "4.60", "Right onto Mill Rd", "MILL"),
       (5, "5.10", "Left at the church", ""), (6, "6.30", "Cross the stone bridge", "BRIDGE"),
       (7, "8.05", "Left onto Hwy 49", ""), (8, "9.40", "Finish at the park", "")]
ins = "".join(f'<li class="{"on" if n == 5 else ""}"><span class="n">{n}</span><span class="mi">{m}</span><span class="t">{t}'
              f'{f" <span class=lb>{lb}</span>" if lb else ""}</span>{"<span class=ck>✓</span>" if n == 5 else ""}</li>' for n, m, t, lb in INS)
picker = PHONE + """<div class="bar"><a href="#">&larr; Questions</a><span class="keyc">Q3</span></div>
<div class="eyebrow">Question 3 of 6</div>
<div class="fld"><b>Question</b><textarea rows="2">What color is the church door?</textarea></div>
<div class="fld"><b>Kind of answer</b><div class="seg"><span>Text</span><span>Number</span><span class="on">Choice</span><span>Photo</span></div></div>
<div class="sheet-dim"></div>
<div class="sheet"><div class="handle"></div>
 <div class="row between" style="align-items:center"><b>Near which instruction?</b><a href="#">Done</a></div>
 <input placeholder="Search the route" style="width:100%;box-sizing:border-box;margin-top:10px;font-size:16px;padding:11px;border:1px solid var(--line2);border-radius:10px">
 <ul class="ins"><li><span class="n"></span><span class="mi"></span><span class="t">Anywhere on the route</span></li>""" + ins + """</ul>
 <p class="note" style="margin:10px 0 0">Line 5 has no label yet, so saving the version adds <b>Q3</b> to its label field. Teams see "Near instruction 5".</p>
</div>""" + END

spot = PHONE + """<div class="bar"><a href="#">&larr; Photo spots</a><span class="keyc">P2</span></div>
<div class="eyebrow">Spot 2 of 8</div>
<div class="fld"><b>Name</b><input value="Red barn"></div>
<div class="fld"><b>Description <span class="muted" style="font-weight:400">(shown under the photo)</span></b><textarea rows="2">A red barn with a quilt block on the end wall</textarea></div>
<div class="fld"><b>Photo</b><div class="spotphoto"><span class="barn"></span><span class="quilt"></span></div>
 <div class="row" style="gap:8px"><button class="primary" style="flex:1;height:46px">Retake photo</button><button style="height:46px">Choose…</button></div></div>
<div class="fld"><b>Position</b>
 <div class="gps"><span><b>Captured</b> · ±4 m · 14 readings<br><span class="muted">Stand where a car should stop.</span></span><button style="flex:none">Capture again</button></div>
 <div class="minimap"><span class="rd" style="left:0;right:0;top:46%;height:12px"></span><span class="rd" style="left:62%;top:0;bottom:0;width:10px"></span><span class="pin"></span></div>
 <span class="hint">Drag the pin to adjust it. Scoring uses the adjusted pin; the capture is kept.</span></div>
<div class="fld"><b>Where exactly to stop <span class="muted" style="font-weight:400">(organizers only)</span></b><input value="Driver's side, at the second driveway"></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; next spot</button></div>
<div class="savebar"><span><b>5 changes</b> not saved</span><button>Save version</button></div>
""" + END

SHEET = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><style>
body{{margin:0;background:#cbd5e1;font-family:'Liberation Sans',Arial,sans-serif}}
.page{{width:8.5in;min-height:6.2in;margin:24px auto;background:#fff;padding:.55in .6in;box-sizing:border-box;box-shadow:0 2px 10px #0003;position:relative}}
.head{{display:flex;justify-content:space-between;gap:24px;align-items:flex-start;border-bottom:2px solid #000;padding-bottom:10px}}
h1{{font-size:24px;margin:0}} .sub{{font-size:14px;margin-top:4px}}
.qrbox{{flex:none;width:1.55in;text-align:center;font-size:10px;line-height:1.3;border:1px solid #000;padding:6px;border-radius:4px}}
.qrbox svg{{width:1.25in;height:1.25in;display:block;margin:0 auto 4px}}
table{{width:100%;border-collapse:collapse;margin-top:14px;font-size:15px}} td,th{{border-bottom:1px solid #999;padding:7px 6px;text-align:left}}
th{{font-size:12px;text-transform:uppercase}} td.n{{width:36px;font-weight:700}} td.m{{width:60px}}
.draft{{position:absolute;bottom:.3in;left:0;right:0;text-align:center;font-weight:700;letter-spacing:.3em;color:#b91c1c}}
</style></head><body><div class="page">
<div class="head"><div><h1>Gold Country Q&amp;A Rally</h1><div class="sub">Driver's instructions · version 3 · printed Dec 2, 2026</div>
 <div class="sub" style="margin-top:10px;max-width:4.6in">Checking the route? Scan the code to add or fix questions on your phone as you go. You'll sign in first; only the route's editors can open it.</div></div>
 <div class="qrbox">{qr.svg("https://routesheets.example.org/routes/42/questions", "QR code to the route's question editor")}<b>Edit questions</b><br>on your phone</div></div>
<table><tr><th>#</th><th>Miles</th><th>Instruction</th></tr>
{"".join(f'<tr><td class="n">{n}</td><td class="m">{m}</td><td>{t}</td></tr>' for n, m, t, _ in INS)}</table>
<div class="draft">DRAFT · NOT FOR ENTRANTS</div></div></body></html>"""

SITE = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}"><style>
body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
{play_style.replace('.play ', '.pane ')}
{EDIT_CSS}
 .two{{display:grid;grid-template-columns:minmax(0,1fr) 420px;gap:20px;align-items:start}}
 .savebar{{position:static;margin:0 0 16px;border-radius:10px}}
 .formcard{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px}}
 .phoneqr{{display:flex;gap:12px;align-items:center;font-size:13px;color:var(--muted)}} .phoneqr svg{{width:84px;height:84px;flex:none}}
</style></head><body class="site"><main>
<nav class="small muted"><a href="#">My routes</a> / <a href="#">Gold Country Q&amp;A Rally</a> / questions</nav>
<div class="row between top" style="margin:10px 0 16px"><div><h1>Questions</h1>
 <p class="muted" style="margin:6px 0 0">Version 3 · 6 questions · 17 points · teams see them in this order</p></div>
 <div class="phoneqr">{qr.svg("https://routesheets.example.org/routes/42/questions", "QR code to open this page on a phone")}<span>Open this page<br>on your phone<br>at the route</span></div></div>
<div class="savebar"><span><b>2 changes</b> not saved · made on a phone at 10:42 AM and here</span><span class="row" style="gap:8px"><button style="background:transparent;color:#fff;border:1px solid #fff6">Discard</button><button>Save version</button></span></div>
<div class="two"><div><ul class="ed-list">{items}</ul><button class="add">+ Add a question</button>
 <p class="small muted">Import or export the questions as <code>[STOPS]</code> text from the route's Export menu.</p></div>
 <div class="formcard">
 <div class="eyebrow" style="color:#047857;font-weight:600;font-size:12px;letter-spacing:.04em">QUESTION 2 OF 6 · <span class="keyc">Q2</span></div>
 {qform.split('<div class="eyebrow">Question 2 of 6</div>', 1)[1].split(END)[0]}</div></div>
</main></body></html>"""

BOARDS = {"20. Phone, question editor list": (qlist, 390, 844), "21. Phone, editing a question": (qform, 390, 844),
          "22. Phone, choosing the instruction": (picker, 390, 844), "23. Phone, photo spot editor": (spot, 390, 844),
          "24. Draft sheet with editor QR": (SHEET, 900, 660), "25. Question editor on a computer": (SITE, 1280, 900)}

if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    out = pathlib.Path(sys.argv[1])
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, (html, w, h) in BOARDS.items():
            f = HERE / f"{name}.html"
            f.write_text(html)
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1)
            pg.goto(f.as_uri())
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(out / f"{name}.png"), full_page=w > 500)
            pg.close()
            print(name)
        b.close()
