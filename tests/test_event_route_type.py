"""Change route type from the event page: change the route itself, or copy it as the new type for
the event (events.route_type)."""
import os

from conftest import set_stage
from examples import DRIVE
from test_bulk import bulk, ids
from test_route_management import make_route, row


def setup(client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Gold Country Drive", DRIVE, kind="drive")
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    eid = row(bob.app, "SELECT id FROM events")["id"]
    return bob, rid, eid


def event_route(app, eid):
    return row(app, "SELECT r.id, r.kind, r.name, v.number FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "JOIN routes r ON r.id = v.route_id WHERE e.id = ?", eid)


def test_the_page_and_the_link(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    assert f"/events/{eid}/route-type" in bob.get(f"/events/{eid}").data.decode()
    page = bob.get(f"/events/{eid}/route-type?kind=photo").data.decode()
    assert "Change this course to a photo rally" in page and "Copy as a photo rally" in page
    assert "Gold Country Drive (photo rally)" in page and "The course as a photo rally" in page
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/events/{eid}/route-type").status_code in (403, 404)


def test_change_the_route_itself(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    r = bob.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "change"}, follow_redirects=True)
    assert "is now a photo rally, and the event uses its new version." in r.data.decode()
    assert dict(event_route(app, eid)) == {"id": rid, "kind": "photo", "name": "Gold Country Drive", "number": 2}
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 1


def test_copy_it_for_the_event(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    r = bob.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "copy"}, follow_redirects=True)
    assert "and the event uses the copy" in r.data.decode()
    now = event_route(app, eid)
    assert now["id"] != rid and (now["kind"], now["name"], now["number"]) == ("photo", "Gold Country Drive (photo rally)", 1)
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "drive"       # the original isn't changed
    assert "for " in row(app, "SELECT note FROM route_versions WHERE route_id = ?", now["id"])["note"]


def test_another_event_uses_the_route(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    page = bob.get(f"/events/{eid}/route-type?kind=photo").data.decode()
    assert "1 other event uses this course" in page and '<button class="primary" disabled>' in page
    r = bob.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "change"}, follow_redirects=True)
    assert "1 other event uses this course" in r.data.decode()
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "drive"
    bob.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "copy"})             # a copy still works
    assert event_route(app, eid)["kind"] == "photo"


def test_only_a_route_manager_changes_it(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    ann = client().signup("Ann", "ann@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "ann@example.com", "role": "organizer"})
    page = ann.get(f"/events/{eid}/route-type?kind=photo").data.decode()
    assert "The event uses this course as it was published, so its type isn&#39;t changed here" in page
    ann.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "change"})
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "drive"
    ann.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "copy"})
    now = event_route(app, eid)
    assert now["kind"] == "photo" and row(app, "SELECT owner_user_id FROM routes WHERE id = ?", now["id"])["owner_user_id"] != \
        row(app, "SELECT owner_user_id FROM routes WHERE id = ?", rid)["owner_user_id"]


def test_not_once_active_and_not_away_from_teams(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    bob.post(f"/events/{eid}/route-type", {"kind": "photo", "action": "change"})            # now a photo rally
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12"})
    page = bob.get(f"/events/{eid}/route-type?kind=drive").data.decode()
    assert "The event has 1 team, and a group drive doesn&#39;t run from phones" in page
    assert "Change this course to" not in page
    assert "Copy as a Q&amp;A rally" in bob.get(f"/events/{eid}/route-type?kind=hunt").data.decode()  # live to live is fine
    set_stage(bob, eid, "active", "viewing")
    r = bob.post(f"/events/{eid}/route-type", {"kind": "hunt", "action": "copy"}, follow_redirects=True)
    assert "The course is locked once the event is active." in r.data.decode()
    assert event_route(app, eid)["kind"] == "photo"


def test_bulk_points_to_the_event_page(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    r = bulk(bob, ids(app, "Gold Country Drive"), "kind", kind="tsd")
    assert "Gold Country Drive (an event uses it: use Change course type on the event&#39;s page)" in r.data.decode()


def test_messages_stay_in_view(app, client, make_club):
    bob, rid, eid = setup(client, make_club)
    r = bulk(bob, ids(app, "Gold Country Drive"), "kind", kind="tsd")
    page = r.data.decode()
    assert '<div class="flashes">' in page and 'aria-label="Close this message"' in page
    css = open(os.path.join(app.static_folder, "site.css")).read()
    assert ".flashes{position:sticky" in css     # the pinning rule lives in site.css
