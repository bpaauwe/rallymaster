"""Poker run mock-ups (design, Dec 2, 2026), drawn with the app's own styles (as stop_editor_mockups.py).

usage: python poker_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from stop_editor_mockups import CSS, EDIT_CSS, END, PHONE, play_style, qr  # noqa: E402

RED = {"H", "D"}
SUIT = {"H": "♥", "D": "♦", "S": "♠", "C": "♣"}

CARD_CSS = """
 .hand{display:flex;gap:8px;flex-wrap:wrap}
 .pc{display:inline-block;flex:none;width:58px;height:82px;border-radius:8px;background:#fff;border:1px solid #cbd5e1;box-shadow:0 1px 3px #0002;
   position:relative;font:700 17px/1 Georgia,serif;color:#111}
  .pc.red{color:#c0262d} .pc .tl{position:absolute;left:6px;top:6px;text-align:center;line-height:1.05}
 .pc .mid{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:30px}
  .pc.back{background:repeating-linear-gradient(45deg,#1d4ed8 0 6px,#1e40af 6px 12px);border:3px solid #fff;box-shadow:0 0 0 1px #cbd5e1}
  .pc.sm{width:34px;height:48px;font-size:12px;border-radius:5px}  .pc.sm .mid{font-size:17px}  .pc.sm .tl{left:3px;top:3px}
  .pc.big{display:block;width:220px;height:310px;border-radius:18px;font-size:40px;margin:0 auto}  .pc.big .mid{font-size:120px}  .pc.big .tl{left:16px;top:14px}
 .track{display:flex;align-items:center;gap:8px;margin:-4px -16px 14px;padding:10px 16px;background:#ecfdf5;color:#065f46;font-size:14px;font-weight:600;border-bottom:1px solid #a7f3d0}
 .track .dot{width:10px;height:10px;border-radius:50%;background:#10b981;box-shadow:0 0 0 4px #10b98133}
 .handname{font-size:20px;font-weight:700;margin:10px 0 2px}
 .stoprow{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px;border:1px solid var(--line);border-radius:10px;background:#fff;margin-top:8px}
 .stoprow .w{font-size:13px;color:var(--muted)} .stoprow.done{background:#f8fafc}
 .pill{font-size:12px;font-weight:700;border-radius:99px;padding:3px 8px;background:#e0e7ff;color:#3730a3}
 .seg3{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--line2);border-radius:10px;overflow:hidden;background:#fff}
 .seg3 span{padding:11px 4px;text-align:center;font-size:14px;font-weight:600;color:var(--muted);border-left:1px solid var(--line2)}
 .seg3 span:first-child{border-left:0} .seg3 span.on{background:var(--accent);color:#fff}
 .switch{display:flex;justify-content:space-between;align-items:center;padding:12px;border:1px solid var(--line2);border-radius:10px;background:#fff}
 .tog{width:46px;height:28px;border-radius:99px;background:var(--accent);position:relative}
 .tog:after{content:"";position:absolute;right:3px;top:3px;width:22px;height:22px;border-radius:50%;background:#fff}
"""


def card(c, size=""):
    if c == "back":
        return f'<span class="pc back {size}"></span>'
    rank, suit = c[:-1], c[-1]
    return (f'<span class="pc {size}{" red" if suit in RED else ""}"><span class="tl">{rank}<br>{SUIT[suit]}</span>'
            f'<span class="mid">{SUIT[suit]}</span></span>')


EMPTY = '<span class="pc" style="border-style:dashed;box-shadow:none;background:transparent"></span>'


def phone_page(body):
    return PHONE.replace("</style>", CARD_CSS + "</style>") + body + END


# 26. Card stop editor
editor = phone_page("""<div class="bar"><a href="#">&larr; Card stops</a><span class="keyc">C3</span></div>
<div class="eyebrow">Card stop 3 of 5</div>
<div class="fld"><b>Name</b><input value="Old mill"></div>
<div class="fld"><b>Description <span class="muted" style="font-weight:400">(optional)</span></b><textarea rows="2">The red sign by the water wheel</textarea></div>
<div class="fld"><b>How the card is got</b><div class="seg3"><span class="on">Automatic</span><span>I'm here</span><span>Staffed</span></div>
 <span class="hint">Dealt as the car passes within the radius. The team's phone must be on and tracking.</span></div>
<div class="fld"><div class="switch"><span><b>Shown on the team's list</b><br><span class="hint">Off: a surprise, it appears when the card is dealt</span></span><span class="tog"></span></div></div>
<div class="fld"><b>Radius</b><div class="row" style="gap:10px;align-items:center"><span class="stepper"><span>−</span><span class="v">150</span><span>+</span></span><span class="small muted">ft · 50 to 500</span></div></div>
<div class="fld"><b>Position</b>
 <div class="gps"><span><b>Captured</b> · ±4 m · 14 readings</span><button style="flex:none">Capture again</button></div>
 <div class="minimap"><span class="rd" style="left:0;right:0;top:46%;height:12px"></span><span class="rd" style="left:62%;top:0;bottom:0;width:10px"></span>
  <span class="pin"></span><span style="position:absolute;left:calc(58% - 52px);top:calc(40% - 44px);width:120px;height:120px;border-radius:50%;border:2px dashed #1d4ed8;opacity:.6"></span></div></div>
<div class="foot"><button class="primary">Save</button><button>Save &amp; next stop</button></div>
<div class="savebar"><span><b>3 changes</b> not saved</span><button>Save version</button></div>""")

# 27. Team phone, running, face up
running = phone_page("""<div class="track"><span class="dot"></span>Tracking on · keep this screen on</div>
<div class="eyebrow">Car 12 · Gravel Travelers</div>
<h1 style="margin:0">Foothills Poker Run</h1>
<div class="handname">Pair of queens</div>
<p class="small muted" style="margin:0 0 10px">3 cards · 2 stops to go</p>
<div class="hand">""" + card("QH") + card("7S") + card("QC") + EMPTY * 2 + """</div>
<h2 class="list-head" style="margin-top:22px">Card stops</h2>
<div class="stoprow done"><span><b>Grange hall</b><br><span class="w">Instruction 1 · dealt 9:42</span></span>""" + card("QH", "sm") + """</div>
<div class="stoprow done"><span><b>Old mill</b><br><span class="w">Near instruction 4 · dealt 10:03</span></span>""" + card("7S", "sm") + """</div>
<div class="stoprow done"><span><b>Water tower</b> <span class="pill">Hidden stop</span><br><span class="w">Dealt 10:21</span></span>""" + card("QC", "sm") + """</div>
<div class="stoprow"><span><b>Covered bridge</b><br><span class="w">Near instruction 9 · stop at the turnout</span></span><button class="primary" style="flex:none">I'm here</button></div>
<div class="stoprow"><span><b>Finish: Bear River park</b><br><span class="w">Staffed · a helper deals your card</span></span><span class="pill">Staffed</span></div>
<p class="note" style="margin-top:12px">There may be more hidden stops along the way: they appear here when you pass them.</p>""")

# 28. Card dealt
dealt = phone_page("""<div class="track"><span class="dot"></span>Tracking on · keep this screen on</div>
<div style="text-align:center;margin-top:40px">
 <div class="eyebrow" style="text-align:center">A hidden stop · 10:21</div>
 <h1 style="margin:4px 0 22px">Water tower</h1>
 """ + card("QC", "big") + """
 <p style="font-size:22px;font-weight:700;margin:22px 0 4px">Queen of clubs</p>
 <p class="muted" style="margin:0">Your hand: <b>pair of queens</b></p>
 <button class="primary" style="margin-top:26px;height:50px;width:100%">Back to the hand</button>
</div>""")

# 29. Face down
facedown = phone_page("""<div class="track"><span class="dot"></span>Tracking on · keep this screen on</div>
<div class="eyebrow">Car 12 · Gravel Travelers</div>
<h1 style="margin:0">Foothills Poker Run</h1>
<div class="handname">3 cards so far</div>
<p class="small muted" style="margin:0 0 10px">Face down until the finish: hands are turned over when the results are out.</p>
<div class="hand">""" + card("back") * 3 + EMPTY * 2 + """</div>
<h2 class="list-head" style="margin-top:22px">Card stops</h2>
<div class="stoprow done"><span><b>Grange hall</b><br><span class="w">Dealt 9:42</span></span>""" + card("back", "sm") + """</div>
<div class="stoprow done"><span><b>Old mill</b><br><span class="w">Dealt 10:03</span></span>""" + card("back", "sm") + """</div>
<div class="stoprow"><span><b>Covered bridge</b><br><span class="w">Near instruction 9</span></span><button class="primary" style="flex:none">I'm here</button></div>""")

# 30. Staffed stop
teams = [("5", "Dust Devils", "8D"), ("7", "Map Readers", None), ("12", "Gravel Travelers", None), ("21", "Rally Rookies", "KS"),
         ("33", "Sidewinders", None)]
rows = "".join(f'<div class="stoprow{" done" if c else ""}"><span><b>Car {n}</b> · {name}</span>'
               + (f'<span class="row" style="gap:8px;align-items:center"><span class="small muted">✓ 10:4{i}</span>{card(c, "sm")}</span>'
                  if c else '<button class="primary" style="flex:none;min-width:84px">Deal</button>') + '</div>'
               for i, (n, name, c) in enumerate(teams))
staffed = phone_page("""<div class="bar"><a href="#">&larr; Staffed stops</a><span class="keyc">C5</span></div>
<div class="eyebrow">Staffed stop</div>
<h1 style="margin:0 0 4px">Finish: Bear River park</h1>
<p class="small muted" style="margin:0 0 6px">Tap a car as it arrives. The card comes from the shoe and shows on the team's phone.</p>
<input placeholder="Car number or team" style="width:100%;box-sizing:border-box;font-size:16px;padding:11px;border:1px solid var(--line2);border-radius:10px;margin:6px 0 4px">
""" + rows + """<p class="small muted" style="margin-top:12px">2 of 5 dealt here · Teams can also scan this stop's QR code.</p>""")

SITE_HEAD = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}"><style>
body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}} {CARD_CSS}
 .mapbox{{height:360px;border-radius:12px;background:#e8efe3;position:relative;overflow:hidden;border:1px solid var(--line)}}
 .mapbox .rd{{position:absolute;background:#fff}} .mapbox .st{{position:absolute;width:18px;height:18px;border-radius:5px;background:#7c3aed;border:2px solid #fff;box-shadow:0 1px 3px #0004}}
 .mapbox .car{{position:absolute;padding:2px 6px;border-radius:99px;background:#1d4ed8;color:#fff;font:700 11px Inter,Arial;border:2px solid #fff}}
 .mapbox .car.late{{background:#dc2626}}
 table.t{{width:100%;border-collapse:collapse}} table.t td,table.t th{{padding:10px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}}
 table.t th{{font-size:12px;text-transform:uppercase;color:var(--muted)}} .mini{{display:flex;gap:4px}}
 .flag{{font-size:12px;font-weight:700;color:#b91c1c;background:#fee2e2;border-radius:99px;padding:2px 8px}}
 .tie{{font-size:12px;font-weight:700;color:#92400e;background:#fef3c7;border-radius:99px;padding:2px 8px}}
</style></head><body class="site"><main>"""

board_rows = [("12", "Gravel Travelers", ["QH", "7S", "QC"], "Pair of queens", "2 min ago", ""),
              ("5", "Dust Devils", ["8D", "8S", "3C", "3H"], "Two pair, eights and threes", "1 min ago", ""),
              ("21", "Rally Rookies", ["KS", "5S"], "King high", "6 min ago", "late"),
              ("7", "Map Readers", ["AH", "AD", "AC"], "Three aces", "just now", ""),
              ("33", "Sidewinders", ["QD", "7C", "2H"], "Queen high", "Finished 10:51", "missed")]
MISSED = ('<span class=flag>Missed 2 stops</span><div class="small muted" style="margin-top:4px">Old mill: track passed 400 ft away<br>'
          'Water tower: no fixes nearby</div>')
BTN = {"missed": '<button class="small primary">Deal missed cards…</button>'}
board = SITE_HEAD + """<nav class="small muted">My events / Foothills Poker Run</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a class="on">Live board</a><a>Results</a><a>Event page</a></nav>
<div class="row between" style="align-items:baseline"><h1 style="margin:0">Live board</h1><span class="muted small">Running · refreshed 10:52:14 · shoe: 1 deck, 37 cards left</span></div>
<div class="mapbox" style="margin:14px 0">
 <span class="rd" style="left:0;right:0;top:55%;height:10px;transform:rotate(-8deg)"></span><span class="rd" style="left:30%;top:0;bottom:0;width:9px;transform:rotate(12deg)"></span>
 <span class="rd" style="left:68%;top:0;bottom:0;width:9px"></span>
 <span class="st" style="left:12%;top:58%"></span><span class="st" style="left:31%;top:30%"></span><span class="st" style="left:52%;top:50%"></span>
 <span class="st" style="left:69%;top:22%"></span><span class="st" style="left:86%;top:46%"></span>
 <span class="car" style="left:36%;top:44%">12</span><span class="car" style="left:58%;top:49%">5</span><span class="car late" style="left:20%;top:56%">21</span><span class="car" style="left:69%;top:34%">7</span><span class="car" style="left:88%;top:38%">33</span>
</div>
<table class="t"><tr><th>Car</th><th>Team</th><th>Cards</th><th>Best hand</th><th>Last heard</th><th></th></tr>""" + "".join(
    f'<tr><td><b>{n}</b></td><td>{name}</td><td><span class="mini">{"".join(card(c, "sm") for c in cs)}</span></td><td>{h}</td>'
    f'<td>{seen} {"<span class=flag>no fixes for 6 min</span>" if st == "late" else ""}{MISSED if st == "missed" else ""}</td>'
    f'<td>{BTN.get(st, """<button class="small">Deal by hand</button>""")}</td></tr>'
    for n, name, cs, h, seen, st in board_rows) + "</table></main></body></html>"

DRAW = ('<div style="border:1px solid #fcd34d;background:#fffbeb;border-radius:10px;padding:10px 12px;min-width:250px">'
        '<b>Draw-off for 4th</b><div class="small muted" style="margin:2px 0 8px">Highest card wins; equal ranks draw again</div>'
        '<div class="small">Round 1: car 12 ' + card("9C", "sm") + ' car 33 ' + card("9H", "sm") + ' <b>equal</b></div>'
        '<button class="small primary" style="margin-top:8px">Draw round 2</button> <button class="small">Set the order by hand</button></div>')
res_rows = [(1, "7", "Map Readers", ["AH", "AD", "AC", "9S", "9D"], "Full house, aces over nines", ""),
            (2, "5", "Dust Devils", ["8D", "8S", "8C", "3C", "3H"], "Full house, eights over threes", ""),
            (3, "21", "Rally Rookies", ["KS", "KH", "10D", "6C", "5S"], "Pair of kings", ""),
            ("4=", "12", "Gravel Travelers", ["QH", "QC", "7S", "4D", "2D"], "Pair of queens, 7-4-2", "draw"),
            ("4=", "33", "Sidewinders", ["QD", "QS", "7C", "4H", "2H"], "Pair of queens, 7-4-2", "")]
results = SITE_HEAD + """<nav class="small muted">My events / Foothills Poker Run</nav>
<nav class="live-tabs" style="margin:10px 0 14px"><a>Live board</a><a class="on">Results</a><a>Event page</a></nav>
<h1 style="margin:0 0 4px">Results</h1><p class="muted" style="margin:0 0 14px">Best five cards from 5 card stops · shared shoe, 1 deck · 5 teams · 1 exact tie to draw off before publishing</p>
<table class="t"><tr><th>Place</th><th>Car</th><th>Team</th><th>Hand</th><th></th></tr>""" + "".join(
    f'<tr><td><b>{pl}</b></td><td>{n}</td><td>{name}</td><td><span class="mini">{"".join(card(c, "sm") for c in cs)}</span>'
    f'<div class="small" style="margin-top:4px">{h}</div></td>'
    + (f'<td rowspan="2">{DRAW}</td>' if t == "draw" else ("" if pl == "4=" else "<td></td>")) + '</tr>'
    for pl, n, name, cs, h, t in res_rows) + "</table></main></body></html>"

rules = SITE_HEAD + """<nav class="small muted">My events / Foothills Poker Run</nav>
<h1 style="margin:6px 0 14px">Foothills Poker Run</h1>
<section class="card" style="max-width:760px"><h2 style="margin-top:0">Live settings · poker rules</h2>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Deck</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> <b>Shared shoe</b>: every team draws from the same shuffled decks, as at a table</label>
  <div style="margin:4px 0 8px 26px" class="small">Decks: <select><option>Enough for everyone (1 for 8 teams × 5 stops)</option><option>2</option><option>3</option></select>
   <span class="muted">· Shuffled when the event goes active. If it runs out, another deck is added.</span></div>
  <label style="display:block;margin:6px 0"><input type="radio"> <b>Fresh deck per team</b>: a team never gets the same card twice</label></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Cards on the team's phone</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> Face up as they're dealt</label>
  <label style="display:block;margin:6px 0"><input type="radio"> Face down until the results are out</label></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Missed stops</b></legend>
  <label style="display:block;margin:6px 0">Fill in automatically at the finish: up to <input type="number" value="1" style="width:56px"> missed stop(s)</label>
  <p class="small muted" style="margin:4px 0">More than that, or a team that doesn't finish, is up to you: the live board offers <b>Deal missed cards</b>.</p></fieldset>
 <fieldset style="border:0;padding:0;margin:0 0 16px"><legend><b>Exact ties</b></legend>
  <label style="display:block;margin:6px 0"><input type="radio" checked> <b>Draw-off</b>: each tied team draws a card, highest wins, equal ranks draw again</label>
  <label style="display:block;margin:6px 0"><input type="radio"> Share the place</label>
  <p class="small muted" style="margin:4px 0">The best five cards count. Wild cards, buying a card and redraws come later.</p></fieldset>
 <label><b>Keep positions for</b> <input type="number" value="30" style="width:70px"> days after the event closes</label>
 <p class="small muted">Phones send their position only while the event runs, between the live times; only organizers see it.</p>
 <button class="primary">Save settings</button></section></main></body></html>"""

BOARDS = {"26. Phone, card stop editor": (editor, 390, 844), "27. Phone, poker run, cards face up": (running, 390, 844),
          "28. Phone, card dealt": (dealt, 390, 844), "29. Phone, poker run, cards face down": (facedown, 390, 844),
          "30. Phone, staffed stop": (staffed, 390, 844), "31. Live board, poker run": (board, 1280, 900),
          "32. Results, poker run": (results, 1280, 640), "33. Poker rules": (rules, 1280, 860)}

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
