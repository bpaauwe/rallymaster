"""Run this course (phase 4 step 2): a new event on a course, As published, or with Just the roads as
a type of the member's choosing (the event's own copy, with nothing laid on it)."""
import io

from conftest import set_stage  # noqa: F401
from test_convert import TSD
from test_photo_rally import BODY as PHOTO, PNG, capture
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


def event_route(app, eid):
    return row(app, "SELECT r.*, v.id AS vid, v.text FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)


def stops_of(app, vid):
    import db
    with app.app_context():
        return db.all("SELECT * FROM route_stops WHERE route_version_id = ?", vid)


def test_a_course_with_a_layer_offers_both(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Loop", TSD, kind="tsd", visibility="public")
    ann = client().signup("Ann", "ann@example.com", plan="free")
    page = ann.get(f"/routes/{rid}/run").get_data(as_text=True)
    assert "As published" in page and "Just the roads" in page
    assert '<option value="photo"' in page and '<option value="markers"' not in page      # Free: the paper types
    # as published: the event uses the course as it is (no copy)
    ann.post(f"/routes/{rid}/run", {"start": "published", "club_id": "personal", "title": "Published"})
    e = row(app, "SELECT * FROM events WHERE title = 'Published'")
    assert event_route(app, e["id"])["id"] == rid and e["paper"] == 1


def test_just_the_roads_as_a_tsd_rally(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Loop", TSD, kind="tsd", visibility="public")
    ann = client().signup("Ann", "ann@example.com", plan="free")
    r = ann.post(f"/routes/{rid}/run", {"start": "roads", "kind": "tsd", "club_id": "personal", "title": "Roads"})
    assert r.status_code == 302
    e = row(app, "SELECT * FROM events")
    copy = event_route(app, e["id"])
    assert copy["event_id"] == e["id"] and copy["copied_from_id"] == rid and copy["kind"] == "tsd"
    assert "OUTPOINT" not in copy["text"] and "CP" not in copy["text"].split("[RALLY]")[1].upper().split("|")[4:5]
    assert "[ODOMETER CHECK]" in copy["text"] and "[RALLY]" in copy["text"]
    import course
    with app.app_context():
        c, uids, layer = course.stored(copy["vid"])
        assert not any(any(v["rest"]) or v["out"] for v in layer["lines"].values())        # nothing laid on yet
        src = course.stored(row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)["current_version_id"])
        assert uids == src[1]                                                               # the course's own lines


def test_just_the_roads_as_another_type(app, client):
    bob = client().signup("Bob", "bob@example.com")
    premium(app, "bob@example.com")
    rid = make_route(bob, "Barns", PHOTO, kind="photo", visibility="public")
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    ann.post(f"/routes/{rid}/run", {"start": "roads", "kind": "hunt", "club_id": "personal", "run_on": "phones"})
    e = row(app, "SELECT * FROM events")
    copy = event_route(app, e["id"])
    assert copy["kind"] == "hunt" and copy["event_id"] == e["id"] and e["paper"] == 0
    assert "Type: Q&A rally" in copy["text"] and "Carson Rd" in copy["text"]
    assert stops_of(app, copy["vid"]) == []                                  # the photo spots stay with the course
    import db
    with app.app_context():
        kinds = {d["kind"] for d in db.all("SELECT kind FROM event_documents WHERE event_id = ?", e["id"])}
    assert "questions" in kinds and "photos" not in kinds                    # the print list is the event's type's


def test_a_newer_course_reaches_a_roads_copy_of_another_type(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    bob.post(f"/routes/{rid}/run", {"start": "roads", "kind": "tsd", "club_id": "personal"})
    e = row(app, "SELECT * FROM events")
    copy = event_route(app, e["id"])
    assert copy["kind"] == "tsd"
    # the event lays a speed on its first line
    import routeinfo
    body = routeinfo.body(copy["text"]).replace("0.45 | Right onto Main St", "0.45 | Right onto Main St | 30", 1)
    r = bob.post(f"/routes/{copy['id']}/save", {"title": "Fall Colors", "data": body, "action": "save"})
    bob.post(f"/events/{e['id']}/route", {"action": "latest"})            # the event takes its new version
    assert r.status_code == 302 and "| 30" in event_route(app, e["id"])["text"]
    # the course is re-measured
    bob.post(f"/routes/{rid}/save", {"title": "Fall Colors", "data": DRIVE.replace("4.25", "4.31"), "action": "new_version"})
    page = bob.get(f"/events/{e['id']}").get_data(as_text=True)
    assert "Use the new course" in page
    bob.post(f"/events/{e['id']}/route/source-update")
    newer = event_route(app, e["id"])["text"]
    assert "4.31" in newer and "Main St | 30" in newer and "Type: TSD rally" in newer


def test_a_course_without_a_layer_is_used_directly(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    page = bob.get(f"/routes/{rid}/run").get_data(as_text=True)
    assert "As published" not in page
    bob.post(f"/routes/{rid}/run", {"start": "roads", "kind": "drive", "club_id": "personal"})
    assert event_route(app, row(app, "SELECT id FROM events")["id"])["id"] == rid       # nothing differs: no copy


def test_who_may_run_a_course(app, client):
    bob = client().signup("Bob", "bob@example.com", plan="free")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")                            # private
    ann = client().signup("Ann", "ann@example.com")
    assert ann.get(f"/routes/{rid}/run").status_code == 404
    assert client().get(f"/routes/{rid}/run").status_code == 302                         # visitors sign in
    r = bob.post(f"/routes/{rid}/run", {"start": "roads", "kind": "markers", "club_id": "personal"})
    assert r.status_code == 400 and row(app, "SELECT COUNT(*) n FROM events")["n"] == 0  # Free: not a live-only type
