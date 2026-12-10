"""Live TSD, step 3: the event's timing (Richta or Car Rallys) and switching, the scoring, club classes,
teams' car numbers and classes, and what has to be ready before the event goes active (tsd_live.py)."""
import json

import pytest

from conftest import set_stage
from test_route_management import make_route, row

ROUTE = """[RALLY]
OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30 |  |  | 38.80,-121.10
2.00 | Left at the Y | | | | CP 1 | 38.90,-121.00
4.00 | Left at the church | | | | CP 2
"""


@pytest.fixture()
def tsd_event(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Loop", ROUTE, kind="tsd")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Loop", "event_date": "2030-10-17"})
    return bob, row(app, "SELECT id FROM events")["id"], rid


def settings(app):
    return json.loads(row(app, "SELECT settings_json FROM events")["settings_json"] or "{}")


def test_richta_by_default_and_switching(app, tsd_event):
    bob, eid, rid = tsd_event
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="timing"' in page and "by Richta" in page and 'id="teams"' not in page      # as before: not live
    assert "Checkpoints (CSV, for Richta)" in page and "CP 2" in page
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    assert settings(app)["timing"] == "app"
    set_stage(bob, eid, "open")
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="teams"' in page and "by Car Rallys" in page and "Save scoring" in page
    assert "CP 2 has no position" in page                                                 # what's missing
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Map Readers", "car_no": "7"})
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "richta"})
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="teams"' not in page and row(app, "SELECT COUNT(*) AS n FROM teams")["n"] == 1     # kept, hidden
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    assert "Map Readers" in bob.get(f"/events/{eid}").data.decode()                        # back again
    set_stage(bob, eid, "closed")
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "richta"})
    assert settings(app)["timing"] == "app"                                                # not once closed


def test_scoring(app, tsd_event):
    bob, eid, _ = tsd_event
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    assert 'value="60"' in bob.get(f"/events/{eid}").data.decode()                         # the defaults
    bob.post(f"/events/{eid}/timing", {"action": "scoring", "points": "2", "unit": "hund", "cap": "100", "missed": "150",
                                       "off_course": "80", "show": "after", "min_wait": "15"})
    assert settings(app)["tsd"] == {"unit": "hund", "points": 2, "cap": 100, "missed": 150, "off_course": 80,
                                    "show": "after", "min_wait": 15}
    bob.post(f"/events/{eid}/timing", {"action": "scoring", "points": "-1", "unit": "bad", "cap": "x", "min_wait": "7"})
    assert settings(app)["tsd"]["points"] == 2 and settings(app)["tsd"]["min_wait"] == 15  # nonsense: kept as it was


def test_classes_and_going_active(app, client, tsd_event):
    bob, eid, rid = tsd_event
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    for name in ("Equipped", "Unequipped", "Novice"):
        bob.post(f"/clubs/{slug}/classes", {"action": "add", "name": name})
    bob.post(f"/clubs/{slug}/classes", {"action": "add", "name": "novice"})                  # a duplicate
    ids = [r["id"] for r in app_rows(app, "SELECT id FROM club_classes ORDER BY position")]
    assert len(ids) == 3
    bob.post(f"/clubs/{slug}/classes", {"action": "up", "class_id": ids[2]})
    bob.post(f"/clubs/{slug}/classes", {"action": "rename", "class_id": ids[2], "name": "Rookie"})
    assert [r["name"] for r in app_rows(app, "SELECT name FROM club_classes ORDER BY position")] == ["Equipped", "Rookie", "Unequipped"]
    ann = client().signup("Ann", "ann@example.com")
    assert ann.post(f"/clubs/{slug}/classes", {"action": "add", "name": "X"}).status_code == 403
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    set_stage(bob, eid, "open")
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'name="class_id"' in page and "Rookie" in page
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Map Readers", "car_no": "7", "class_id": str(ids[0])})
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Dust Devils"})
    r = bob.post(f"/events/{eid}/stage", {"action": "forward"}, follow_redirects=True).data.decode()
    assert "can&#39;t go active yet" in r and "CP 2 has no position" in r and "car number: Dust Devils" in r \
        and "class: Dust Devils" in r
    assert row(app, "SELECT status FROM events")["status"] == "open"
    t = row(app, "SELECT id FROM teams WHERE name = 'Dust Devils'")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "save", "team_id": t, "name": "Dust Devils", "car_no": "5", "class_id": str(ids[2])})
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    bob.post(f"/routes/{rid}/checkpoints/4", {"lat": "38.95", "lon": "-121.02", "radius_ft": "200", "dir_mode": "any"})
    bob.post(f"/routes/{rid}/checkpoints/save", {"action": "save"})
    assert vid != row(app, "SELECT current_version_id AS v FROM routes")["v"]
    newv = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    with app.app_context():
        import db
        db.run("UPDATE events SET route_version_id = ?", newv)
    r = bob.post(f"/events/{eid}/stage", {"action": "forward"}, follow_redirects=True).data.decode()
    assert row(app, "SELECT status FROM events")["status"] == "active", r[r.find("flash"):r.find("flash") + 600]
    # a removed class comes off its teams
    bob.post(f"/clubs/{slug}/classes", {"action": "remove", "class_id": ids[0]})
    assert row(app, "SELECT class_id FROM teams WHERE name = 'Map Readers'")["class_id"] is None


def app_rows(app, sql):
    with app.app_context():
        import db
        return db.all(sql)


def test_self_signup_and_the_phone(app, client, tsd_event):
    bob, eid, _ = tsd_event
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    bob.post(f"/clubs/{slug}/classes", {"action": "add", "name": "Equipped"})
    cid = row(app, "SELECT id FROM club_classes")["id"]
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/live", {"self_signup": "until_live", "live_from": "", "live_until": ""})
    code = row(app, "SELECT join_code FROM events")["join_code"]
    phone = client()
    assert 'name="class_id"' in phone.get(f"/signup/{code}").data.decode()
    r = phone.post(f"/signup/{code}", {"car_no": "12", "name": "Gravel Travelers"})
    assert r.status_code == 400 and "Choose your class" in r.data.decode()
    phone.post(f"/signup/{code}", {"car_no": "12", "name": "Gravel Travelers", "class_id": str(cid)})
    assert row(app, "SELECT class_id FROM teams")["class_id"] == cid
    page = phone.get("/team/").data.decode()
    assert "Car 12" in page and "Equipped" in page and "times your car at each checkpoint" in page
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "richta"})
    assert "Timing for this event is by Richta" in phone.get("/team/").data.decode()


def test_other_types_have_no_timing_section(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Drive", "[ROUTE]\n0.00 | Start", kind="drive")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Drive", "event_date": "2030-10-17"})
    eid = row(app, "SELECT id FROM events")["id"]
    assert 'id="timing"' not in bob.get(f"/events/{eid}").data.decode()
    assert bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"}).status_code == 404


ROUTE2 = """[RALLY]
OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30 |  |  | 38.80,-121.10
2.00 | Left at the Y | | | | CP 1 | 38.90,-121.00 | Nice work
OUTPOINT | 3.00 | Out: Fire Station | NEXTMIN | 30 |  |  | 38.92,-121.00
4.00 | Left at the church | | | | CP 2 | 38.95,-121.02
"""


def running(app, client, make_club, route=ROUTE2, show=None):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Loop", route, kind="tsd")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Loop", "event_date": "2030-10-17"})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    if show:
        bob.post(f"/events/{eid}/timing", {"action": "scoring", "show": show, "min_wait": "30"})
    set_stage(bob, eid, "open")
    teams = []
    for car, name in ((7, "Map Readers"), (12, "Gravel Travelers")):
        bob.post(f"/events/{eid}/teams", {"action": "add", "name": name, "car_no": str(car)})
        code = row(app, f"SELECT join_code FROM teams WHERE car_no = {car}")["join_code"]
        phone = client()
        phone.post(f"/join/{code}")
        teams.append(phone)
    set_stage(bob, eid, "active", "running")
    return bob, eid, teams


def post_json(c, url, data):
    return c.c.post(url, json=data)


def test_phone_page_and_data(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    page = p7.get("/team/").data.decode()
    assert "tsd-run.js" in page and 'id="tsd-clock"' in page and "track.js" in page
    import html
    data = json.loads(html.unescape(page.split('data-data="')[1].split('"')[0]))
    s0, s1 = data["sections"]
    assert data["car"] == 7 and s0["out"]["clock"] == 9 * 3600 + 57 * 60                      # TOD 09:50 + car 7
    assert s0["controls"][0]["cp_sec"] == 240 and s0["controls"][0]["message"] == "Nice work"
    assert s1["out"]["kind"] == "nextmin" and s1["out"]["clock"] is None
    assert p7.get("/team/tsd/time").get_json()["ms"] > 0


def test_nextmin_out_times_are_unique(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    arrived = 10 * 3600 + 24 * 60 + 50                                                          # 10:24:50
    a = post_json(p7, "/team/tsd/out", {"line": 4, "arrived": arrived}).get_json()
    b = post_json(p12, "/team/tsd/out", {"line": 4, "arrived": arrived + 2}).get_json()
    assert a["out"] == 10 * 3600 + 26 * 60 and b["out"] == 10 * 3600 + 27 * 60                  # 30 s wait; not shared
    assert post_json(p7, "/team/tsd/out", {"line": 4, "arrived": arrived + 99}).get_json()["out"] == a["out"]   # the same
    assert post_json(p7, "/team/tsd/out", {"line": 3, "arrived": arrived}).status_code == 400   # a checkpoint
    assert row(app, "SELECT at FROM tsd_times WHERE line = 4 AND team_id = (SELECT id FROM teams WHERE car_no = 7)")["at"] == arrived


def test_times_count_once_and_phone_outs(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    r = post_json(p7, "/team/tsd/times", {"times": [{"line": 3, "at": 36000.5, "evidence": [[38.9, -121, 1]]},
                                                      {"line": 99, "at": 1}, {"line": 3, "at": 36100}]})
    assert r.get_json()["saved"] == [3, 3]
    assert row(app, "SELECT at FROM tsd_times WHERE line = 3")["at"] == 36000.5                  # the first counts
    post_json(p12, "/team/tsd/times", {"times": [{"line": 4, "at": 37000, "out": 37080}]})        # worked out offline
    o = row(app, "SELECT out, source FROM tsd_outs")
    assert (o["out"], o["source"]) == (37080, "phone")
    set_stage(bob, eid, "active", "scoring")
    assert post_json(p7, "/team/tsd/times", {"times": [{"line": 5, "at": 1}]}).status_code == 403
    set_stage(bob, eid, "active", "running")
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "richta"})
    assert post_json(p7, "/team/tsd/times", {"times": [{"line": 5, "at": 1}]}).status_code == 409


def test_results_after_the_event_hide_the_perfect_times(app, client, make_club):
    bob, eid, (p7, _) = running(app, client, make_club, show="after")
    import html
    page = p7.get("/team/").data.decode()
    data = json.loads(html.unescape(page.split('data-data="')[1].split('"')[0]))
    assert all(c["cp_sec"] is None and c["elapsed"] is None for s in data["sections"] for c in s["controls"])
    assert data["scoring"]["show"] == "after"


def test_points():
    import tsd_live
    sc = dict(tsd_live.DEFAULTS)
    assert [tsd_live.points(d, sc) for d in (0, 0.4, 0.5, -3.2, 59.6, 400)] == [0, 0, 1, 3, 60, 60]
    sc.update(unit="hund", points=1)
    assert tsd_live.points(3, sc) == 5 and tsd_live.points(-0.6, sc) == 1


START_TC = """[ODOMETER CHECK]
0.00 | Time check at the start | | | | TIME CHECK | 38.80,-121.0995 | If you see this, your phone is timing
0.00 | Start of odometer check
1.00 | End of odometer check
OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30 |  |  | 38.80,-121.10
[RALLY]
2.00 | Left at the Y | | | | CP 1 | 38.90,-121.00
"""


def test_a_time_check_at_the_start(app, client, make_club):
    """A time check before the car leaves, in the odometer check or before any section, shows the phone is
    timing: it's allowed there, untimed, and sent to the phone."""
    import tsd_timing
    segs, errors = tsd_timing.timed_route(START_TC)
    assert errors == [] and [(r.line_no, r.cp_kind, r.cp_sec) for s in segs for r in s.rows if r.is_cp] == [(2, "check", None), (7, "last", 240)]
    segs, errors = tsd_timing.timed_route("0.00 | Time check | | | | TIME CHECK | 38.8,-121.1\n" + START_TC)
    assert errors == []
    _, errors = tsd_timing.timed_route(START_TC.replace("TIME CHECK", "CP 9"))
    assert "checkpoints are not allowed in a odometer check" in errors[0]                  # only time checks
    bob, eid, (p7, _) = running(app, client, make_club, route=START_TC)
    import html
    data = json.loads(html.unescape(p7.get("/team/").data.decode().split('data-data="')[1].split('"')[0]))
    first, rally = data["sections"]
    assert first["label"] == "At the start" and first["untimed"] and first["controls"][0]["tag"] == "TC 1"
    assert first["controls"][0]["message"] == "If you see this, your phone is timing"
    assert rally["label"] == "Rally section 1" and rally["controls"][0]["cp_sec"] == 240
    assert post_json(p7, "/team/tsd/times", {"times": [{"line": 2, "at": 35000}]}).get_json()["saved"] == [2]
