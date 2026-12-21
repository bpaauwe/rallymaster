"""Run this event again (phase 4 step 3): its organizers copy it; others start an event of their own from
it once it has closed, only when its organizer allows it."""
import io
import json

import pytest

from conftest import set_stage
from test_photo_rally import BODY, PNG, capture
from test_route_management import make_route, row


def premium(app, email):
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = ?", email)


def event_route(app, eid):
    return row(app, "SELECT r.*, v.id AS vid FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)


@pytest.fixture()
def run(app, client):
    """Bob's own private photo rally, run as a public event with a team, and closed."""
    bob = client().signup("Bob", "bob@example.com")
    premium(app, "bob@example.com")
    rid = make_route(bob, "Barns", BODY, kind="photo")
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    bob.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Foothills Photo Rally",
                             "event_date": "2025-10-18"})
    eid = row(app, "SELECT id FROM events")["id"]
    import db
    with app.app_context():
        s = {"photo": {"cap_ft": 900, "missed_ft": 1500}}
        db.run("UPDATE events SET settings_json = ? WHERE id = ?", json.dumps(s), eid)
        db.run("UPDATE event_documents SET cover_text = 'Rallymaster: Bob, 555-0100' WHERE event_id = ? "
               "AND kind = 'cover'", eid)
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Road Runners", "car_no": "7"})
    bob.post(f"/events/{eid}/audience", {"visibility": "public", "announcement": "Barns and more"})
    set_stage(bob, eid, "closed")
    return bob, rid, eid


def test_others_need_the_organizers_leave(app, client, run):
    bob, rid, eid = run
    ann = client().signup("Ann", "ann@example.com")
    assert "Run this event again" not in ann.get(f"/events/{eid}").get_data(as_text=True)
    assert ann.get(f"/events/{eid}/rerun").status_code == 404
    bob.post(f"/events/{eid}/audience", {"visibility": "public", "allow_rerun": "1"})
    assert row(app, "SELECT allow_rerun FROM events WHERE id = ?", eid)["allow_rerun"] == 1
    page = ann.get(f"/events/{eid}").get_data(as_text=True)
    assert f'href="/events/{eid}/rerun">Run this event again</a>' in page
    assert "Sign in</a> to run this event again" in client().get(f"/events/{eid}").get_data(as_text=True)
    set_stage(bob, eid, "active")
    assert ann.get(f"/events/{eid}/rerun").status_code == 404                       # only once it has closed
    set_stage(bob, eid, "closed")
    bob.post(f"/events/{eid}/audience", {"visibility": "private", "allow_rerun": "1"})
    assert row(app, "SELECT allow_rerun FROM events WHERE id = ?", eid)["allow_rerun"] == 0   # not for a private one


def test_running_someone_elses_event_again(app, client, run):
    bob, rid, eid = run
    bob.post(f"/events/{eid}/audience", {"visibility": "public", "allow_rerun": "1"})
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    assert "Foothills Photo Rally" in ann.get(f"/events/{eid}/rerun").get_data(as_text=True)
    r = ann.post(f"/events/{eid}/rerun", {"club_id": "personal", "title": "Ann's Barn Day", "event_date": "2027-05-01",
                                          "run_on": "phones"})
    assert r.status_code == 302
    new = row(app, "SELECT * FROM events WHERE title = \"Ann's Barn Day\"")
    assert new["based_on_event_id"] == eid and new["paper"] == 0 and new["visibility"] in (None, "private")
    assert json.loads(new["settings_json"])["photo"]["cap_ft"] == 900                  # its settings
    copy = event_route(app, new["id"])
    assert copy["event_id"] == new["id"] and copy["copied_from_id"] == rid and copy["owner_user_id"] != row(
        app, "SELECT id FROM users WHERE email = 'bob@example.com'")["id"]
    import db
    with app.app_context():
        spots = db.all("SELECT * FROM route_stops WHERE route_version_id = ?", copy["vid"])
        cover = db.one("SELECT * FROM event_documents WHERE event_id = ? AND kind = 'cover'", new["id"])
    assert len(spots) == 3                                                             # its stops, answers and all
    p2 = next(sp for sp in spots if sp["stop_key"] == "P2")
    assert round(p2["lat"], 2) == 38.75 and p2["photo"]                                # with the captured position
    assert cover["cover_text"] == ""                                                   # running details stay
    assert row(app, "SELECT COUNT(*) n FROM teams WHERE event_id = ?", new["id"])["n"] == 0
    assert row(app, "SELECT COUNT(*) n FROM event_organizers WHERE event_id = ?", new["id"])["n"] == 1
    page = ann.get(f"/events/{new['id']}").get_data(as_text=True)
    assert f'based on <a href="/events/{eid}">Foothills Photo Rally</a>, Oct 2025' in page


def test_on_free_a_rerun_is_on_paper(app, client, run):
    bob, rid, eid = run
    bob.post(f"/events/{eid}/audience", {"visibility": "public", "allow_rerun": "1"})
    amy = client().signup("Amy", "amy@example.com", plan="free")
    amy.post(f"/events/{eid}/rerun", {"club_id": "personal", "title": "Amy's", "run_on": "phones", "car_count": "9"})
    new = row(app, "SELECT * FROM events WHERE title = \"Amy's\"")
    assert new["paper"] == 1 and new["car_count"] == 9


def test_organizers_run_it_again_with_everything(app, client, run):
    bob, rid, eid = run
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "Run this event again</button>" in page and "Let others run this event again" in page
    bob.post(f"/events/{eid}/copy")
    new = row(app, "SELECT * FROM events WHERE id != ?", eid)
    assert new["based_on_event_id"] == eid and new["status"] == "draft"
    assert row(app, "SELECT cover_text FROM event_documents WHERE event_id = ? AND kind = 'cover'",
               new["id"])["cover_text"].startswith("Rallymaster")                      # its organizers keep it all
    assert bob.get(f"/events/{eid}/rerun").status_code == 302                          # organizers copy instead
