"""Event stages (stages.py): draft, open, active, closed and cancelled; what each allows; pre-run teams;
what helpers see; and how an event holds its route back while it is open or active."""
import io
import json
import uuid

import pytest

from conftest import set_stage
from test_photo_rally import PNG, BODY, capture
from test_route_management import make_route, row


def stage_of(app, eid):
    e = row(app, "SELECT status, live_status FROM events WHERE id = ?", eid)
    return e["status"], e["live_status"]


def move(bob, eid, action, **extra):
    return bob.post(f"/events/{eid}/stage", dict(action=action, **extra), follow_redirects=True)


def add_team(bob, eid, name, car, **extra):
    return bob.post(f"/events/{eid}/teams", dict(action="add", name=name, car_no=car, **extra))


def team_id(app, name):
    return row(app, "SELECT id FROM teams WHERE name = ?", name)["id"]


def join(app, client, name):
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams WHERE name = ?', name)['join_code']}")
    return phone


def mark(phone, lat=38.7421, lon=-120.7987):
    page = phone.get("/team/").data.decode()
    import re
    token = re.findall(r'/team/stop/([0-9a-f]{16})"', page)[0]
    body = {"spot": token, "lat": lat, "lon": lon, "accuracy_m": 5, "client_uuid": str(uuid.uuid4())}
    return phone.c.post("/team/mark", data=json.dumps(body), content_type="application/json")


@pytest.fixture()
def rally(app, client, make_club):
    """A photo rally event, still a draft, on a club-visible route with a photo spot captured."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", BODY, kind="photo", visibility="club")
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    make_club("Example SCC", "bob@example.com")
    import db
    with app.app_context():
        db.run("UPDATE routes SET owner_club_id = 1, visibility = 'club' WHERE id = ?", rid)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, rid, eid


def test_moving_through_the_stages(app, client, rally):
    bob, rid, eid = rally
    assert stage_of(app, eid) == ("draft", "viewing")
    assert b"Next: open the event" in bob.get(f"/events/{eid}").data
    assert add_team(bob, eid, "Too Early", "1").status_code == 302
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 0                  # no teams in a draft
    assert b"The event is open" in move(bob, eid, "forward").data
    assert stage_of(app, eid)[0] == "open"
    add_team(bob, eid, "Gravel Travelers", "12")
    phone = join(app, client, "Gravel Travelers")
    # back to draft only while no phone has joined
    assert b"can&#39;t go back to draft: 1 team has phones joined" in move(bob, eid, "back").data
    assert b"Back to draft isn" in bob.get(f"/events/{eid}").data
    move(bob, eid, "forward")
    assert stage_of(app, eid) == ("active", "viewing")
    # back to open is fine until a team marks
    move(bob, eid, "back")
    assert stage_of(app, eid)[0] == "open"
    move(bob, eid, "forward")
    bob.post(f"/events/{eid}/phase", {"phase": "running"})
    assert stage_of(app, eid) == ("active", "running")
    assert mark(phone).status_code == 200
    assert b"can&#39;t go back to open: teams have marked 1 stop" in move(bob, eid, "back").data
    move(bob, eid, "forward")
    assert stage_of(app, eid)[0] == "closed"
    assert b"Final results" in phone.get("/team/").data or b"See results" in phone.get("/team/").data
    # reopen for scoring: teams stop seeing results
    move(bob, eid, "back")
    assert stage_of(app, eid) == ("active", "scoring")
    assert b"See results" not in phone.get("/team/").data
    log = [(r["from_status"], r["to_status"]) for r in
           app_rows(app, "SELECT from_status, to_status FROM event_stage_log WHERE event_id = ? ORDER BY id", eid)]
    assert log == [("draft", "open"), ("open", "active"), ("active", "open"), ("open", "active"),
                   ("active", "closed"), ("closed", "active")]
    # cancel, then restore to where it was
    move(bob, eid, "cancel")
    page = phone.get("/team/").data.decode()
    assert stage_of(app, eid)[0] == "cancelled" and "has been cancelled" in page and "/team/stop/" not in page
    move(bob, eid, "uncancel")
    assert stage_of(app, eid)[0] == "active"
    # helpers can't move it
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.post(f"/events/{eid}/stage", {"action": "forward"}).status_code == 403


def app_rows(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


def test_what_locks_when_active(app, client, rally):
    bob, rid, eid = rally
    bob.post(f"/events/{eid}/details", {"title": "Photo Day", "event_date": "2030-12-06", "units": "metric"})
    assert '"units": "metric"' in row(app, "SELECT settings_json FROM events")["settings_json"]
    set_stage(bob, eid, "active", "viewing")
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Live phase" in page and "Next: close the event" in page and 'class="lock"' in page
    bob.post(f"/events/{eid}/details", {"title": "Renamed", "event_date": "2031-01-01"})
    assert row(app, "SELECT title FROM events")["title"] == "Photo Day"
    other = make_route(bob, "Other", BODY, kind="photo")
    bob.post(f"/events/{eid}/route", {"action": "change", "route_id": other})
    assert row(app, "SELECT v.route_id FROM events e JOIN route_versions v ON v.id = e.route_version_id")["route_id"] == rid
    bob.post(f"/events/{eid}/print-list", {"copies_participant": "40"})
    assert row(app, "SELECT copies FROM event_documents WHERE kind = 'participant'")["copies"] == 1
    assert bob.post(f"/events/{eid}/print-list", {"action": "packet"}).status_code in (200, 501)   # still prints
    # teams and scoring stay open while active
    add_team(bob, eid, "Late Entry", "30")
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 1
    bob.post(f"/events/{eid}/photo-rules", {"cap_m": "300", "missing_penalty_m": "400", "round_to_m": "0", "mark_policy": "best"})
    assert '"mark_policy": "best"' in row(app, "SELECT settings_json FROM events")["settings_json"]
    # closed: nothing changes
    set_stage(bob, eid, "closed")
    assert bob.post(f"/events/{eid}/photo-rules", {"cap_m": "1"}).status_code == 403
    add_team(bob, eid, "Too Late", "31")
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 1
    assert bob.post(f"/events/{eid}/live", {"self_signup": "open"}).status_code == 403
    assert bob.post(f"/events/{eid}/phase", {"phase": "running"}).status_code == 400


def test_pre_run_teams(app, client, rally):
    bob, rid, eid = rally
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Course Crew", "1", prerun="1")
    add_team(bob, eid, "Gravel Travelers", "12")
    crew, gt = join(app, client, "Course Crew"), join(app, client, "Gravel Travelers")
    photo = row(app, "SELECT photo FROM route_stops WHERE photo IS NOT NULL")["photo"]
    # an early team sees only the name and date
    page = gt.get("/team/").data.decode()
    assert "Not active yet" in page and "Route instructions" not in page and "/team/stop/" not in page
    assert gt.get(f"/photos/{photo}").status_code == 404
    assert b"Right onto Main St" not in gt.get("/team/route").data
    assert mark(crew).status_code == 200                                   # the pre-run team can mark
    assert gt.c.post("/team/mark", data="{}", content_type="application/json").status_code == 403
    assert "Pre-run" in crew.get("/team/").data.decode() and crew.get(f"/photos/{photo}").status_code == 200
    assert b"Right onto Main St" in crew.get("/team/route").data
    # pre-run marks are Test on the board and results
    feed = bob.get(f"/events/{eid}/board.json").get_json()["feed"]
    assert feed[0]["test"] is True and feed[0]["team"] == "Car 1 · Course Crew"
    assert "badge warn\">Test" in bob.get(f"/events/{eid}/results").data.decode()
    # the toggle
    bob.post(f"/events/{eid}/teams", {"action": "prerun", "team_id": team_id(app, "Gravel Travelers"), "prerun_set": "1", "prerun": "1"})
    assert row(app, "SELECT prerun FROM teams WHERE name = 'Gravel Travelers'")["prerun"] == 1
    bob.post(f"/events/{eid}/teams", {"action": "prerun", "team_id": team_id(app, "Gravel Travelers"), "prerun_set": "1"})
    assert row(app, "SELECT prerun FROM teams WHERE name = 'Gravel Travelers'")["prerun"] == 0
    # make active: the dialog, then the test team and its marks are deleted
    assert b"1 pre-run team</b> has <b>1 mark" in bob.get(f"/events/{eid}").data
    move(bob, eid, "forward", tests="delete")
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 1 and row(app, "SELECT COUNT(*) n FROM checkins")["n"] == 0
    assert row(app, "SELECT car_count FROM events")["car_count"] == 1
    assert crew.get("/team/").status_code == 302                          # its phone is let go
    assert "Route instructions" in gt.get("/team/").data.decode()        # everyone sees the route now
    assert gt.get(f"/photos/{photo}").status_code == 200


def test_keep_pre_run_teams(app, client, rally):
    bob, rid, eid = rally
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Course Crew", "1", prerun="1")
    crew = join(app, client, "Course Crew")
    mark(crew)
    move(bob, eid, "forward", tests="keep")
    t = row(app, "SELECT * FROM teams")
    assert t["name"] == "Course Crew" and t["prerun"] == 0 and row(app, "SELECT COUNT(*) n FROM checkins")["n"] == 0


def test_helpers(app, client, rally):
    bob, rid, eid = rally
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    photo = row(app, "SELECT photo FROM route_stops WHERE photo IS NOT NULL")["photo"]
    assert sue.get(f"/events/{eid}").status_code == 404 and b"Photo Day" not in sue.get("/dashboard").data
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", "12")
    page = sue.get(f"/events/{eid}").data.decode()
    assert "Gravel Travelers" in page and "open to you when the event is active" in page
    assert "Foothills Photo Rally" not in page and "Print for the event" not in page
    assert sue.get(f"/events/{eid}/board").status_code == 403
    assert sue.get(f"/events/{eid}/results").status_code == 403
    assert sue.get(f"/photos/{photo}").status_code == 404
    assert sue.get(f"/routes/{rid}").status_code in (403, 404)
    assert sue.get(f"/events/{eid}/cards").status_code == 200              # team cards are fine
    set_stage(bob, eid, "active", "running")
    assert sue.get(f"/events/{eid}/board").status_code == 200
    assert sue.get(f"/photos/{photo}").status_code == 200
    assert "Print for the event" in sue.get(f"/events/{eid}").data.decode()


def test_an_event_holds_its_route_back(app, client, rally):
    bob, rid, eid = rally
    member = client().signup("Max", "max@example.com")
    import db
    with app.app_context():
        mid = db.one("SELECT id FROM users WHERE email = 'max@example.com'")["id"]
        db.run("INSERT INTO club_members (club_id, user_id, role, status, joined_at) VALUES (1, ?, 'member', 'active', ?)",
               mid, db.now())
    # held back from the moment the event exists: a draft is when organizers set the checkpoints
    assert member.get(f"/routes/{rid}").status_code in (403, 404)
    assert b"Foothills Photo Rally" not in member.get("/?q=Foothills").data
    set_stage(bob, eid, "open")
    assert member.get(f"/routes/{rid}").status_code in (403, 404)
    assert b"Foothills Photo Rally" not in member.get("/?q=Foothills").data
    assert bob.get(f"/routes/{rid}").status_code == 200                  # the route's owner still can
    # another organizer of the event sees it, though not a route editor
    ann = client().signup("Ann", "ann@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "ann@example.com", "role": "organizer"})
    assert ann.get(f"/routes/{rid}").status_code == 200
    set_stage(bob, eid, "active", "running")
    assert member.get(f"/routes/{rid}").status_code in (403, 404)
    set_stage(bob, eid, "closed")
    assert member.get(f"/routes/{rid}").status_code == 200               # its own visibility again


def test_copy_to_a_new_event(app, client, rally):
    bob, rid, eid = rally
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", "12")
    bob.post(f"/events/{eid}/print-list", {"include_participant": "1", "copies_participant": "1", "include_info": "1"})
    set_stage(bob, eid, "closed")
    r = bob.post(f"/events/{eid}/copy")
    new = int(r.headers["Location"].rsplit("/", 1)[1])
    e = row(app, "SELECT * FROM events WHERE id = ?", new)
    assert (e["status"], e["title"], e["route_version_id"]) == ("draft", "Photo Day (copy)",
                                                                row(app, "SELECT route_version_id FROM events WHERE id = ?", eid)["route_version_id"])
    assert row(app, "SELECT COUNT(*) n FROM teams WHERE event_id = ?", new)["n"] == 0
    assert row(app, "SELECT include FROM event_documents WHERE event_id = ? AND kind = 'info'", new)["include"] == 1


def test_old_statuses_are_migrated(app):
    import db
    import stages
    with app.app_context():
        con = db.get()
        con.execute("INSERT INTO users (id, email, name, password_hash, created_at) VALUES (90, 'x@x', 'X', '', '2026-01-01')")
        con.execute("INSERT INTO clubs (id, name, slug, created_at) VALUES (90, 'C', 'c', '2026-01-01')")
        con.execute("INSERT INTO routes (id, name, kind, visibility, owner_user_id, created_at, updated_at) "
                    "VALUES (90, 'R', 'photo', 'private', 90, '2026-01-01', '2026-01-01')")
        con.execute("INSERT INTO route_versions (id, route_id, number, text, created_at) VALUES (90, 90, 1, '', '2026-01-01')")
        old = [("draft", "closed"), ("scheduled", "closed"), ("scheduled", "open"), ("draft", "running"),
               ("scheduled", "scoring"), ("scheduled", "final"), ("done", "closed"), ("cancelled", "closed")]
        for i, (st, live) in enumerate(old):
            con.execute("INSERT INTO events (id, club_id, route_version_id, title, status, live_status, created_by, "
                        "created_at, updated_at) VALUES (?, 90, 90, 'E', ?, ?, 90, '2026-01-01', '2026-01-01')",
                        (100 + i, st, live))
        stages.migrate(con)
        got = [tuple(r) for r in con.execute("SELECT status, live_status FROM events WHERE id >= 100 ORDER BY id")]
    assert got == [("draft", "viewing"), ("open", "viewing"), ("active", "viewing"), ("active", "running"),
                   ("active", "scoring"), ("closed", "scoring"), ("closed", "viewing"), ("cancelled", "viewing")]


def test_tutorials(app, client):
    c = client()
    m = client().signup("Ann", "ann@example.com")          # the editor is for members
    hub = c.get("/tutorial").data.decode()
    for guide in ("find", "routes", "tsd", "drive", "photo", "qa", "poker", "markers", "trail", "events", "tsdlive"):
        assert f'href="/tutorial/{guide}"' in hub
        page = c.get(f"/tutorial/{guide}")
        assert page.status_code == 200, guide
        for img in __import__("re").findall(r'src="/static/(tutorial/[^"]+)"', page.data.decode() + hub):
            assert c.get(f"/static/{img}").status_code == 200, img           # every screenshot is there
    assert "location.replace" in hub                                          # old /tutorial#s7 links
    assert b"P1 | photo | 38.9312,-121.0587 | | Red barn" in c.get("/tutorial/photo").data
    assert b"Q4 | question | @BRIDGE | pts=5 type=photo" in c.get("/tutorial/qa").data
    assert b"C4 | card | 38.95882,-121.00188 | shown how=mark | Covered bridge" in c.get("/tutorial/poker").data
    editor = m.get("/editor?example=poker").data
    assert b"Foothills Poker Run" in editor and b'data-type="poker"' in editor
    assert b"M4 | marker | 38.94450,-121.03460 | pts=-3 branch=Mill-Rd | CM 4" in c.get("/tutorial/markers").data
    editor = m.get("/editor?example=markers").data
    assert b"Gold Country Markers" in editor and b'data-type="markers"' in editor
    assert b"P3 | place | 38.90561,-121.06120 | found=auto r=120ft | The old mill" in c.get("/tutorial/trail").data
    editor = m.get("/editor?example=trail").data
    assert b"Old Auburn Clue Trail" in editor and b'data-type="trail"' in editor
    assert b"checkpoint" in c.get("/tutorial/tsd").data and b"[BEFORE]" in c.get("/tutorial/drive").data
    page = c.get("/tutorial/tsdlive").data
    assert b"CP 2 off course | 38.95000,-121.04500" in page and b"TIME CHECK" in page
    editor = m.get("/editor?example=tsdlive").data
    assert b"Gold Country Loop" in editor and b"CP 3 from out" in editor
    assert b"/tutorial/tsdlive" in c.get("/tutorial/tsd").data
    assert c.get("/tutorial/nope").status_code == 404


def test_an_event_needs_a_route_its_organizer_can_edit(app, client, rally):
    """An event's route is edited for each event (its stops, spots and checkpoints), so an organizer
    can't create an event on, or switch one to, a route they can only see: they copy it first."""
    bob, rid, eid = rally
    ann = client().signup("Ann", "ann@example.com")
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = 'ann@example.com'")
    pub = make_route(bob, "Public Loop", BODY, kind="photo", visibility="public")
    page = ann.get("/events/new").get_data(as_text=True)
    assert "Public Loop" not in page                                   # not offered
    r = ann.post("/events/new", {"club_id": "personal", "route_id": pub, "title": "Mine", "event_date": "2030-12-06"})
    assert r.status_code == 403 and "copy the route first" in r.get_data(as_text=True)
    assert row(app, "SELECT COUNT(*) AS n FROM events")["n"] == 1
    ann.post(f"/routes/{pub}/copy")                                    # her copy works
    mine = row(app, "SELECT id FROM routes WHERE name = 'Public Loop (copy)'")["id"]
    assert "Public Loop (copy)" in ann.get("/events/new").get_data(as_text=True)
    r = ann.post("/events/new", {"club_id": "personal", "route_id": mine, "title": "Mine", "event_date": "2030-12-06"})
    assert r.status_code == 302
    # switching Bob's event to a route he can only see is refused too
    cy = client().signup("Cy", "cy@example.com")
    other = make_route(cy, "Cy's Loop", BODY, kind="photo", visibility="public")
    r = bob.post(f"/events/{eid}/route", {"route_id": other})
    assert r.status_code == 302 and row(app, "SELECT v.route_id FROM events e JOIN route_versions v "
                                              "ON v.id = e.route_version_id WHERE e.id = ?", eid)["route_id"] == rid
