"""Live TSD rallies: timing and scoring by Car Rallys instead of Richta (design for 1.3.0, Dec 6, 2026),
drawn with the app's own styles (as area_mockups.py). Mock-ups 63 to 70; 71 to 73 (Dec 10): car zero time,
CZT out points, and a pre-run team's test run started when it's ready.

A TSD event picks its timing: Richta (as today) or Car Rallys. With Car Rallys, each team's phone times
the car at every checkpoint by GPS, shows its out times as it comes to each out point, and keeps a log of
the checkpoints it has passed, all without signal; the live board and results come from the phones.
Updated the same evening with the decisions: missed and off-course scores, the NEXTMIN minimum wait,
timing controls, time checks and off-course checkpoints with messages, classes, ties and throw-outs.

usage: python tsd_live_mockups.py OUT_DIR   (writes the .png images to OUT_DIR)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from area_mockups import AREA_CSS, stops_map  # noqa: E402
from poker_mockups import SITE_HEAD, phone_page  # noqa: E402

CSS = """<style>
 .seg2{display:inline-grid;grid-template-columns:1fr 1fr;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden}
 .seg2 span{padding:9px 18px;font-weight:600;color:#475569;text-align:center} .seg2 span.on{background:#2563eb;color:#fff}
 .seg3x{display:inline-grid;grid-template-columns:1fr 1fr 1fr;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden}
 .seg3x span{padding:8px 12px;font-weight:600;color:#475569;text-align:center;font-size:14px} .seg3x span.on{background:#2563eb;color:#fff}
 .kv{display:grid;grid-template-columns:200px 1fr;gap:12px 16px;align-items:center;margin:14px 0}
 .chk td{padding:6px 10px;border-bottom:1px solid #e2e8f0;font-size:14px} .chk th{text-align:left;font-size:12px;color:#64748b;padding:6px 10px;text-transform:uppercase;letter-spacing:.04em}
 .ok{color:#15803d;font-weight:700} .miss{color:#b45309;font-weight:700}
 .clock{font:800 46px/1 ui-monospace,Menlo,Consolas,monospace;letter-spacing:-.02em;margin:2px 0 0}
 .clock small{font-size:15px;font-weight:600;color:#64748b;margin-left:6px;letter-spacing:0}
 .pill{display:inline-block;border-radius:99px;padding:3px 10px;font-size:13px;font-weight:700;background:#e0f2fe;color:#075985}
 .card2{border:1px solid #e2e8f0;border-radius:14px;background:#fff;padding:12px 14px;margin-top:12px}
 .card2 .h{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#64748b}
 .bigt{font:800 40px/1.05 ui-monospace,Menlo,Consolas,monospace;margin:6px 0 2px}
 .out{background:#fff7ed;border:2px solid #fb923c} .out .h{color:#c2410c}
 .log{width:100%;border-collapse:collapse;margin-top:6px} .log td{padding:9px 4px;border-bottom:1px solid #e2e8f0;font-size:15px;vertical-align:top}
 .log td.n{font-weight:800;width:3.4em} .log td.r{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
 .early{color:#1d4ed8;font-weight:700} .late{color:#b91c1c;font-weight:700} .ontime{color:#15803d;font-weight:700}
 .full{position:fixed;inset:0;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:28px;gap:10px}
 .grid{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums} .grid th,.grid td{padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:right;font-size:14px}
 .grid th:nth-child(-n+3),.grid td:nth-child(-n+3){text-align:left} .grid td.z{color:#15803d;font-weight:700} .grid td.hand{background:#fef3c7}
</style>"""

# 63. The event page: Timing
event = SITE_HEAD + CSS + """<nav class="small muted">My events / Gold Country Loop</nav>
<h1 style="margin:10px 0 4px">Gold Country Loop</h1><p class="muted" style="margin:0 0 16px">TSD rally · Sat Oct 23, 2027 · Open</p>
<section class="card"><h2 style="margin-top:0">Timing and scoring</h2>
 <div class="seg2"><span>Richta</span><span class="on">Car Rallys</span></div>
 <p class="small muted" style="margin:8px 0 0">Car Rallys: each team's phone times its car at the checkpoints by GPS, shows its out times, and works without signal. The sheets print the same either way. You can switch back to Richta until the results are published; nothing recorded is lost.</p>
 <div class="kv">
  <b>Score</b><span><input value="1" style="width:56px"> point per <select><option>second</option><option>1/100 minute</option></select> early or late, at most <input value="60" style="width:64px"> points a checkpoint</span>
  <b>A missed checkpoint</b><span><input value="60" style="width:64px"> points</span>
  <b>An off-course checkpoint</b><span><input value="60" style="width:64px"> points, once per checkpoint</span>
  <b>NEXTMIN out times</b><span>at least <select><option>30 s</option></select> after arriving · no two cars get the same minute (when the phone has signal)</span>
  <b>Teams see their result</b><span class="seg3x"><span class="on">At the checkpoint</span><span>At the next out point</span><span>After the event</span></span>
 </div>
 <h3 style="margin:18px 0 6px">Checkpoints and out points</h3>
 <table class="chk"><tr><th></th><th>Where</th><th>Mileage</th><th>Kind</th><th>Message</th><th>Position</th><th></th></tr>
  <tr><td><b>Out</b></td><td>Joe's Diner</td><td>0.00</td><td>TOD 09:50 + car number (CZT)</td><td></td><td class="ok">✓ measured</td><td></td></tr>
  <tr><td><b>CP 1</b></td><td>Checkpoint 1</td><td>8.40</td><td>Timing control, from the out</td><td></td><td class="ok">✓ measured</td><td><a>Throw out…</a></td></tr>
  <tr><td><b>TC</b></td><td>Time check</td><td>11.20</td><td>Time check (not scored)</td><td>Compare with your clock</td><td class="ok">✓ measured</td><td></td></tr>
  <tr><td><b>CP 2</b></td><td>Checkpoint 2</td><td>14.62</td><td>Timing control, from the last checkpoint</td><td></td><td class="ok">✓ measured</td><td><a>Throw out…</a></td></tr>
  <tr><td><b>CP 3</b></td><td>Mill Rd</td><td>—</td><td>Off course</td><td>Wrong road: turn around, back to Oak Rd, then left</td><td class="ok">✓ captured</td><td></td></tr>
  <tr><td><b>Out</b></td><td>Fire Station</td><td>16.00</td><td>NEXTMIN (Flying Start Next Minute)</td><td></td><td class="ok">✓ measured</td><td></td></tr>
  <tr><td><b>CP 4</b></td><td>Checkpoint 4</td><td>21.75</td><td>Timing control, from the out</td><td></td><td class="miss">No position: Measure on a phone</td><td></td></tr>
 </table>
 <p class="small muted" style="margin:8px 0 0">Kinds, messages and positions are set on the route's <a>Checkpoints</a> page. Every checkpoint and out point needs a position before the event is active. Every team needs a car number and a class (the club's classes: Equipped, Unequipped, Novice).</p>
</section></main></body></html>"""

# 64. The team's phone, running
running = phone_page(CSS + """<div class="track"><span class="dot"></span>Timing on · keep this screen on</div>
<div class="eyebrow">Car 7 · Map Readers · Equipped</div>
<div class="clock">10:14:37<small>rally time</small></div>
<p class="small muted" style="margin:2px 0 10px">Your phone's clock is corrected by 2 s.</p>
<div class="card2"><span class="h">Now</span><div style="font-size:19px;font-weight:700;margin-top:4px">Rally section 1</div>
 <div class="small muted">Out of Joe's Diner at 09:57:00 · next out point: Fire Station (NEXTMIN)</div></div>
<div class="card2"><span class="h">Checkpoints · 2 of 3</span>
 <table class="log"><tr><td class="n">CP 2</td><td>10:31:14</td><td class="r"><span class="late">3 s late</span> · 3</td></tr>
  <tr><td class="n">CP 1</td><td>10:08:52</td><td class="r"><span class="ontime">on time</span> · 0</td></tr></table>
 <p class="small muted" style="margin:8px 0 0">Total so far: <b>3</b> points</p></div>
<p class="small muted" style="margin-top:14px">Checkpoints are found by GPS: you don't need to do anything. Times are kept on this phone and sent when there's signal.</p>""")

# 65. Coming to an out point
outpt = phone_page(CSS + """<div class="track"><span class="dot"></span>Timing on · keep this screen on</div>
<div class="eyebrow">Car 7 · Map Readers</div>
<div class="clock">11:02:18<small>rally time</small></div>
<div class="card2 out"><span class="h">Out point · Fire Station</span>
 <div style="font-size:15px;margin-top:6px">You arrived at <b>11:01:41</b>. Your out time:</div>
 <div class="bigt">11:03:00</div><div style="font-size:15px">At least 30 s after arriving, and a minute no other car has. Section 2 is timed from it.</div>
 <div style="font-size:15px;margin-top:8px;font-weight:700">Leave in 0:42</div></div>
<div class="card2"><span class="h">Then</span><div style="font-size:17px;font-weight:700;margin-top:4px">Rally section 2</div>
 <div class="small muted">Timed from your out time</div></div>
<p class="small muted" style="margin-top:14px">A TOD out point shows its time as you come to it: 09:50 + car 7 = <b>09:57:00</b>.</p>""")

# 66. A hidden checkpoint
cp = phone_page(CSS + """<div class="full" style="background:#fef2f2">
 <div class="eyebrow" style="color:#991b1b">Checkpoint</div>
 <div style="font:800 64px/1 Inter,Arial">CP 2</div>
 <div class="late" style="font-size:40px">3 s late</div>
 <div style="font-size:17px">Passed at <b>10:31:14</b> · due 10:31:11</div>
 <div style="font-size:17px">3 points · total 3</div>
 <div class="pill" style="margin-top:8px">Timed since CP 1</div>
 <div style="margin-top:22px;width:100%"><div style="border:1px solid #cbd5e1;border-radius:12px;padding:14px;font-weight:700;background:#fff">OK</div></div>
 <p class="small muted">With results shown "after the event", this says only "CP 2 passed at 10:31:14".</p>
</div>""")

# 67. The live board
rows = [("7", "Map Readers", "CP 2", "3", "Section 1", "just now", ""), ("12", "Gravel Travelers", "CP 2", "5", "Section 1", "1 min ago", ""),
        ("5", "Dust Devils", "CP 1", "0", "Section 1", "2 min ago", ""), ("21", "Rally Rookies", "CP 1", "41", "Section 1", "just now", "CP 1: 41 s early"),
        ("33", "Sidewinders", "Out", "", "At the out point", "9 min ago", "no position 9 min")]
board = SITE_HEAD + AREA_CSS + CSS + """<nav class="small muted">My events / Gold Country Loop / live board</nav>
<nav class="live-tabs" style="margin:10px 0 4px"><a class="on">Live board</a><a>Results</a><a>Event page</a></nav>
<div class="tiles"><div class="tile"><span>Cars</span><b>5</b></div><div class="tile"><span>Checkpoint passes</span><b>7</b></div>
 <div class="tile"><span>Rally time</span><b>10:31:40</b></div><div class="tile warn"><span>No position 5+ min</span><b>1</b></div></div>
<div style="display:grid;grid-template-columns:1.1fr 1fr;gap:20px;align-items:start">
""" + stops_map(440, cars=[("7", 62, 44, False), ("12", 58, 50, False), ("5", 44, 60, False), ("21", 40, 58, False), ("33", 18, 80, True)],
               center_label=False) + """
<table class="t"><tr><th>Car</th><th>Team</th><th>Last</th><th>Points</th><th>Where</th><th>Heard</th></tr>""" + "".join(
    f'<tr><td>{n}</td><td><b>{name}</b>{f"<div style=margin-top:4px><span class=flag>{flag}</span></div>" if flag else ""}</td>'
    f'<td>{last}</td><td style="font-variant-numeric:tabular-nums">{pts}</td><td class="small">{where}</td><td class="small muted">{h}</td></tr>'
    for n, name, last, pts, where, h, flag in rows) + """</table>
</div>
<p class="small muted">The map shows checkpoints (to organizers only) and each car's last position. A car more than 30 s off at a checkpoint is flagged, as is one not heard from in 5 minutes.</p>
</main></body></html>"""

# 68. Results: by class, ties shown as ties, a checkpoint thrown out, off-course penalties
cps = ["CP 1", "CP 2", "CP 4", "CP 5"]
res = [("1", "7", "Map Readers", [0, 3, 1, 0], 0, 0), ("2=", "12", "Gravel Travelers", [1, 5, 0, 0], 0, 1),
       ("2=", "5", "Dust Devils", [0, 4, 0, 2], 0, 0), ("4", "21", "Rally Rookies", [41, 8, 3, 5], 0, 6),
       ("5", "33", "Sidewinders", [2, 60, 7, 4], 60, 9)]
results = SITE_HEAD + CSS + """<nav class="small muted">My events / Gold Country Loop / results</nav>
<nav class="live-tabs" style="margin:10px 0 4px"><a>Live board</a><a class="on">Results</a><a>Event page</a></nav>
<div class="seg3x" style="margin:6px 0 10px;grid-template-columns:repeat(4,auto)"><span class="on">Equipped</span><span>Unequipped</span><span>Novice</span><span>All cars</span></div>
<p class="muted" style="margin:4px 0 14px">Lowest total wins: 1 point a second early or late, at most 60 a checkpoint; missed 60; off course 60. Ties are shared: within one, more checkpoints on time first, then the better worst checkpoint.</p>
<table class="grid"><tr><th>Place</th><th>Car</th><th>Team</th>""" + "".join(f"<th>{c}</th>" for c in cps[:2]) +     """<th style="color:#94a3b8;text-decoration:line-through" title="Thrown out: the sign was on the wrong side of the bridge">CP 3</th>""" +     "".join(f"<th>{c}</th>" for c in cps[2:]) + """<th>Off course</th><th>On time</th><th>Total</th></tr>""" + "".join(
    f"<tr><td><b>{pl}</b></td><td>{car}</td><td><b>{name}</b></td>" + "".join(
        f'<td class="{"z" if p == 0 else ""}{" hand" if car == "33" and i == 1 else ""}">{p}</td>' for i, p in enumerate(pts[:2])) +
    f'<td style="color:#94a3b8;text-decoration:line-through">{thrown}</td>' + "".join(
        f'<td class="{"z" if p == 0 else ""}">{p}</td>' for p in pts[2:]) +
    f"<td>{off or ''}</td><td>{sum(1 for p in pts if p == 0)}</td><td><b>{sum(pts) + off}</b></td></tr>" for pl, car, name, pts, off, thrown in res) + """</table>
<p class="small muted" style="margin-top:10px">CP 3 was thrown out (the sign was on the wrong side of the bridge): it counts for no one. Gravel Travelers and Dust Devils tie on 6; both have two checkpoints on time, and Gravel Travelers' worst is 5 against Dust Devils' 4, so they're listed second. Shaded: set by hand. <a>Download CSV</a></p>
</main></body></html>"""

# 69. A team's times, and setting one by hand
team = SITE_HEAD + CSS + """<nav class="small muted">My events / Gold Country Loop / results / Sidewinders</nav>
<h1 style="margin:10px 0 4px">Car 33 · Sidewinders</h1><p class="muted" style="margin:0 0 14px">Total 82 points · 5th</p>
<table class="grid"><tr><th>Checkpoint</th><th>Timed</th><th>Due</th><th>Passed</th><th>Off</th><th>Points</th><th></th></tr>
 <tr><td><b>Out</b></td><td>TOD 09:50 + 33</td><td>10:23:00</td><td>—</td><td></td><td></td><td></td></tr>
 <tr><td><b>CP 1</b></td><td>since out</td><td>10:34:52</td><td>10:34:54</td><td>2 s late</td><td>2</td><td><a>Set by hand…</a></td></tr>
 <tr><td><b>CP 2</b></td><td>since CP 1</td><td>10:57:14</td><td class="hand">missed</td><td></td><td>60</td><td><a>Set by hand…</a></td></tr>
 <tr><td><b>CP 3</b></td><td>since start</td><td>11:12:40</td><td>11:12:47</td><td>7 s late</td><td>7</td><td><a>Set by hand…</a></td></tr>
</table>
<div class="card" style="margin-top:16px;max-width:560px"><h3 style="margin-top:0">CP 2 · set by hand</h3>
 <div class="kv" style="grid-template-columns:120px 1fr"><b>Passed at</b><span><input value="" placeholder="10:57:20" style="width:120px"> or <label><input type="checkbox" checked> missed</label></span>
  <b>Reason</b><span><input value="Phone lost GPS in the canyon; no time from the checkpoint worker" style="width:100%"></span></div>
 <p class="small muted" style="margin:0 0 10px">The track around CP 2: last position 10:55:02, 0.6 mi before it; next 10:59:40, 0.4 mi after.</p>
 <button class="primary">Save</button></div>
</main></body></html>"""

# 70. An off-course checkpoint, with its message
offc = phone_page(CSS + """<div class="full" style="background:#fff7ed">
 <div class="eyebrow" style="color:#9a3412">Off-course checkpoint</div>
 <div style="font:800 64px/1 Inter,Arial">CP 3</div>
 <div style="font-size:30px;font-weight:800;color:#c2410c">60 points</div>
 <div style="background:#fff;border:2px solid #fb923c;border-radius:14px;padding:14px;font-size:19px;font-weight:600;line-height:1.35;margin-top:8px">
  Wrong road. Turn around, go back to Oak Rd, then turn left.</div>
 <div style="font-size:15px;color:#64748b;margin-top:6px">Passed at 10:44:08</div>
 <div style="margin-top:18px;width:100%"><div style="border:1px solid #cbd5e1;border-radius:12px;padding:14px;font-weight:700;background:#fff">OK</div></div>
 <p class="small muted">A time check looks like this too, in grey: "Time check · 2 s early · not scored", with its own message.</p>
</div>""")

BOARDS = {"63. TSD event, timing and scoring": (event, 1280, 760), "64. Phone, TSD running": (running, 390, 844),
          "65. Phone, TSD out point": (outpt, 390, 844), "66. Phone, TSD checkpoint result": (cp, 390, 844),
          "67. Live board, TSD": (board, 1280, 640), "68. Results, TSD": (results, 1280, 460),
          "69. A team's TSD times, set by hand": (team, 1280, 640), "70. Phone, TSD off-course checkpoint": (offc, 390, 844)}

# 71. The event page: car zero time, and out points counted from it (CZT +20)
czt_event = SITE_HEAD + CSS + """<nav class="small muted">My events / Gold Country Loop</nav>
<h1 style="margin:10px 0 4px">Gold Country Loop</h1><p class="muted" style="margin:0 0 16px">TSD rally · Sat Oct 23, 2027 · Open</p>
<section class="card"><h2 style="margin-top:0">Event details</h2>
 <div class="kv" style="grid-template-columns:200px 1fr">
  <b>Date</b><span><input value="10/23/2027" style="width:140px"></span>
  <b>Car zero time</b><span><input value="09:30:00" style="width:120px"> <span class="small muted">Car 1 leaves at 09:31:00, car 12 at 09:42:00. Out points written <code>CZT +20</code> count from it.</span></span>
 </div></section>
<section class="card" style="margin-top:16px"><h2 style="margin-top:0">Timing and scoring</h2>
 <h3 style="margin:6px 0 6px">Checkpoints and out points</h3>
 <table class="chk"><tr><th></th><th>Where</th><th>Mileage</th><th>Kind</th><th>Out times</th><th>Position</th></tr>
  <tr><td><b>Out</b></td><td>Ophir Rd at the old school</td><td>0.00</td><td>CZT +0</td><td>09:30 + car number · car 1 09:31:00</td><td class="ok">✓</td></tr>
  <tr><td><b>CP 1</b></td><td>Checkpoint 1</td><td>2.80</td><td>Timing control, from the last checkpoint</td><td></td><td class="ok">✓</td></tr>
  <tr><td><b>Out</b></td><td>Lunch at the park</td><td>12.40</td><td>CZT +75</td><td>10:45 + car number · car 1 10:46:00</td><td class="ok">✓</td></tr>
  <tr><td><b>Out</b></td><td>Fire Station</td><td>16.00</td><td>NEXTMIN</td><td>the next free minute, 30 s after arriving</td><td class="ok">✓</td></tr>
  <tr><td><b>Out</b></td><td>Joe's Diner</td><td>21.00</td><td>TOD 11:50</td><td style="color:#b45309"><b>A clock time: it doesn't move with the car zero time.</b> 140 min after it now; <a>make it CZT +140</a></td><td class="ok">✓</td></tr>
 </table>
 <p class="small muted" style="margin:8px 0 0">Change the car zero time and every CZT out point moves with it, on the phones and the rally master sheet. In Richta, a CZT out point is a CZT checkpoint at car zero time + 20 min.</p>
</section></main></body></html>"""

# 72. A pre-run team's phone: Start when ready
test_ready = phone_page(CSS + """<div class="track"><span class="dot"></span>Timing on · keep this screen on</div>
<div class="eyebrow">Car 99 · Course Crew · <span class="pill" style="background:#fef3c7;color:#92400e">Test run</span></div>
<div class="clock">13:40:22<small>rally time</small></div>
<p class="small muted" style="margin:2px 0 10px">Your phone's clock is right.</p>
<div class="card2 out"><span class="h">Test run · Out: Ophir Rd at the old school</span>
 <div style="font-size:15px;margin-top:6px">You're a pre-run team, so you start when you're ready: your out time is the next whole minute after you press Start. Every out time and checkpoint after it moves with it.</div>
 <div style="margin-top:12px;border-radius:12px;padding:16px;font-weight:800;font-size:19px;text-align:center;background:#2563eb;color:#fff">Start when ready</div>
 <div class="small muted" style="margin-top:8px">The event's own time for car 99 is 11:09:00.</div></div>
<div class="card2"><span class="h">Checkpoints · 0 of 4</span><p class="small muted" style="margin:6px 0 0">TC 1 at the start: passed 13:39:50 · not scored</p></div>""")

# 73. ...and its countdown
test_count = phone_page(CSS + """<div class="track"><span class="dot"></span>Timing on · keep this screen on</div>
<div class="eyebrow">Car 99 · Course Crew · <span class="pill" style="background:#fef3c7;color:#92400e">Test run</span></div>
<div class="clock">13:40:31<small>rally time</small></div>
<div class="card2 out"><span class="h">Test run · Out: Ophir Rd at the old school</span>
 <div style="font-size:15px;margin-top:6px">Your out time:</div>
 <div class="bigt">13:41:00</div><div style="font-size:15px;font-weight:700">Leave in 0:29</div>
 <div class="small muted" style="margin-top:8px">2 h 32 min after the event's time for car 99: every out time and checkpoint is moved by that much. <a>Start again</a> clears this run.</div></div>
<div class="card2"><span class="h">Now</span><div style="font-size:19px;font-weight:700;margin-top:4px">Rally section 1</div>
 <div class="small muted">Out at 13:41:00 · next out point: Lunch at the park, 14:55:00</div></div>""")

BOARDS.update({"71. TSD event, car zero time and CZT out points": (czt_event, 1280, 700),
               "72. Phone, TSD test run, start when ready": (test_ready, 390, 844),
               "73. Phone, TSD test run, countdown": (test_count, 390, 844)})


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
