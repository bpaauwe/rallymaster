"""Mock-ups for event stages (Draft, Open, Active, Closed), drawn with the app's own site.css.
Writes one HTML page per board here; render.py turns them into PNGs."""
import pathlib

HERE = pathlib.Path(__file__).parent  # writes the .html boards next to this file
CSS = "file:///home/claude/rallymaster/tsd_rally/static/site.css"
LEAFLESS = ""

HEAD = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}">
<style>
 body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
 .stages{{display:flex;gap:0;margin:0 0 18px;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden}}
 .stage{{flex:1;padding:10px 16px;font-size:14px;color:var(--muted);border-right:1px solid var(--line);position:relative}}
 .stage:last-child{{border-right:0}} .stage b{{display:block;font-size:15px;color:var(--ink)}}
 .stage.done b::before{{content:"\\2713  ";color:#16a34a}}
 .stage.now{{background:var(--accent-bg);box-shadow:inset 0 -3px 0 var(--accent)}} .stage.now b{{color:var(--accent-ink)}}
 .stage.later b{{color:var(--muted)}}
 details.fold>summary{{list-style:none;display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}}
 details.fold>summary::before{{content:"";width:0;height:0;border-left:8px solid var(--muted);border-top:6px solid transparent;border-bottom:6px solid transparent}}
 details.fold[open]>summary::before{{transform:rotate(90deg)}}
 details.fold>summary h2{{margin:0}} details.fold .peek{{color:var(--muted);font-size:14px}} details.fold[open] .peek{{display:none}}
 details.fold>.fold-body{{margin-top:16px}}
 .seg{{display:inline-flex;border:1px solid var(--line2);border-radius:9px;overflow:hidden}}
 .seg span{{padding:9px 18px;font-size:15px;border-right:1px solid var(--line2);background:#fff}} .seg span:last-child{{border-right:0}}
 .seg span.on{{background:var(--accent);color:#fff;font-weight:600}}
 .next{{border:1px solid #bfdbfe;background:#f8fbff}}
 .lock{{font-size:13px;color:var(--muted)}} .lock::before{{content:"\\1F512  "}}
 .chip{{display:inline-block;font-size:12px;padding:2px 8px;border-radius:999px;background:#eef0f2;color:#3f4650}}
 .chip.test{{background:#fef3c7;color:#7c2d12}} .chip.ok{{background:#dcfce7;color:#166534}}
 .toggle{{display:inline-block;width:34px;height:20px;border-radius:999px;background:#cbd5e1;position:relative;vertical-align:middle}}
 .toggle::after{{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#fff}}
 .toggle.on{{background:#16a34a}} .toggle.on::after{{left:16px}}
 table.list td{{padding:9px 8px;border-bottom:1px solid #f1f5f9;vertical-align:middle}}
 .note-box{{background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:10px 14px;font-size:14px}}
 .big-links{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
 .big-links a{{display:block;padding:16px 18px;border:1px solid var(--line);border-radius:10px;background:#fff;text-decoration:none;color:var(--ink)}}
 .big-links a b{{display:block;font-size:17px;color:var(--accent)}} .big-links a span{{font-size:14px;color:var(--muted)}}
 dialog{{display:block;position:fixed;top:120px;left:50%;transform:translateX(-50%);margin:0;border:1px solid var(--line);border-radius:12px;padding:20px 22px;width:34rem;box-shadow:0 16px 48px #0f172a33;background:#fff}}
 .shade{{position:fixed;inset:0;background:#0f172a66}}
</style></head><body class="site">
<header class="sn-bar">
 <a class="sn-brand" href="#"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#1d4ed8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4"/><path d="M5 4h12l-2 4 2 4H5"/></svg>Route Sheets</a>
 <nav class="sn-links" aria-label="Main"><a href="#">Route library</a><a href="#" aria-current="page">My routes &amp; events</a><a href="#">New route</a><a href="#">Tutorial</a></nav>
 <div class="sn-user"><span>Bob</span><form><button type="button">Sign out</button></form></div>
</header><main>"""
FOOT = "</main></body></html>"

STEPS = [("draft", "Draft", "Set up. Only organizers see it."),
         ("open", "Open", "Teams added. Phones see name and date."),
         ("active", "Active", "The event runs. Setup is locked."),
         ("closed", "Closed", "Results. Read-only.")]


def stages(now):
    idx = [s[0] for s in STEPS].index(now)
    out = []
    for i, (k, label, text) in enumerate(STEPS):
        cls = "done" if i < idx else ("now" if i == idx else "later")
        out.append(f'<div class="stage {cls}"><b>{label}</b>{text}</div>')
    return '<div class="stages" role="list" aria-label="Event stage">' + "".join(out) + "</div>"


def title(status, badge="plain"):
    return f"""<nav class="small muted"><a href="#">My events</a> / Foothills Photo Rally</nav>
<div class="row between top" style="margin:10px 0 16px">
 <div class="stack" style="gap:6px"><div class="row" style="gap:10px"><h1>Foothills Photo Rally</h1><span class="badge {badge}">{status}</span></div>
  <span class="muted">Saturday, March 14, 2027 · <a href="#">Example SCC</a> · Photo rally · you are an organizer</span></div>
 <div class="row" style="gap:8px"><a class="btn" href="#">Copy to a new event</a><button class="danger">Delete event</button></div>
</div>"""


def fold(id_, title_, peek, body="", open_=False, extra=""):
    return f"""<details class="card fold" id="{id_}"{' open' if open_ else ''}><summary><h2>{title_}</h2>{extra}<span class="peek">{peek}</span></summary>
<div class="stack fold-body" style="gap:12px">{body}</div></details>"""


DETAILS_FORM = """<div class="grid3">
 <label class="f"><span>Event title</span><input value="Foothills Photo Rally"></label>
 <label class="f"><span>Subtitle</span><input placeholder="(optional)"></label>
 <label class="f"><span>Event date</span><input value="03/14/2027"></label>
 <label class="f"><span>Distances shown in</span><select><option>Feet and miles</option></select></label>
 <label class="f"><span>Number of cars</span><input value="Follows the teams (0)" disabled style="color:#64748b;background:#f8fafc"></label>
</div>
<fieldset style="border:1px solid var(--line);border-radius:8px;margin:0;padding:10px 14px"><legend style="font-weight:600;padding:0 4px">Logo</legend>
 <div class="row"><label><input type="radio" checked> Club logo</label><label><input type="radio"> This event's own</label><label><input type="radio"> None</label></div></fieldset>
<div><button class="primary">Save event details</button></div>"""

ORGS = """<section class="card stack" style="gap:10px"><h2 style="margin:0">Organizers</h2>
 <div class="row between small"><span>Bob</span><span class="muted">Organizer</span></div>
 <div class="row between small"><span>Ann</span><span class="muted">Organizer</span></div>
 <div class="row between small"><span>Sue</span><span class="muted">Helper</span></div>
 <span class="tiny muted">{note}</span></section>"""


def page(main, side):
    return f'<div class="cols"><div class="main stack" style="gap:14px">{main}</div><aside class="side stack" style="gap:14px">{side}</aside></div>'


# ---------------------------------------------------------------- Draft
draft = HEAD + title("Draft", "warn") + stages("draft") + page(
    fold("details", "Event details", "", DETAILS_FORM, open_=True)
    + fold("route", "Route", "Foothills Photo Rally · version 3 · 14 photo spots")
    + fold("scoring", "Scoring rules", "most a spot scores 656 ft · not marked 820 ft · the last mark counts")
    + fold("print", "Print for the event", "3 of 5 items selected · copies follow the teams"),
    """<section class="card stack next" style="gap:10px"><h2 style="margin:0">Next: open the event</h2>
 <p class="small" style="margin:0">Teams can then be added and their phones can join. They see only the event's name and date until it's active, unless you let a team pre-run.</p>
 <p class="small" style="margin:0">Helpers see the event once it's open.</p>
 <div><button class="primary">Open the event</button></div></section>"""
    + ORGS.format(note="Helpers can't see a draft event. The route stays hidden from everyone but its editors and this event's organizers until the event closes.")
) + FOOT

# ---------------------------------------------------------------- Open
TEAMS_OPEN = """<table class="list"><thead><tr><th>Car</th><th>Team</th><th>Code</th><th>Phones</th><th>Pre-run</th><th></th></tr></thead><tbody>
<tr><td>1</td><td>Course Crew <span class="chip test">Test</span></td><td><code>K7M2QX</code></td><td>2 joined</td><td><span class="toggle on"></span></td><td><button class="small">Edit</button></td></tr>
<tr><td>2</td><td>Proof Runners <span class="chip test">Test</span></td><td><code>H3TQ9W</code></td><td>1 joined</td><td><span class="toggle on"></span></td><td><button class="small">Edit</button></td></tr>
<tr><td>12</td><td>Gravel Travelers</td><td><code>PB4N8R</code></td><td>1 joined</td><td><span class="toggle"></span></td><td><button class="small">Edit</button></td></tr>
<tr><td>21</td><td>Rally Rookies <span class="chip">self sign-up</span></td><td><code>W9DK3E</code></td><td>1 joined</td><td><span class="toggle"></span></td><td><button class="small">Edit</button></td></tr>
<tr><td>—</td><td>Dust Devils</td><td><code>MZ7C2A</code></td><td><span class="muted">none yet</span></td><td><span class="toggle"></span></td><td><button class="small">Edit</button></td></tr>
</tbody></table>
<div class="row" style="gap:8px"><input placeholder="Car" style="width:5em"><input placeholder="Team name"><button>Add team</button><a class="btn" href="#">Print team cards</a></div>
<div class="note-box"><b>Pre-run teams</b> see the route and photo spots now and can mark them; their marks show as Test on the live board and results. Other teams see only the name and date until the event is active.</div>"""

LIVE_OPEN = """<div class="grid3">
 <label class="f"><span>Self sign-up</span><select><option>On until the event is active</option></select></label>
 <label class="f"><span>Live from</span><input value="08:30 AM"></label>
 <label class="f"><span>Live until</span><input value="02:00 PM"></label></div>
<div class="row between notice"><span>Event code <b style="letter-spacing:.08em">QF4H2M</b> · teams sign up at rally.example.org/join</span><a class="small" href="#">Print the sign-up QR code</a></div>
<div><button class="primary">Save live settings</button></div>"""

open_ = HEAD + title("Open", "tsd") + stages("open") + page(
    fold("teams", "Teams", "", TEAMS_OPEN, open_=True, extra='<span class="muted small">5 teams · 2 pre-run</span>')
    + fold("live", "Live settings", "self sign-up on · live 8:30 AM to 2:00 PM · code QF4H2M", LIVE_OPEN, open_=True)
    + '<div class="row" style="gap:8px"><a class="btn" href="#">Live board</a><a class="btn" href="#">Results (test)</a></div>'
    + fold("details", "Event details", "Saturday, March 14, 2027 · feet and miles · 5 cars")
    + fold("route", "Route", "version 3 · 14 photo spots · changing it clears test marks")
    + fold("scoring", "Scoring rules", "most a spot scores 656 ft · not marked 820 ft")
    + fold("print", "Print for the event", "3 of 5 items selected · copies: 5 (one per team)"),
    """<section class="card stack next" style="gap:10px"><h2 style="margin:0">Next: make the event active</h2>
 <p class="small" style="margin:0">On the day. Event details, the route and the print list lock; teams, live settings and scoring stay open. Every team sees the route and photo spots.</p>
 <div><button class="primary">Make active…</button></div>
 <p class="tiny muted" style="margin:0">Back to draft isn't available: 4 teams have phones joined.</p></section>"""
    + ORGS.format(note="Helpers see the name, date and teams. The route, photos and live board open to them when the event is active.")
) + FOOT

# ---------------------------------------------------------------- Make active dialog
make_active = open_.replace(FOOT, "") + """<div class="shade"></div><dialog open>
 <div class="row between" style="margin-bottom:10px"><h2 style="margin:0">Make the event active?</h2><button class="small">Close</button></div>
 <p style="margin:0 0 12px">Every team will see the route and photo spots. Event details, the route and the print list lock.</p>
 <p style="margin:0 0 8px"><b>2 pre-run teams</b> have <b>11 marks</b>. What happens to them?</p>
 <label style="display:block;margin:0 0 6px"><input type="radio" checked> Delete the test teams and their marks</label>
 <label style="display:block;margin:0 0 14px"><input type="radio"> Keep the teams, delete their marks</label>
 <div class="row" style="gap:8px"><button class="primary">Make active</button><button>Cancel</button></div>
</dialog>""" + FOOT

# ---------------------------------------------------------------- Active
ACTIVE_TEAMS = """<table class="list"><thead><tr><th>Car</th><th>Team</th><th>Code</th><th>Spots marked</th><th>Last seen</th><th></th></tr></thead><tbody>
<tr><td>12</td><td>Gravel Travelers</td><td><code>PB4N8R</code></td><td>9 of 14</td><td>2 min ago</td><td><button class="small">Edit</button></td></tr>
<tr><td>21</td><td>Rally Rookies</td><td><code>W9DK3E</code></td><td>7 of 14</td><td>5 min ago</td><td><button class="small">Edit</button></td></tr>
<tr><td>23</td><td>Mapless <span class="chip">self sign-up</span></td><td><code>T2RH7N</code></td><td>2 of 14</td><td>just now</td><td><button class="small">Edit</button></td></tr>
<tr><td>5</td><td>Dust Devils</td><td><code>MZ7C2A</code></td><td>6 of 14</td><td style="color:#9a3412">24 min ago</td><td><button class="small">Edit</button></td></tr>
</tbody></table>
<div class="row" style="gap:8px"><input placeholder="Car" style="width:5em"><input placeholder="Team name"><button>Add team</button><a class="btn" href="#">Print team cards</a></div>"""

active = HEAD + title("Active", "ok") + stages("active") + page(
    """<section class="card stack" style="gap:12px"><div class="row between"><h2 style="margin:0">Live phase</h2><span class="small muted">live 8:30 AM to 2:00 PM</span></div>
 <div class="row" style="gap:14px"><div class="seg"><span>Viewing</span><span class="on">Running</span><span>Scoring</span></div>
 <span class="small muted">Teams are marking spots. Switch to Scoring when the last car is in.</span></div></section>
 <div class="big-links"><a href="#"><b>Live board</b><span>4 teams · 24 of 56 spots marked · 1 not seen 20+ min</span></a>
 <a href="#"><b>Results</b><span>Provisional until the event is closed</span></a></div>"""
    + fold("teams", "Teams", "", ACTIVE_TEAMS, open_=True, extra='<span class="muted small">4 teams · self sign-up on</span>')
    + fold("live", "Live settings", "self sign-up on, including while it runs · code QF4H2M")
    + fold("scoring", "Scoring rules", "most a spot scores 656 ft · not marked 820 ft · editable while scoring")
    + fold("print", "Print for the event", "copies: 4 (one per team) · print and download only", extra='<span class="lock">list locked</span>')
    + fold("details", "Event details", "Saturday, March 14, 2027 · route version 3 · feet and miles", extra='<span class="lock">locked</span>'),
    """<section class="card stack next" style="gap:10px"><h2 style="margin:0">Next: close the event</h2>
 <p class="small" style="margin:0">When the results are checked. Teams then see the final results, and the event becomes read-only.</p>
 <div><button class="primary">Close the event</button></div>
 <p class="tiny muted" style="margin:0">Back to open isn't available: teams have marked spots.</p></section>"""
    + ORGS.format(note="Helpers can use the live board, check teams in by hand and print. They can't change teams or scoring.")
) + FOOT

# ---------------------------------------------------------------- Closed
RESULTS = """<table class="list"><thead><tr><th>Place</th><th>Car</th><th>Team</th><th style="text-align:right">Total</th><th style="text-align:right">Missed</th></tr></thead><tbody>
<tr><td><b>1</b></td><td>12</td><td>Gravel Travelers</td><td style="text-align:right">1,240 ft</td><td style="text-align:right">0</td></tr>
<tr><td><b>2</b></td><td>21</td><td>Rally Rookies</td><td style="text-align:right">2,915 ft</td><td style="text-align:right">1</td></tr>
<tr><td><b>3</b></td><td>5</td><td>Dust Devils</td><td style="text-align:right">4,480 ft</td><td style="text-align:right">2</td></tr>
<tr><td><b>4</b></td><td>23</td><td>Mapless</td><td style="text-align:right">8,020 ft</td><td style="text-align:right">6</td></tr>
</tbody></table>
<div class="row" style="gap:8px"><a class="btn primary" href="#">Full results</a><a class="btn" href="#">Download CSV</a></div>"""

closed = HEAD + title("Closed") + stages("closed") + page(
    fold("results", "Results", "", RESULTS, open_=True, extra='<span class="badge ok">Final · teams can see them</span>')
    + fold("print", "Print for the event", "download the sheets as printed", extra='<span class="lock">read-only</span>')
    + fold("details", "Event details", "Saturday, March 14, 2027 · 4 teams · route version 3", extra='<span class="lock">read-only</span>')
    + fold("teams", "Teams", "4 teams", extra='<span class="lock">read-only</span>'),
    """<section class="card stack" style="gap:10px"><h2 style="margin:0">This event is over</h2>
 <p class="small" style="margin:0">Run it again with <b>Copy to a new event</b>: same route, rules and print list, as a new draft with no teams.</p>
 <div class="row" style="gap:8px"><a class="btn primary" href="#">Copy to a new event</a></div>
 <p class="tiny muted" style="margin:0">Need to fix a result? <a href="#">Reopen for scoring</a>: teams stop seeing results until you close it again.</p></section>"""
    + ORGS.format(note="The route's own visibility applies again now that the event is over.")
) + FOOT

# ---------------------------------------------------------------- Phone before active
PHONE_CSS = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="{CSS}"><style>
 body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
 .play main{{max-width:30rem;padding:20px 18px 32px}}
 .brand{{display:flex;justify-content:space-between;font-size:13px;font-weight:600;color:var(--muted);margin-bottom:14px}} .brand .who{{font-weight:400}}
 .eyebrow{{font-size:12px;font-weight:600;letter-spacing:.04em;color:#047857;text-transform:uppercase}}
 .play h1{{font-size:26px;margin:4px 0 0}}
 .chip{{font-size:12px;padding:3px 9px;border-radius:999px;background:#eef0f2;color:#3f4650;display:inline-block;margin-top:8px}}
 .code{{font:700 28px ui-monospace,Menlo,Consolas,monospace;letter-spacing:.1em}}
</style></head><body class="site play"><main>"""
phone = PHONE_CSS + """<div class="brand"><span>Route Sheets · Live</span><span class="who">Car 12 · Gravel Travelers</span></div>
<div class="eyebrow">Saturday, March 14, 2027</div><h1>Foothills Photo Rally</h1><span class="chip">Not active yet</span>
<div class="card stack" style="gap:8px;margin-top:14px"><p style="margin:0">You're signed up. The route instructions and photo spots appear here when the event starts on the morning of the rally.</p>
 <p class="small muted" style="margin:0">Keep this page saved to your home screen, or join again on the day with your team code.</p></div>
<div class="card stack" style="gap:6px;margin-top:14px;text-align:center"><span class="small muted">Your team code</span><span class="code">PB4N8R</span>
 <span class="tiny muted">A second phone in the car can join with this code.</span></div>
<p style="margin-top:14px"><button class="link small">Leave this team on this phone</button></p>
</main></body></html>"""

BOARDS = {
    "11. Event page, draft": (draft, 1280, 1000),
    "12. Event page, open": (open_, 1280, 1240),
    "12b. Make the event active": (make_active, 1280, 820),
    "13. Event page, active": (active, 1280, 1180),
    "14. Event page, closed": (closed, 1280, 900),
    "15. Phone, before the event is active": (phone, 390, 844),
}
for name, (html, w, h) in BOARDS.items():
    (HERE / f"{name}.html").write_text(html)
print("\n".join(BOARDS))
