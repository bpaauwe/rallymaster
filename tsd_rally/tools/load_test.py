"""Load test for a poker run: 60 phones (by default) driving the route at once.

Builds a throwaway database with a poker run (five automatic card stops along a road, one staffed
finish), starts the app behind a real HTTP server, and then, for each car, does what its phone does:
joins its team, keeps a fix every 5 s while driving at 50 mph, posts them every 15 s
(POST /team/fixes) and asks for its hand every 20 s (GET /team/hand). Two organizers watch the live
board (GET board.json every 15 s), and a helper deals each car its card at the staffed finish.
Cars start a few seconds apart, so they pass the stops at different moments, as on the day.

At the end it prints each request's response times (median, 95th percentile, slowest), any errors,
and checks the dealing: every car got one card at each stop it passed, and no card was dealt twice.

usage: python tools/load_test.py [--cars 60] [--minutes 6] [--speed 1] [--processes 1]

--speed 10 runs the same drive ten times faster (posts every 1.5 s): a stress test well past the
real load. --processes N serves from N forked processes (as Passenger may), sharing one SQLite file.
"""
import argparse
import json
import math
import os
import pathlib
import re
import statistics
import sys
import tempfile
import threading
import time

import requests

APP = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

R = 6371000.0
LAT, LON = 38.9000, -121.0000
MPH50 = 50 * 0.44704
STOPS_M = [800, 2400, 4000, 5600, 7200]          # automatic card stops along the road, m east of the start
FINISH_M = 8000


def east(m):
    return math.degrees(m / (R * math.cos(math.radians(LAT))))


def route_text():
    lines = ["[ROUTE]", "0.00 | Start at the grange hall", "5.00 | Finish at Bear River park", "[STOPS]"]
    for i, m in enumerate(STOPS_M, 1):
        lines.append(f"C{i} | card | {LAT + math.degrees(12 / R):.6f},{LON + east(m):.6f} | shown how=auto | Stop {i}")
    lines.append(f"C{len(STOPS_M) + 1} | card | qr | shown | Finish")
    return "\n".join(lines) + "\n"


class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.times, self.errors = {}, {}

    def add(self, name, seconds, status):
        with self.lock:
            self.times.setdefault(name, []).append(seconds)
            if status >= 400 or status == 0:
                self.errors.setdefault(name, {}).setdefault(status, 0)
                self.errors[name][status] += 1

    def report(self):
        print(f"\n{'request':<22}{'count':>7}{'median ms':>11}{'p95 ms':>9}{'max ms':>9}{'errors':>8}")
        for name, ts in sorted(self.times.items()):
            ts = sorted(ts)
            p95 = ts[min(len(ts) - 1, int(len(ts) * 0.95))]
            errs = sum(self.errors.get(name, {}).values())
            print(f"{name:<22}{len(ts):>7}{statistics.median(ts) * 1000:>11.0f}{p95 * 1000:>9.0f}{ts[-1] * 1000:>9.0f}{errs:>8}")
        if self.errors:
            print("errors by status:", self.errors)


def timed(stats, name, fn, *a, **kw):
    t = time.perf_counter()
    try:
        r = fn(*a, **kw)
        status = r.status_code
    except requests.RequestException:
        r, status = None, 0
    stats.add(name, time.perf_counter() - t, status)
    return r


def token(html):
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ""


def setup(tmp, cars):
    """A database with the event running and `cars` teams. Returns (app, join codes, event id)."""
    os.environ["RALLY_DATABASE"] = str(tmp / "module.sqlite3")
    import app as app_module
    import db
    app = app_module.create_app({"TESTING": False, "DATABASE": str(tmp / "load.sqlite3"), "SECRET_KEY": "load-test",
                                 "ADMIN_EMAIL": "master@example.com", "ADMIN_PASSWORD": "masterpass1", "ADMIN_NAME": "M",
                                 "PREVIEW_TYPES": "poker"})
    c = app.test_client()

    def post(url, data):
        page = c.get(url if not url.endswith(("/new", "/teams", "/organizers")) else "/dashboard").data.decode()
        return c.post(url, data=dict(data, csrf_token=token(page) or token(c.get("/dashboard").data.decode())))
    c.post("/login", data={"email": "master@example.com", "password": "masterpass1",
                           "csrf_token": token(c.get("/login").data.decode())})
    post("/admin/clubs/new", {"name": "Load Test Club", "region": "", "admin_email": "master@example.com"})
    r = post("/routes/new", {"title": "Load Test Poker Run", "data": route_text(), "kind": "poker", "visibility": "private",
                             "action": "save"})
    rid = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    post("/events/new", {"club_id": 1, "route_id": rid, "title": "Load Test Poker Run", "event_date": time.strftime("%Y-%m-%d")})
    with app.app_context():
        eid = db.one("SELECT id FROM events")["id"]
        db.run("UPDATE events SET status = 'open' WHERE id = ?", eid)
    for i in range(cars):
        post(f"/events/{eid}/teams", {"action": "add", "name": f"Team {i + 1}", "car_no": str(i + 1)})
    with app.app_context():
        db.run("UPDATE events SET status = 'active', live_status = 'running' WHERE id = ?", eid)
        codes = [r["join_code"] for r in db.all("SELECT join_code FROM teams ORDER BY car_no")]
    return app, codes, eid, c


def phone(base, code, car, args, stats, start_ms, t_start, results):
    s = requests.Session()
    page = timed(stats, "join (GET)", s.get, f"{base}/join/{code}")
    timed(stats, "join (POST)", s.post, f"{base}/join/{code}", data={"csrf_token": token(page.text if page else "")})
    stagger = car * 4.0                                 # cars leave 4 s apart
    pending, last_post, last_hand, sim = [], 0.0, 0.0, 0.0
    end = FINISH_M / MPH50 + stagger + 30
    while sim < end:
        sim = (time.time() - t_start) * args.speed
        drove = max(0.0, (sim - stagger)) * MPH50
        if drove <= FINISH_M + 200:
            t_ms = start_ms + int(sim * 1000)
            if not pending or t_ms - pending[-1]["t"] >= 5000:
                pending.append({"t": t_ms, "lat": LAT + math.degrees(10 / R), "lon": LON + east(min(drove, FINISH_M)),
                                "acc": 6, "speed": MPH50 if 0 < drove < FINISH_M else 0})
        if sim - last_post >= 15 and pending:
            r = timed(stats, "POST /team/fixes", s.post, f"{base}/team/fixes", json={"fixes": pending})
            if r is not None and r.ok:
                results["dealt"] += len(r.json().get("dealt", []))
                pending = []
            last_post = sim
        if sim - last_hand >= 20:
            timed(stats, "GET /team/hand", s.get, f"{base}/team/hand")
            last_hand = sim
        time.sleep(0.25 / args.speed)
    if pending:
        timed(stats, "POST /team/fixes", s.post, f"{base}/team/fixes", json={"fixes": pending})


def organizer(base, app_client_cookie, eid, args, stats, stop):
    s = requests.Session()
    s.cookies.set("session", app_client_cookie)
    while not stop.is_set():
        timed(stats, "GET board.json", s.get, f"{base}/events/{eid}/board.json")
        stop.wait(15 / args.speed)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cars", type=int, default=60)
    ap.add_argument("--speed", type=float, default=1.0, help="how much faster than real time (1 = the real load)")
    ap.add_argument("--processes", type=int, default=1, help="serve from this many forked processes")
    ap.add_argument("--port", type=int, default=5191)
    args = ap.parse_args()
    tmp = pathlib.Path(tempfile.mkdtemp())
    print(f"Setting up {args.cars} teams ...")
    app, codes, eid, c = setup(tmp, args.cars)
    cookie = next((ck.value for ck in c._cookies.values() if ck.key == "session"), None) if hasattr(c, "_cookies") else None
    if cookie is None:
        cookie = c.get_cookie("session").value
    from werkzeug.serving import make_server
    srv = make_server("127.0.0.1", args.port, app, threaded=args.processes == 1, processes=args.processes)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{args.port}"
    stats, results, stop = Stats(), {"dealt": 0}, threading.Event()
    drive_s = (FINISH_M / MPH50 + args.cars * 4 + 30)
    start_ms = int(time.time() * 1000) - int(drive_s * 1000) - 5000    # fix times all in the past, in order
    print(f"Driving: about {drive_s / 60:.1f} min of event time at {args.speed:g}x "
          f"({drive_s / args.speed / 60:.1f} min here), {'%d processes' % args.processes if args.processes > 1 else 'threads'}")
    t_start = time.time()
    orgs = [threading.Thread(target=organizer, args=(base, cookie, eid, args, stats, stop)) for _ in range(2)]
    cars = [threading.Thread(target=phone, args=(base, code, i, args, stats, start_ms, t_start, results))
            for i, code in enumerate(codes)]
    for t in orgs + cars:
        t.start()
    for t in cars:
        t.join()
    # the helper at the staffed finish deals every car
    helper = requests.Session()
    helper.cookies.set("session", cookie)
    page = helper.get(f"{base}/events/{eid}/staffed/C{len(STOPS_M) + 1}").text
    tok = token(page)
    with app.app_context():
        import db
        ids = [r["id"] for r in db.all("SELECT id FROM teams ORDER BY car_no")]
    for tid in ids:
        timed(stats, "POST staffed deal", helper.post, f"{base}/events/{eid}/staffed/C{len(STOPS_M) + 1}",
              data={"csrf_token": tok, "team_id": tid}, allow_redirects=False)
    stop.set()
    for t in orgs:
        t.join()
    took = time.time() - t_start
    stats.report()
    with app.app_context():
        import db
        n_awards = db.one("SELECT COUNT(*) n FROM awards")["n"]
        n_auto = db.one("SELECT COUNT(*) n FROM awards a JOIN checkins c ON c.id = a.checkin_id WHERE c.source = 'auto'")["n"]
        dealt_rows = db.one("SELECT COUNT(*) n FROM poker_shoe WHERE deck_key = 'main' AND dealt_at IS NOT NULL")["n"]
        dup = db.one("SELECT COUNT(*) n FROM (SELECT team_id, stop_key FROM awards GROUP BY team_id, stop_key HAVING COUNT(*) > 1)")["n"]
        fixes = db.one("SELECT COUNT(*) n FROM track_fixes")["n"]
        short = db.all("SELECT t.car_no, COUNT(a.id) n FROM teams t LEFT JOIN awards a ON a.team_id = t.id GROUP BY t.id "
                       "HAVING n < ?", len(STOPS_M) + 1)
        mode = db.one("PRAGMA journal_mode")[0]
    want = args.cars * (len(STOPS_M) + 1)
    print(f"\n{took:.0f} s · {fixes} fixes stored · journal mode {mode}")
    print(f"cards: {n_awards} of {want} ({n_auto} automatic) · shoe rows dealt {dealt_rows} · same stop twice: {dup}")
    if short:
        print("cars short of a card:", [(r["car_no"], r["n"]) for r in short])
    ok = n_awards == want == dealt_rows and dup == 0 and not stats.errors
    print("PASS" if ok else "FAIL")
    srv.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
