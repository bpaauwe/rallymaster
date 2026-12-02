"""Q&A rally mock-ups (Phase 2 design), drawn with the app's own site.css and phone styles."""
import pathlib
import re

HERE = pathlib.Path(__file__).parent  # writes the .html boards here; usage: python qa_mockups.py OUT_DIR
APP = pathlib.Path(__file__).resolve().parents[4] / "tsd_rally"
CSS = (APP / "static" / "site.css").as_uri()
play_style = re.search(r"<style>(.*?)</style>", (APP / "templates" / "play" / "base.html").read_text(), re.S).group(1)

PHONE = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}"><style>
body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
{play_style}
 .qs{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}}
 .qs a{{display:flex;gap:12px;align-items:flex-start;padding:12px;background:var(--card);border:1px solid var(--line);border-radius:10px;
  text-decoration:none;color:var(--ink);box-shadow:0 1px 2px #0f172a0d}}
 .qs .num{{flex:none;width:34px;height:34px;border-radius:8px;background:var(--accent-bg);color:var(--accent-ink);font-weight:700;display:flex;align-items:center;justify-content:center}}
 .qs .body{{flex:1;min-width:0}} .qs .q{{font-size:16px;font-weight:600;line-height:1.3}}
 .qs .meta{{font-size:13px;color:var(--muted);margin-top:4px}} .qs .ans{{font-size:14px;margin-top:6px;color:#166534}}
 .qs .pts{{flex:none;font-size:13px;color:var(--muted);text-align:right}}
 .qs a.done .num{{background:#dcfce7;color:#166534}}
 .choice{{display:block;width:100%;text-align:left;padding:14px 16px;margin:0 0 10px;border:1px solid var(--line2);border-radius:10px;background:#fff;font:inherit;font-size:17px}}
 .choice.on{{border-color:var(--accent);background:var(--accent-bg);font-weight:600;box-shadow:inset 0 0 0 1px var(--accent)}}
 .progress{{height:8px;background:var(--line);border-radius:99px;overflow:hidden;margin:10px 0 4px}} .progress i{{display:block;height:100%;background:#16a34a}}
 .proof{{width:100%;aspect-ratio:4/3;border-radius:10px;background:linear-gradient(160deg,#7fb2e5,#cfe3f5 55%,#6f9a55 56%);position:relative;overflow:hidden}}
 .proof .chicken{{position:absolute;left:52%;top:18%;width:30%;height:62%;background:#f5f0e6;border-radius:45% 45% 20% 20%;box-shadow:inset -8px -8px 0 #e6ddc9}}
 .proof .comb{{position:absolute;left:62%;top:12%;width:10%;height:9%;background:#d33;border-radius:50% 50% 30% 30%}}
 .proof .p{{position:absolute;bottom:14%;width:13%;height:34%;border-radius:40% 40% 10% 10%}}
</style></head><body class="site play"><main>
<div class="brand"><span>Route Sheets · Live</span><span class="who">Car 12 · Gravel Travelers</span></div>"""
END = "</main></body></html>"

QUESTIONS = [
    (1, "What color is the barn at the corner?", "Near instruction 3", 2, "Red"),
    (2, "What year is on the mill's sign?", "Near instruction 6", 3, "1887"),
    (3, "What color is the church door?", "Multiple choice", 1, None),
    (4, "Selfie of your whole team with the giant chicken", "Near instruction 9 · photo", 5, "Photo sent"),
    (5, "Bonus: what is painted on the water tower?", "Anywhere on the route", 4, None),
]
items = "".join(
    f'<li><a href="#"{" class=done" if a else ""}><span class="num">{n}</span><span class="body"><span class="q">{q}</span>'
    f'<span class="meta" style="display:block">{m}</span>{f"<span class=ans style=display:block>Your answer: <b>{a}</b></span>" if a else ""}</span>'
    f'<span class="pts">{p} pt{"s" if p != 1 else ""}</span></a></li>' for n, q, m, p, a in QUESTIONS)
questions = PHONE + f"""<div class="eyebrow">Saturday, April 17, 2027</div><h1>Gold Country Q&amp;A Rally</h1>
<div class="chips"><span class="chip ok">Running</span></div>
<div class="card stack" style="gap:8px;margin-top:14px"><p class="small muted" style="margin:0">Answer the questions as you drive. You can change an answer until the event moves to scoring.</p>
 <div class="progress"><i style="width:60%"></i></div><span class="small">3 of 5 answered · 15 points in play</span>
 <div class="row" style="gap:10px;margin-top:4px"><a class="btn primary tall" href="#">Route instructions</a></div></div>
<h2 class="list-head">Questions</h2><ul class="qs">{items}</ul>{END}"""

answer = PHONE + """<p><a href="#">&larr; Questions</a></p>
<div class="eyebrow">Question 3 of 5 · 1 point</div><h1 style="font-size:24px">What color is the church door?</h1>
<p class="small muted" style="margin:6px 0 16px">Near instruction 5. Pick one.</p>
<button class="choice">Red</button><button class="choice on">Blue</button><button class="choice">Green</button><button class="choice">White</button>
<p class="small" style="margin:6px 0 0"><span style="color:#166534;font-weight:600">Saved ✓</span> <span class="muted">You can change it until scoring.</span></p>
<p class="small muted" style="margin:22px 0 6px">A number question looks like this:</p><div class="card"><div class="eyebrow" style="color:var(--muted)">Question 2 · 3 points</div>
 <p style="margin:6px 0 10px;font-weight:600">What year is on the mill's sign?</p>
 <div class="row" style="gap:8px;flex-wrap:nowrap"><input value="1887" inputmode="numeric" style="flex:1 1 auto;min-width:0;width:100%;font-size:18px;padding:12px"><button class="primary" style="height:48px">Save</button></div>
 <p class="tiny muted" style="margin:8px 0 0">Tap Save. No signal? The answer is kept on the phone and sent when it reconnects.</p></div>
""" + END

proof = PHONE + """<p><a href="#">&larr; Questions</a></p>
<div class="eyebrow">Question 4 of 5 · 5 points · photo</div><h1 style="font-size:24px">Selfie of your whole team with the giant chicken</h1>
<p class="small muted" style="margin:6px 0 14px">Near instruction 9. An organizer checks it after the event.</p>
<div class="proof"><span class="chicken"></span><span class="comb"></span>
 <span class="p" style="left:14%;background:#2f4f7f"></span><span class="p" style="left:30%;background:#7f2f4f"></span></div>
<p class="small" style="margin:10px 0 0"><span style="color:#166534;font-weight:600">Photo sent ✓</span> <span class="muted">10:42 AM</span></p>
<div class="row" style="gap:10px;margin-top:14px"><button class="primary big" style="flex:1">Retake photo</button></div>
<p class="note" style="margin-top:12px">Only your team and the event's organizers can see this photo. It's deleted 30 days after the event.</p>
""" + END

SITE = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{CSS}"><style>
body.site{{font-family:Inter,'Liberation Sans',Arial,sans-serif}}
 .qnav{{display:flex;flex-direction:column;gap:6px}} .qnav a{{display:flex;justify-content:space-between;gap:8px;padding:9px 12px;border-radius:8px;text-decoration:none;color:var(--ink);border:1px solid transparent}}
 .qnav a.on{{background:var(--accent-bg);border-color:#bfdbfe;font-weight:600}} .qnav .n{{font-size:13px;color:var(--muted)}} .qnav .todo{{color:#9a3412;font-weight:600;font-size:13px}}
 .group{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 14px;align-items:center;padding:12px 14px;border:1px solid var(--line);border-radius:10px;background:#fff}}
 .group .a{{font-size:18px;font-weight:600}} .group .teams{{font-size:13px;color:var(--muted);grid-column:1}}
 .group .acts{{grid-row:1/3;grid-column:2;display:flex;gap:8px}}
 .group.right{{border-color:#86efac;background:#f0fdf4}} .group.wrong{{border-color:#fecaca;background:#fef2f2}}
 .verdict{{font-size:13px;font-weight:600}} .verdict.right{{color:#166534}} .verdict.wrong{{color:#991b1b}}
 .photos{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}}
 .ph{{border:1px solid var(--line);border-radius:10px;overflow:hidden;background:#fff}} .ph .img{{aspect-ratio:4/3;background:linear-gradient(160deg,#7fb2e5,#cfe3f5 55%,#6f9a55 56%)}}
 .ph .cap{{padding:8px 10px;font-size:13px;display:flex;justify-content:space-between;align-items:center}}
</style></head><body class="site">
<header class="sn-bar"><a class="sn-brand" href="#"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#1d4ed8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4"/><path d="M5 4h12l-2 4 2 4H5"/></svg>Route Sheets</a>
 <nav class="sn-links"><a href="#">Route library</a><a href="#" aria-current="page">My routes &amp; events</a><a href="#">New route</a><a href="#">Tutorial</a></nav>
 <div class="sn-user"><span>Bob Paauwe</span><form><button type="button">Sign out</button></form></div></header><main>"""

grading = SITE + """<nav class="small muted"><a href="#">My events</a> / <a href="#">Gold Country Q&amp;A Rally</a> / grading</nav>
<div class="row between" style="margin:10px 0 16px"><div><h1>Grading</h1><p class="muted" style="margin:6px 0 0">7 answers to grade · 18 teams · Running: grade as answers come in, or after</p></div>
 <a class="btn" href="#">Results</a></div>
<div class="cols"><aside class="side" style="max-width:300px;flex:0 1 280px"><div class="card" style="padding:12px"><div class="qnav">
 <a href="#"><span>Q1 · barn color</span><span class="n">auto</span></a>
 <a href="#"><span>Q2 · mill year</span><span class="n">auto</span></a>
 <a href="#"><span>Q3 · church door</span><span class="n">auto</span></a>
 <a href="#"><span>Q4 · chicken selfie</span><span class="todo">3 photos</span></a>
 <a href="#" class="on"><span>Q5 · water tower</span><span class="todo">4 to grade</span></a>
</div></div></aside>
<div class="main stack" style="gap:14px">
 <section class="card stack" style="gap:12px"><div class="row between"><h2 style="margin:0">Q5 · Bonus: what is painted on the water tower?</h2><span class="badge plain">4 points · text, no answer key</span></div>
  <p class="small muted" style="margin:0">Identical answers are grouped, ignoring case and punctuation. Marking a group decides it for every team that gave it.</p>
  <div class="group"><span class="a">eagle</span><span class="teams">9 teams: 3, 5, 7, 12, 14, 18, 21, 22, 30</span><span class="acts"><button class="primary">Correct</button><button>Wrong</button></span></div>
  <div class="group"><span class="a">bald eagle</span><span class="teams">4 teams: 2, 9, 11, 27</span><span class="acts"><button class="primary">Correct</button><button>Wrong</button></span></div>
  <div class="group right"><span class="a">an eagle with a flag</span><span class="teams">2 teams: 6, 15 · <span class="verdict right">Correct</span> (Bob, 2:14 PM)</span><span class="acts"><button class="small">Change</button></span></div>
  <div class="group wrong"><span class="a">hawk</span><span class="teams">2 teams: 8, 19 · <span class="verdict wrong">Wrong</span> (Bob, 2:14 PM)</span><span class="acts"><button class="small">Change</button></span></div>
  <div class="group"><span class="a">(no answer)</span><span class="teams">1 team: 4</span><span class="acts"><span class="small muted">scores 0</span></span></div>
 </section>
 <section class="card stack" style="gap:12px"><div class="row between"><h2 style="margin:0">Q4 · Selfie with the giant chicken</h2><span class="badge plain">5 points · photo</span></div>
  <div class="photos">
   <div class="ph"><div class="img"></div><div class="cap"><span>Car 12</span><span class="row" style="gap:6px"><button class="small primary">Correct</button><button class="small">Wrong</button></span></div></div>
   <div class="ph"><div class="img" style="filter:hue-rotate(20deg)"></div><div class="cap"><span>Car 21</span><span class="row" style="gap:6px"><button class="small primary">Correct</button><button class="small">Wrong</button></span></div></div>
   <div class="ph"><div class="img" style="filter:brightness(.8)"></div><div class="cap"><span>Car 5</span><span class="row" style="gap:6px"><button class="small primary">Correct</button><button class="small">Wrong</button></span></div></div>
  </div>
  <p class="tiny muted" style="margin:0">Click a photo to see it full size. Proof photos are seen only by the team and this event's organizers.</p>
 </section>
</div></div></main></body></html>"""

ROWS = [(1, 30, "Map Readers", 15, "5 of 5"), (2, 12, "Gravel Travelers", 13, "4 of 5"), (2, 21, "Rally Rookies", 13, "4 of 5"),
        (4, 5, "Dust Devils", 9, "3 of 5"), (5, 7, "Mapless", 6, "3 of 5")]
rows = "".join(f'<tr><td><strong>{p}</strong>{" <span class=\"muted small\">tie</span>" if p == 2 else ""}</td><td>{c}</td><td>{n}</td>'
               f'<td style="text-align:right"><strong>{s}</strong></td><td style="text-align:right">{r}</td><td><button class="small">Answers</button></td></tr>'
               for p, c, n, s, r in ROWS)
QROWS = [("Q1", "What color is the barn at the corner?", 2, "red; maroon", "16 of 18"),
         ("Q2", "What year is on the mill's sign?", 3, "1887 (±1)", "12 of 18"),
         ("Q3", "What color is the church door?", 1, "Blue", "17 of 18"),
         ("Q4", "Selfie with the giant chicken", 5, "photo", "14 of 18"),
         ("Q5", "Bonus: what is painted on the water tower?", 4, "eagle; bald eagle; an eagle with a flag", "15 of 18")]
qrows = "".join(f'<tr><td><strong>{k}</strong></td><td>{q}</td><td style="text-align:right">{p}</td><td class="small">{a}</td><td style="text-align:right">{r}</td></tr>'
                for k, q, p, a, r in QROWS)
results = SITE + f"""<nav class="small muted"><a href="#">My events</a> / <a href="#">Gold Country Q&amp;A Rally</a> / results</nav>
<div class="row between top" style="margin:10px 0 16px"><div><h1>Results</h1>
 <p class="muted" style="margin:6px 0 0">18 teams · 5 questions · 15 points in play · highest total wins · <strong>not final</strong>: teams see results when you close the event</p></div>
 <div class="row" style="gap:8px"><a class="btn" href="#">Grading <span class="badge warn" style="margin-left:4px">0 left</span></a><a class="btn" href="#">Download CSV</a></div></div>
<section class="card" style="padding:0"><table class="list"><thead><tr><th>Place</th><th>Car</th><th>Team</th><th style="text-align:right">Points</th><th style="text-align:right">Correct</th><th></th></tr></thead><tbody>{rows}</tbody></table></section>
<h2 style="margin:24px 0 10px">Questions</h2>
<section class="card" style="padding:0"><table class="list"><thead><tr><th>Question</th><th></th><th style="text-align:right">Points</th><th>Accepted answers</th><th style="text-align:right">Correct</th></tr></thead><tbody>{qrows}</tbody></table></section>
</main></body></html>"""

BOARDS = {"16. Phone, Q&A questions": (questions, 390, 844), "17. Phone, answering a question": (answer, 390, 844),
          "17b. Phone, photo proof": (proof, 390, 844), "18. Q&A grading queue": (grading, 1280, 1000),
          "19. Q&A results": (results, 1280, 800)}

if __name__ == "__main__":
    import sys
    from playwright.sync_api import sync_playwright
    out = pathlib.Path(sys.argv[1])
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, (html, w, h) in BOARDS.items():
            f = HERE / f"{name}.html"
            f.write_text(html)
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1)
            pg.goto(f.as_uri()); pg.wait_for_timeout(150)
            pg.screenshot(path=str(out / f"{name}.png"), full_page=w > 500)
            pg.close()
            print(name)
        b.close()
