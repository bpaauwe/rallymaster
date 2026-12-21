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
# message-only marker 1.2 km east; M4 (+2) far from the road, awarded by hand.
MARKERS = """[ROUTE]
0.00 | Start at the grange hall
12.80 | Finish at Bear River park
[STOPS]
M1 | marker | 38.9,-121.0 | dir=90 | CM 1 | Keep going east
M2 | marker | 38.9,-120.993075 | pts=-3 | CM 2
M3 | marker | 38.9,-120.98615 | pts=0 | CM 3 | Count the bridges
M4 | marker | 38.95,-121.05 | pts=2 | CM 4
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
    assert "Marker rules" in page and "2 on course · 1 off course" in page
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
    assert "Drive the course with this page open" in page


# ---------------------------------------------------------------- step 4: by hand, results, warnings

def team_id(app):
    return row(app, "SELECT id FROM teams")["id"]


def test_award_by_hand_and_remove(app, mrun):
    bob, eid, phone = mrun
    send(phone, track(-300, 30))                      # M1 +5, M2 -3, M3 0
    tid = team_id(app)
    url = f"/events/{eid}/markers/team/{tid}"
    page = bob.get(url).get_data(as_text=True)
    assert "3 of 4 markers found" in page and "passed it" in page
    assert bob.post(url, {"action": "remove", "key": "M2"}).status_code == 302      # no reason: refused
    assert "M2" in awards(app)
    bob.post(url, {"action": "remove", "key": "M2", "reason": "parked by it at lunch"})
    assert awards(app) == {"M1": 5, "M3": 0}
    send(phone, track(-300, 30, t0=int(__import__("time").time() * 1000) - 1_800_000))
    assert "M2" not in awards(app)                    # not found again
    page = bob.get(url).get_data(as_text=True)
    assert "parked by it at lunch" in page
    bob.post(url, {"stop": ["M2"], "reason": "the pre-run says it's fine"})
    assert awards(app)["M2"] == -3
    page = bob.get(url).get_data(as_text=True)
    assert "by hand (Bob)" in page and "the pre-run says it" in page
    bob.post(url, {"action": "remove", "key": "M2", "reason": "changed my mind"})       # a hand award taken back
    assert "M2" not in awards(app)
    assert not rows(app, "SELECT * FROM checkins WHERE source = 'staff'")


def test_results_ties_and_the_trap_report(app, mrun, client):
    bob, eid, phone = mrun
    add_team(bob, eid, "Dust Devils", 5)
    add_team(bob, eid, "Map Readers", 7)
    join(app, client, "Dust Devils")
    send(phone, track(-300, 30))                      # car 12: 5 - 3 + 0 = 2, one off course
    ids = {r["car_no"]: r["id"] for r in rows(app, "SELECT id, car_no FROM teams")}
    bob.post(f"/events/{eid}/markers/team/{ids[5]}", {"stop": ["M3"], "reason": "test"})            # car 5: 0
    bob.post(f"/events/{eid}/markers/team/{ids[7]}", {"stop": ["M1", "M2", "M3"], "reason": "test"})  # car 7: 2, one off
    import markers_play
    with app.app_context():
        import db
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        d = markers_play.standings(e)
        assert [(r["team"]["car_no"], r["place_label"], r["total"]) for r in d["rows"]] == [(7, "1=", 2), (12, "1=", 2), (5, "3rd", 0)]
        rep = markers_play.trap_report(e, d)
        assert rep["traps"][0]["name"] == "CM 2" and {r["team"]["car_no"] for r, _ in rep["traps"][0]["teams"]} == {7, 12}
        assert [r["team"]["car_no"] for r in rep["missed"][0]["teams"]] == [5]     # car 7 has M1 by hand; 12 passed it
        assert {r["team"]["car_no"] for r in rep["missed"][1]["teams"]} == {5, 7, 12}   # M4: no one
    page = bob.get(f"/events/{eid}/results").get_data(as_text=True)
    assert "Trap report" in page and "Caught no one" not in page and "missed by 1" in page
    assert "Every team found" not in page and "Found by every team" not in page
    assert f"/events/{eid}/markers/team/{ids[5]}?from=results" in page
    back = bob.get(f"/events/{eid}/markers/team/{ids[5]}?from=results").get_data(as_text=True)
    assert f'href="/events/{eid}/results">&larr; Back to the results' in back
    r = bob.post(f"/events/{eid}/markers/team/{ids[5]}?from=results", {"stop": ["M4"], "reason": "test"})
    assert r.headers["Location"].endswith("?from=results")
    bob.post(f"/events/{eid}/markers/team/{ids[5]}?from=results", {"action": "remove", "key": "M4", "reason": "test"})
    assert "Back to the live board" in bob.get(f"/events/{eid}/markers/team/{ids[5]}").get_data(as_text=True)
    csv = bob.get(f"/events/{eid}/results.csv").get_data(as_text=True)
    assert "Place,Car,Team,Total,On course,Off course,Message only,M1 CM 1" in csv
    # a team with fewer off-course markers wins a tie on points
    bob.post(f"/events/{eid}/markers/team/{ids[5]}", {"stop": ["M1"], "reason": "test"})
    bob.post(f"/events/{eid}/markers/team/{ids[5]}", {"action": "remove", "key": "M3", "reason": "test"})
    with app.app_context():
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        d = markers_play.standings(e)
        assert [(r["team"]["car_no"], r["place_label"], r["total"]) for r in d["rows"]][0] == (5, "1st", 5)
    bob.post(f"/events/{eid}/markers/team/{ids[5]}", {"action": "remove", "key": "M1", "reason": "test"})
    bob.post(f"/events/{eid}/markers/team/{ids[5]}", {"stop": ["M4"], "reason": "test"})        # car 5: 2, none off
    with app.app_context():
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        d = markers_play.standings(e)
        assert [(r["team"]["car_no"], r["place_label"], r["broken"]) for r in d["rows"]] == \
            [(5, "1st", True), (7, "2=", True), (12, "2=", True)]
    bob.post(f"/events/{eid}/marker-rules", {"show": "results", "ties": "share"})
    with app.app_context():
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        assert [r["place_label"] for r in markers_play.standings(e)["rows"]] == ["1=", "1=", "1="]


def test_the_board_lists_marker_teams(app, mrun):
    bob, eid, phone = mrun
    send(phone, track(-300, 30))
    j = bob.get(f"/events/{eid}/board.json").get_json()
    t = j["teams"][0]
    assert j["kind"] == "markers" and t["total"] == 2 and t["n_on"] == 1 and t["n_off"] == 1
    assert [m["kind"] for m in t["found"]] == ["on", "off", "msg"] and t["award_url"]
    assert j["counts"]["reached"] == 3 and j["counts"]["off"] == 1
    assert {s["key"]: s["points"] for s in j["stops"]} == {"M1": 5, "M2": -3, "M3": 0, "M4": 2}


def test_team_results_after_closing(app, mrun):
    bob, eid, phone = mrun
    send(phone, track(-300, 30))
    set_stage(bob, eid, "closed")
    page = phone.c.get("/team/results").get_data(as_text=True)
    assert "1st place · +2 points" in page and "Count the bridges" in page


def test_overlap_warnings():
    import markers_play as mp
    a = {"key": "M1", "name": "CM 1", "lat": 38.9, "lon": -121.0, "radius_m": 36.6, "direction": None}
    b = dict(a, key="M2", name="CM 2", lon=-121.0001)                       # 9 m away
    assert len(mp.overlaps([a, b])) == 1
    assert len(mp.overlaps([dict(a, direction=90), dict(b, direction=270)])) == 0     # opposite ways
    assert len(mp.overlaps([dict(a, direction=90), dict(b, direction=220)])) == 0     # 130 apart
    assert len(mp.overlaps([dict(a, direction=90), dict(b, direction=180)])) == 1     # 90 apart: east-southeast fits both
    assert len(mp.overlaps([dict(a, direction=90), b])) == 1                          # one has no direction
    assert len(mp.overlaps([a, dict(b, lon=-120.999)])) == 0                          # 87 m apart
    assert "CM 1 and CM 2 can both be found on one pass" in mp.overlap_text(a, b)


def test_warnings_in_the_editor_and_on_the_event(app, mrun):
    bob, eid, phone = mrun
    rid = row(app, "SELECT route_id FROM route_versions")["route_id"]
    assert "can both be found" not in bob.get(f"/routes/{rid}/markers").get_data(as_text=True)
    r = bob.post(f"/routes/{rid}/markers/M2", {"title": "CM 2", "details": "", "kind": "off", "points": "-3", "branch": "",
                                               "radius_ft": "120", "dir_mode": "any", "lat": "38.9", "lon": "-121.0001"})
    assert r.status_code == 302
    page = bob.get(f"/routes/{rid}/markers").get_data(as_text=True)
    assert "CM 1 and CM 2 can both be found on one pass" in page
    assert bob.get(f"/routes/{rid}/markers/M2").get_data(as_text=True).count("CM 1 and CM 2 can both be found") == 2   # list and form
    assert bob.get(f"/routes/{rid}/markers/M3").get_data(as_text=True).count("can both be found") == 1          # the list only


def test_a_trap_the_pre_run_found(app, mrun):
    bob, eid, phone = mrun
    set_stage(bob, eid, "open")
    tid = team_id(app)
    bob.post(f"/events/{eid}/teams", {"action": "prerun", "team_id": tid, "prerun_set": "1", "prerun": "1"})
    send(phone, track(-300, 30))
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "The pre-run found CM 2, an off-course marker" in page and "1 warning" in page
    rid = row(app, "SELECT route_id FROM route_versions")["route_id"]
    assert "The pre-run found CM 2" in bob.get(f"/routes/{rid}/markers").get_data(as_text=True)
