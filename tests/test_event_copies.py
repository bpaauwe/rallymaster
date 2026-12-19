"""An event's own copy of its route (eventroute.py; docs/design/courses-and-events.md, phase 1)."""
import io

import pytest

from test_photo_rally import BODY, PNG, capture
from test_route_management import make_route, row


def premium(app, email):
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = ?", email)


def event_route(app, eid):
    return row(app, "SELECT r.*, v.id AS vid, v.number FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)


@pytest.fixture()
def published(app, client):
    """Bob's public photo rally with a placed photo spot; Ann (Premium) makes an event on it."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", BODY, kind="photo", visibility="public")
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    assert f"/events/new?route={rid}" in ann.get(f"/routes/{rid}").get_data(as_text=True)    # Create an event
    assert "Foothills Photo Rally" in ann.get(f"/events/new?route={rid}").get_data(as_text=True)
    r = ann.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Ann's Photo Day",
                                 "event_date": "2030-12-06"})
    assert r.status_code == 302
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, ann, rid, eid


def test_an_event_uses_a_published_route_as_it_is(app, client, published):
    bob, ann, rid, eid = published
    er = event_route(app, eid)
    assert er["id"] == rid and er["event_id"] is None                   # no copy yet
    page = ann.get(f"/events/{eid}").get_data(as_text=True)
    assert "as it was published" in page and "Make this event's own copy" in page
    assert f"/routes/{rid}/edit" not in page                            # nothing to edit until it has its copy
    # someone else's event doesn't hide Bob's public route
    cy = client().signup("Cy", "cy@example.com")
    assert cy.get(f"/routes/{rid}").status_code == 200
    assert row(app, "SELECT COUNT(*) AS n FROM routes")["n"] == 1


def test_making_the_event_its_own_copy(app, client, published):
    bob, ann, rid, eid = published
    ann.post(f"/events/{eid}/route/own-copy")
    er = event_route(app, eid)
    assert er["id"] != rid and er["event_id"] == eid and er["copied_from_id"] == rid and er["visibility"] == "private"
    # the stops and their positions came along
    spot = row(app, "SELECT lat, lon FROM route_stops WHERE route_version_id = ? AND stop_key = 'P2'", er["vid"])
    assert (spot["lat"], spot["lon"]) == (38.75, -120.80)
    # Ann edits the copy, not Bob's route
    assert ann.get(f"/routes/{er['id']}/edit").status_code == 200
    assert ann.get(f"/routes/{rid}/edit").status_code in (302, 403, 404)
    # the copy's instructions are the source's course: changing them is refused, with the way to go
    r = ann.post(f"/routes/{er['id']}/save", {"title": "Foothills Photo Rally", "data": BODY.replace("Main St", "Elm St"),
                                              "action": "new_version", "visibility": "public"})
    assert r.status_code == 400 and "only what the event lays on them can change here" in r.get_data(as_text=True)
    assert "Elm St" not in row(app, "SELECT text FROM route_versions WHERE id = (SELECT current_version_id FROM routes "
                                    "WHERE id = ?)", er["id"])["text"]
    r = ann.get(f"/routes/{er['id']}/measure")
    assert r.status_code == 302                                          # measuring is the source's course
    assert row(app, "SELECT visibility FROM routes WHERE id = ?", er["id"])["visibility"] == "private"  # never published
    page = ann.get(f"/events/{eid}").get_data(as_text=True)
    assert "its own copy" in page and f"/routes/{er['id']}/edit" in page
    # never listed or shared; others can't open it
    dash = ann.get("/dashboard").get_data(as_text=True)
    assert 'id="my-routes"' in dash and f"/routes/{er['id']}" not in dash.split('id="my-routes"')[1]
    cy = client().signup("Cy", "cy@example.com")
    assert cy.get(f"/routes/{er['id']}").status_code in (403, 404)
    assert bob.get(f"/routes/{er['id']}").status_code in (403, 404)
    import perms
    with app.app_context():
        import db
        sql, args = perms.visible_sql(db.one("SELECT * FROM users WHERE email = 'ann@example.com'"))
        ids = [r["id"] for r in db.all(f"SELECT r.id FROM routes r WHERE {sql}", *args)]
    assert er["id"] not in ids and rid in ids


def test_the_source_s_newer_version(app, client, published):
    bob, ann, rid, eid = published
    ann.post(f"/events/{eid}/route/own-copy")
    copy = event_route(app, eid)
    # Ann moves P2 for her event
    capture(ann, copy["id"], "P2", 38.70, -120.70)
    ann.post(f"/routes/{copy['id']}/photo-spots/save", {"action": "save"})
    # Bob fixes his route
    bob.post(f"/routes/{rid}/save", {"title": "Foothills Photo Rally", "data": BODY.replace("Carson Rd", "Carson Road"),
                                     "action": "new_version", "note": "Road name", "visibility": "public"})
    n = row(app, "SELECT number FROM route_versions WHERE id = (SELECT current_version_id FROM routes WHERE id = ?)", rid)["number"]
    page = ann.get(f"/events/{eid}").get_data(as_text=True)
    assert f"has changed its course (version {n})" in page and "Use the new course" in page
    ann.post(f"/events/{eid}/route/source-update")
    now = event_route(app, eid)
    assert now["id"] == copy["id"] and "Carson Road" in row(app, "SELECT text FROM route_versions WHERE id = ?", now["vid"])["text"]
    spot = row(app, "SELECT lat, lon FROM route_stops WHERE route_version_id = ? AND stop_key = 'P2'", now["vid"])
    assert (spot["lat"], spot["lon"]) == (38.70, -120.70)                # the event's own position kept
    assert "has changed its course" not in ann.get(f"/events/{eid}").get_data(as_text=True)


def test_a_private_route_is_used_directly(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    premium(app, "bob@example.com")
    rid = make_route(bob, "Secret Rally", BODY, kind="photo")
    bob.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Secret Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "as it was published" not in page and f"/routes/{rid}/edit" in page
    # published later: from then on, a change for the event needs its copy
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "as it was published" in page and f"/routes/{rid}/edit" not in page


def test_copying_changing_and_deleting_events(app, client, published):
    bob, ann, rid, eid = published
    ann.post(f"/events/{eid}/route/own-copy")
    copy = event_route(app, eid)
    # Copy to a new event: the new one gets its own copy, still from Bob's route
    ann.post(f"/events/{eid}/copy")
    new = row(app, "SELECT id FROM events WHERE id != ?", eid)["id"]
    nc = event_route(app, new)
    assert nc["event_id"] == new and nc["id"] != copy["id"] and nc["copied_from_id"] == rid
    # switching an event to another route drops its copy
    ann.post(f"/events/{new}/route", {"route_id": rid, "action": "change"})
    assert event_route(app, new)["id"] == rid and row(app, "SELECT 1 AS x FROM routes WHERE id = ?", nc["id"]) is None
    # deleting an event deletes its copy
    ann.post(f"/events/{eid}/delete")
    assert row(app, "SELECT 1 AS x FROM routes WHERE id = ?", copy["id"]) is None
    assert row(app, "SELECT 1 AS x FROM routes WHERE id = ?", rid) is not None


def test_own_event_still_holds_back_its_club_route(app, client, make_club):
    """Bob's own event on his club route still hides it from club members until it closes."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Club Rally", BODY, kind="photo")
    make_club("Example SCC", "bob@example.com")
    import db
    with app.app_context():
        db.run("UPDATE routes SET owner_club_id = 1, visibility = 'club' WHERE id = ?", rid)
    sue = client().signup("Sue", "sue@example.com")
    with app.app_context():
        db.run("INSERT INTO club_members (club_id, user_id, role, status, joined_at) VALUES (1, "
               "(SELECT id FROM users WHERE email = 'sue@example.com'), 'member', 'active', ?)", db.now())
    assert sue.get(f"/routes/{rid}").status_code == 200
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Club Day", "event_date": "2030-12-06"})
    assert sue.get(f"/routes/{rid}").status_code in (403, 404)


def test_an_event_copy_shares_the_source_course(app, client, published):
    """The copy's lines have the source's ids: the event's layer can lie on the source's course."""
    bob, ann, rid, eid = published
    src = row(app, "SELECT v.* FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    ann.post(f"/events/{eid}/route/own-copy")
    copy = event_route(app, eid)
    cv = row(app, "SELECT * FROM route_versions WHERE id = ?", copy["vid"])
    assert cv["course_revision_id"] == src["course_revision_id"]


def test_a_tsd_event_keeps_its_layer_when_the_course_changes(app, client):
    """Bob re-measures his public TSD rally; Ann's event, with its own speeds and checkpoint, takes the
    new mileages and keeps its own speeds and checkpoint."""
    import examples
    text = examples.EXAMPLES["sample"]["text"]
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Sample TSD", text, kind="tsd", visibility="public")
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    ann.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Ann's TSD", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    ann.post(f"/events/{eid}/route/own-copy")
    copy = event_route(app, eid)
    mine = text.replace("7.80 | Left at Y | 25 | NEXTMIN", "7.80 | Left at Y | 28 | NEXTMIN") \
               .replace("22.00 | Checkpoint 2 | | | | CP 2 - hidden", "21.50 | Checkpoint 2 | | | | CP 2 - hidden")
    ann.post(f"/routes/{copy['id']}/save", {"title": "Sample TSD", "data": mine, "action": "new_version"})
    # Bob re-measures two lines and changes a speed of his own
    bobs = text.replace("7.80 | Left at Y", "7.85 | Left at Y").replace("18.50 | Right at stop sign", "18.40 | Right at stop sign") \
               .replace("3.45 | Right at T onto County Rd 5 | 35", "3.45 | Right at T onto County Rd 5 | 40")
    bob.post(f"/routes/{rid}/save", {"title": "Sample TSD", "data": bobs, "action": "new_version", "visibility": "public"})
    ann.post(f"/events/{eid}/route/source-update")
    now = row(app, "SELECT text FROM route_versions WHERE id = ?", event_route(app, eid)["vid"])["text"]
    assert "7.85 | Left at Y | 28 | NEXTMIN" in now                 # Bob's mileage, Ann's speed
    assert "18.40 | Right at stop sign" in now                       # Bob's mileage
    assert "21.50 | Checkpoint 2 | | | | CP 2 - hidden" in now        # Ann's checkpoint
    assert "County Rd 5 | 35" in now                                 # Bob's own speed change isn't Ann's


def test_a_change_to_the_source_s_own_layer_is_not_offered(app, client):
    import examples
    text = examples.EXAMPLES["sample"]["text"]
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Sample TSD", text, kind="tsd", visibility="public")
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    ann.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Ann's TSD", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    ann.post(f"/events/{eid}/route/own-copy")
    bob.post(f"/routes/{rid}/save", {"title": "Sample TSD", "data": text.replace("| 35", "| 40"),
                                     "action": "new_version", "visibility": "public"})
    assert "has changed its course" not in ann.get(f"/events/{eid}").get_data(as_text=True)
