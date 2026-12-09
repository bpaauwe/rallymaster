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
    bob.post(f"/routes/{rid}/checkpoints", {"version": vid, "lat_4": "38.95", "lon_4": "-121.02"})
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
