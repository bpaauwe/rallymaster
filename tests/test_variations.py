"""Derived courses (phase 4 step 4): Copy Course credits the original, public variations are grouped
under their original in Explore, and an event's own copy can Change the roads into a course of its own."""
import io

from test_photo_rally import BODY, PNG, capture
from test_route_management import make_route, row

DRIVE = """[ROUTE]
0.00 | Start at the Grange hall | | 38.9312,-121.0587
0.45 | Right onto Main St
2.10 | Left onto Oak Rd
4.25 | Left on Carson Rd
"""


def premium(app, email):
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = ?", email)


def copy_of(cl, app, rid):
    cl.post(f"/routes/{rid}/copy")
    return row(app, "SELECT MAX(id) AS id FROM routes WHERE copied_from_id = ? AND event_id IS NULL", rid)["id"]


def test_a_copy_is_based_on_its_original(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Loop", DRIVE, kind="drive", visibility="public")
    ann = client().signup("Ann", "ann@example.com")
    vid = copy_of(ann, app, rid)
    page = ann.get(f"/routes/{vid}").get_data(as_text=True)
    assert f'Based on</dt><dd style="margin:0"><a href="/routes/{rid}">Gold Country Loop</a> by Bob' in page
    page = bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert 'id="variations"' not in page                      # Ann's private copy isn't Bob's to see
    assert 'id="variations"' in ann.get(f"/routes/{rid}").get_data(as_text=True)   # but she sees her own


def test_public_variations_are_grouped_under_the_original(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Loop", DRIVE, kind="drive", visibility="public")
    ann = client().signup("Ann", "ann@example.com")
    vid = copy_of(ann, app, rid)
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public', name = 'Gold Country Loop, lunch in Volcano' WHERE id = ?", vid)
    page = client().get("/?sort=name").get_data(as_text=True)
    assert f'href="/routes/{rid}#variations"' in page and "+1 variation<" in page
    assert "lunch in Volcano" not in page                                   # grouped under the original
    page = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert 'id="variations"' in page and "lunch in Volcano" in page
    assert "lunch in Volcano" in client().get("/?q=Volcano").get_data(as_text=True)   # found on its own by search
    assert "lunch in Volcano" in ann.get("/?scope=mine").get_data(as_text=True)       # and in her own
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'private' WHERE id = ?", rid)
    assert "lunch in Volcano" in client().get("/?sort=name").get_data(as_text=True)   # original private: on its own


def test_change_the_roads_for_an_event(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", BODY, kind="photo", visibility="public")
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    ann.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Ann's Photo Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    ann.post(f"/events/{eid}/route/own-copy")
    copy = row(app, "SELECT r.* FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)
    assert copy["event_id"] == eid
    assert "Change the roads</button>" in ann.get(f"/events/{eid}").get_data(as_text=True)
    r = ann.post(f"/events/{eid}/route/change-roads")
    assert r.status_code == 302
    new = row(app, "SELECT r.*, v.id AS vid FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                   "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)
    assert new["event_id"] is None and new["copied_from_id"] == rid and new["visibility"] == "private"
    assert new["name"] == "Foothills Photo Rally (Ann's Photo Day)" and r.headers["Location"].endswith(f"/routes/{new['id']}/edit")
    assert row(app, "SELECT COUNT(*) n FROM routes WHERE id = ?", copy["id"])["n"] == 0        # the copy is gone
    import db
    with app.app_context():
        assert len(db.all("SELECT * FROM route_stops WHERE route_version_id = ?", new["vid"])) == 3   # stops kept
    # now the roads change freely: it's her own private course, used directly
    import routeinfo
    body = routeinfo.body(row(app, "SELECT text FROM route_versions WHERE id = ?", new["vid"])["text"])
    r = ann.post(f"/routes/{new['id']}/save", {"title": new["name"], "data": body.replace("4.25", "4.40"), "action": "save"})
    assert r.status_code == 302
    latest = row(app, "SELECT text FROM route_versions WHERE route_id = ? ORDER BY number DESC", new["id"])["text"]
    assert "4.40" in latest
    page = ann.get(f"/routes/{rid}").get_data(as_text=True)
    assert "Foothills Photo Rally (Ann&#39;s Photo Day)" in page                              # her variation, to her
