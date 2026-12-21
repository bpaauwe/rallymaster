"""Measure every route in the database (opened read-only) and write the results
for review.   python measure_db.py route_db.db data/foothills.map results/

starts.json gives start positions: {"route id": [lat, lon, "where"]}."""
import argparse
import gc
import json
import multiprocessing
import re
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from planner import Names, Planner, parse, plan
from roadmap import RoadMap

PLANNER = None


def read_routes(db):
    con = sqlite3.connect(f"file:{Path(db).resolve()}?mode=ro", uri=True)
    rows = con.execute("select id, title, route, info, description from routes order by id").fetchall()
    con.close()
    return rows


def setup(mapfile):
    global PLANNER
    roads = RoadMap.load(mapfile)
    if Path("places.json").exists():        # stops the map does not have
        roads.places += [(k, *v) for k, v in json.loads(Path("places.json").read_text()).items()]
    PLANNER = Planner(roads, Names(roads))


def measure(job):
    rid, title, text, start = job
    t = time.time()
    PLANNER.legs, PLANNER.fits = {}, {}
    result = plan(PLANNER, parse(text or ""), start)
    return rid, title, result, time.time() - t


def compare(result):
    """Recorded against measured distance between consecutive recorded lines."""
    marks = [(l, result.of(l)) for l in result.lines if l.recorded is not None]
    pairs = []
    values = [l.recorded for l, _ in marks]
    drops = sum(1 for a, b in zip(values, values[1:]) if b < a)
    if len(values) < 4 or drops > len(values) / 5:
        return []                       # leg-by-leg mileages, or too few to tell
    for (a, sa), (b, sb) in zip(marks, marks[1:]):
        if b.recorded > a.recorded and sa and sb and sa.section == sb.section:
            pairs.append((b, b.recorded - a.recorded, sb.miles - sa.miles))
    return pairs


def grade(res):
    """A: every turn followed; B: a few to fix; C: needs work. Turns only."""
    turns = [x for v in res.spots.values() for x in v if x.act.kind in ("TURN", "EXIT")]
    lost = [x for x in turns if x.miles is None]
    joined = [x for x in turns if any("joined by" in f or "starts again" in f or "heading back" in f for f in x.flags)]
    guesses = [x for x in turns if any("best fit" in f or "other way" in f for f in x.flags)]
    trouble = len(lost) + len(joined) + 0.5 * len(guesses)
    share = trouble / max(1, len(turns))
    return ("A" if turns and trouble < 1 else "B" if turns and share <= 0.25 else "C"), len(turns), len(turns) - len(lost)


PAGE = """<!doctype html><meta charset=utf-8><title>%(title)s</title>
<meta name=viewport content="width=device-width,initial-scale=1">
<link rel=stylesheet href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>body{font:15px/1.4 system-ui,sans-serif;margin:0 16px 32px}#m{height:55vh;margin:12px 0}
table{border-collapse:collapse;width:100%%}td,th{text-align:left;padding:4px 8px;border-bottom:1px solid #ddd;vertical-align:top}
td.n{text-align:right;font-variant-numeric:tabular-nums}.f{color:#a33;font-size:13px}.x{background:#fff4e5}
.p{background:#1565c0;color:#fff;border-radius:50%%;text-align:center;line-height:22px;font-size:12px}.p.w{background:#c62828}</style>
<p><a href=index.html>All routes</a><h1>%(title)s</h1><p>%(note)s</p><div id=m></div>
<table><tr><th>Line<th>Recorded<th>Measured<th>Instruction<th>Position</tr>%(rows)s</table>
<script>const d=%(data)s;const m=L.map('m');const u='https://basemap.nationalmap.gov/arcgis/rest/services/',t='/MapServer/tile/{z}/{y}/{x}',o={maxNativeZoom:16,maxZoom:19,attribution:'USGS The National Map; roads: OpenStreetMap contributors'};
const a=L.tileLayer(u+'USGSTopo'+t,o).addTo(m),b=L.tileLayer(u+'USGSImageryOnly'+t,o);L.control.layers({Map:a,Satellite:b}).addTo(m);
const g=L.featureGroup().addTo(m);d.path.forEach(p=>L.polyline(p,{color:'#1565c0',weight:4}).addTo(g));
d.pins.forEach(p=>{const e=document.createElement('div');e.textContent=p[0]+'. '+p[3];L.marker([p[1],p[2]],{icon:L.divIcon({className:'p'+(p[4]?' w':''),iconSize:[22,22],html:String(p[0])})}).bindPopup(e).addTo(g)});
if(g.getLayers().length)m.fitBounds(g.getBounds(),{padding:[20,20]});else m.setView([38.65,-121],9);</script>"""


def write_page(out, rid, title, res, start, letter):
    from html import escape
    from planner import clean
    rows, pins, plain = [], [], []
    for l in res.lines:
        s = res.of(l)
        text = clean(l.text) or l.text
        flags = [f for x in res.spots.get(l.number, []) for f in x.flags]
        where = f"{s.lat:.5f},{s.lon:.5f}" if s else ""
        rows.append(f"<tr{' class=x' if flags else ''}><td class=n>{l.number}<td class=n>{'' if l.recorded is None else l.recorded}"
                    f"<td class=n>{'' if not s else format(s.miles, '.2f')}<td>{escape(text)}"
                    + "".join(f"<div class=f>{escape(f)}</div>" for f in flags) + f"<td>{where}</tr>")
        plain.append(f"{'-' if not s else format(s.miles, '.2f')}|{l.text}|{where}")
        if s:
            pins.append([l.number, round(s.lat, 5), round(s.lon, 5), text[:90], bool(flags)])
    note = f"Grade {letter}. " + (f"Start: {escape(start[2])}." if start else "No start position known: mileage begins at the first turn that could be placed.")
    data = {"path": [[[round(a, 5), round(b, 5)] for a, b in p] for p in res.path], "pins": pins}
    (out / f"route_{rid:02d}.html").write_text(PAGE % {"title": escape(title), "note": note, "rows": "".join(rows),
                                                      "data": json.dumps(data).replace("</", "<\\/")})
    (out / f"route_{rid:02d}.txt").write_text("\n".join(plain) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("db")
    p.add_argument("map")
    p.add_argument("out")
    p.add_argument("--starts", default="starts.json")
    p.add_argument("--only", help="comma-separated route ids")
    p.add_argument("--jobs", type=int, default=5)
    p.add_argument("--show", action="store_true", help="print each route in full")
    a = p.parse_args()
    starts = json.loads(Path(a.starts).read_text()) if Path(a.starts).exists() else {}
    only = {int(x) for x in a.only.split(",")} if a.only else None
    jobs = [(i, t.strip(), r, tuple(starts[str(i)][:2]) if str(i) in starts else None)
            for i, t, r, _, _ in read_routes(a.db) if not only or i in only]
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    work = out / "checks"
    work.mkdir(exist_ok=True)
    good = total = 0
    index = []
    setup(a.map)                # loaded once; the workers share it
    gc.freeze()
    with ProcessPoolExecutor(a.jobs, mp_context=multiprocessing.get_context("fork")) as pool:
        for rid, title, res, took in pool.map(measure, jobs):
            acts = sum(a.kind != "ON" for l in res.lines for a in l.acts)
            placed = sum(1 for s in res.spots.values() for x in s if x.miles is not None)
            sections = {x.section for s in res.spots.values() for x in s if x.miles is not None}
            pairs = compare(res)
            ok = sum(1 for _, r, m in pairs if abs(r - m) <= max(0.15, 0.04 * r))
            good, total = good + ok, total + len(pairs)
            print(f"{rid:>3} {title[:34]:34} placed {placed:>3}/{acts:<3} pieces {len(sections):>2}  "
                  f"agree {ok:>2}/{len(pairs):<2} {'start' if str(rid) in starts else '-':5} {took:4.0f}s")
            letter, turns, followed = grade(res)
            blank = not any(l.recorded is not None for l in res.lines)
            last = max((x.miles for v in res.spots.values() for x in v if x.miles is not None), default=0)
            write_page(out, rid, title, res, starts.get(str(rid)), letter)
            index.append((rid, title, blank, letter, followed, turns, last, str(rid) in starts, ok, len(pairs)))
            body = []
            for l in res.lines:
                s = res.of(l)
                body.append(f"{'' if l.recorded is None else l.recorded:>6} {'' if not s else format(s.miles, '.2f'):>7} "
                            f"{'' if not s else s.section:>2} | {l.text[:95]} | {'' if not s else f'{s.lat:.5f},{s.lon:.5f}'}")
                for x in res.spots.get(l.number, []):
                    body += [f"{'':18}! {f}" for f in x.flags]
            (work / f"{rid:02d}.txt").write_text("\n".join(body) + "\n")
            if a.show:
                print("\n".join(body))
    from html import escape
    rows = "".join(f"<tr><td class=n>{i}<td><a href=route_{i:02d}.html>{escape(t)}</a><td>{g}<td class=n>{f} of {n}<td class=n>{m:.1f}"
                   f"<td>{'yes' if st else 'no'}<td>{f'{ok} of {k}' if k else ''}</tr>"
                   for i, t, b, g, f, n, m, st, ok, k in sorted(index, key=lambda x: (not x[2], x[3], x[0])))
    (out / "index.html").write_text("""<!doctype html><meta charset=utf-8><title>Measured routes</title>
<style>body{font:15px/1.4 system-ui,sans-serif;margin:16px}table{border-collapse:collapse}td,th{text-align:left;padding:4px 10px;border-bottom:1px solid #ddd}td.n{text-align:right}</style>
<h1>Measured routes</h1><p>Routes with no recorded mileages come first. Grade A: every turn followed. B: a few steps to check. C: needs work.</p>
<table><tr><th>Id<th>Route<th>Grade<th>Turns followed<th>Miles measured<th>Start known<th>Legs matching recorded mileage</tr>""" + rows + "</table>")
    for b in (True, False):
        print("without mileages:" if b else "with mileages:", {g: [x[0] for x in sorted(index) if x[2] == b and x[3] == g] for g in "ABC"})
    print(f"recorded legs that agree: {good} of {total}")


if __name__ == "__main__":
    main()
