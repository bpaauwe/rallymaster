"""Course marker rallies, step 3: markers found from the track (with direction), their awards, and
what the team's phone shows (markers_play.py, /team/markers)."""
import json

import pytest

import checkins_auto
from conftest import set_stage
from test_auto_checkins import checked, rows, send, track
from test_event_stages import add_team, join
from test_markers import preview_markers  # noqa: F401
from test_route_management import make_route, row

# M1 (east only) sits on the test road's stop point; M2 (any direction, off course) 600 m east; M3 a
# message-only marker 1.2 km east.
MARKERS = """[ROUTE]
0.00 | Start at the grange hall
12.80 | Finish at Bear River park
[STOPS]
M1 | marker | 38.9,-121.0 | dir=90 | CM 1 | Keep going east
M2 | marker | 38.9,-120.993075 | pts=-3 | CM 2
M3 | marker | 38.9,-120.98615 | pts=0 | CM 3 | Count the bridges
"""


@pytest.fixture()
def mrun(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Gold Country Markers", MARKERS, kind="markers")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Marker Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    checkins_auto.forget()
    return bob, eid, phone


def awards(app):
    return {r["stop_key"]: r["points"] for r in rows(app, "SELECT * FROM awards")}


def test_heading():
    a, b = {"lat": 38.9, "lon": -121.0}, {"lat": 38.9, "lon": -120.999}
    assert round(checkins_auto.bearing(a, b)) == 90
    assert checkins_auto.heading_ok(a, b, 90) and checkins_auto.heading_ok(a, b, 140)
    assert not checkins_auto.heading_ok(a, b, 160) and not checkins_auto.heading_ok(b, a, 90)
    assert checkins_auto.heading_ok(a, b, None) and checkins_auto.heading_ok(b, a, None)
    assert not checkins_auto.heading_ok(a, {"lat": 38.9, "lon": -121.00001}, 90)        # under 5 m: no heading to judge


def test_driving_east_finds_all_three(app, mrun):
    bob, eid, phone = mrun
    code, j = send(phone, track(-300, 30))      # 300 m west to ~3 km east
    assert code == 200
    assert set(checked(app)) == {"M1", "M2", "M3"}
    assert awards(app) == {"M1": 5, "M2": -3, "M3": 0}
    got = [d for d in j["dealt"] if d["kind"] == "marker"]
    assert {d["title"] for d in got} == {"CM 1", "CM 2", "CM 3"}
    assert all(d["points"] is None for d in got)                  # points come with the results
    send(phone, track(-300, 30, t0=int(__import__("time").time() * 1000) - 1_800_000))   # a second pass
    assert len(rows(app, "SELECT * FROM awards")) == 3                # each counts once


def test_driving_west_misses_the_east_only_marker(app, mrun):
    bob, eid, phone = mrun
    send(phone, track(1500, 30, heading=-1))
    assert awards(app) == {"M2": -3, "M3": 0}


def test_the_phone_shows_markers_and_points_only_when_asked(app, mrun):
    bob, eid, phone = mrun
    send(phone, track(-300, 30))
    page = phone.c.get("/team/").get_data(as_text=True)
    assert "Markers found · 3" in page and "Keep going east" in page and "Count the bridges" in page
    assert 'class="neg"' not in page and 'class="handname"' not in page
    j = phone.c.get("/team/markers").get_json()
    assert j["n"] == 3 and j["total"] is None and j["found"][0]["title"] == "CM 3"        # newest first
    r = bob.post(f"/events/{eid}/marker-rules", {"show": "found", "ties": "share"})
    assert r.status_code == 302
    import db
    with app.app_context():
        s = json.loads(db.one("SELECT settings_json FROM events WHERE id = ?", eid)["settings_json"])
    assert s["markers"] == {"show": "found", "ties": "share"}
    j = phone.c.get("/team/markers").get_json()
    assert j["total"] == 2 and {f["title"]: f["points"] for f in j["found"]} == {"CM 1": 5, "CM 2": -3, "CM 3": 0}
    page = phone.c.get("/team/").get_data(as_text=True)
    assert '<div class="handname">2 points</div>' in page and "+5" in page and '<b class="neg">-3</b>' in page


def test_rules_on_the_event_page(app, mrun):
    bob, eid, phone = mrun
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "Marker rules" in page and "1 on course · 1 off course" in page
    assert bob.post(f"/events/{eid}/marker-rules", {"show": "bogus"}).status_code == 302
    import markers_play
    with app.app_context():
        import db
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        assert markers_play.rules(e) == markers_play.DEFAULTS


def test_the_phone_is_told_to_track(app, mrun):
    bob, eid, phone = mrun
    page = phone.c.get("/team/").get_data(as_text=True)
    assert "marker-found.js" in page and 'data-found-url="/team/markers"' in page
    assert "Drive the route with this page open" in page
