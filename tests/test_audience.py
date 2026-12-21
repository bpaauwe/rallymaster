"""Who can see an event besides its organizers (audience.py; docs/design/courses-and-events.md, phase 3)."""
import pytest

from conftest import set_stage
from test_photo_rally import BODY
from test_route_management import make_route, row


def join(app, club_id, email, role="member"):
    import db
    with app.app_context():
        db.run("INSERT INTO club_members (club_id, user_id, role, status, joined_at) VALUES (?, "
               "(SELECT id FROM users WHERE email = ?), ?, 'active', ?)", club_id, email, role, db.now())


@pytest.fixture()
def setup(app, client, make_club):
    """Bob's Example SCC holds a photo rally on Bob's public route; Valley Club (Val admin, Wes member)
    is another club; Cy belongs to neither."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    val = client().signup("Val", "val@example.com")
    make_club("Valley Club", "val@example.com")
    wes = client().signup("Wes", "wes@example.com")
    join(app, 2, "wes@example.com")
    cy = client().signup("Cy", "cy@example.com")
    rid = make_route(bob, "Foothills Photo Rally", BODY, kind="photo", visibility="public")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Spring Photo Run", "event_date": "2030-04-12"})
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, val, wes, cy, rid, eid


def test_a_private_event(app, client, setup):
    bob, val, wes, cy, rid, eid = setup
    set_stage(client(), eid, "open")
    assert cy.get(f"/events/{eid}").status_code == 404
    assert client().get(f"/events/{eid}").status_code in (302, 404)
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert 'id="audience"' in page and "Valley Club" not in page        # Bob isn't in Valley Club


def test_shared_with_a_club(app, client, setup):
    bob, val, wes, cy, rid, eid = setup
    join(app, 2, "bob@example.com")                                     # so Bob can share with Valley Club
    bob.post(f"/events/{eid}/audience", {"visibility": "clubs", "club": ["2"], "announcement": "Bring a camera."})
    assert row(app, "SELECT visibility FROM events WHERE id = ?", eid)["visibility"] == "clubs"
    assert wes.get(f"/events/{eid}").status_code == 404                 # a draft isn't announced
    set_stage(client(), eid, "open")
    page = wes.get(f"/events/{eid}").get_data(as_text=True)
    assert "Spring Photo Run" in page and "Bring a camera." in page and "coming up" in page
    assert "Documents" not in page and wes.get(f"/events/{eid}/doc/participant.pdf").status_code == 404
    assert cy.get(f"/events/{eid}").status_code == 404
    assert "Spring Photo Run" in wes.get("/clubs/valley-club").get_data(as_text=True)
    set_stage(client(), eid, "closed", "scoring")                       # closed, with results
    page = wes.get(f"/events/{eid}").get_data(as_text=True)
    assert "Documents" in page and "Driver sheets" in page and "Rally master" not in page
    assert wes.get(f"/events/{eid}/doc/participant.pdf").status_code == 200
    assert wes.get(f"/events/{eid}/doc/master.pdf").status_code == 404
    assert f"/events/{eid}/results" not in page and wes.get(f"/events/{eid}/results").status_code == 404
    page = val.get(f"/events/{eid}").get_data(as_text=True)              # the shared club's admin
    assert f"/events/{eid}/results" in page and val.get(f"/events/{eid}/results").status_code == 200


def test_a_public_event(app, client, setup):
    bob, val, wes, cy, rid, eid = setup
    bob.post(f"/events/{eid}/audience", {"visibility": "public"})
    set_stage(client(), eid, "open")
    visitor = client()
    assert "Spring Photo Run" in visitor.get(f"/events/{eid}").get_data(as_text=True)
    set_stage(client(), eid, "closed", "scoring")
    page = visitor.get(f"/events/{eid}").get_data(as_text=True)
    assert "Driver sheets" in page and "Join free" in page
    assert visitor.get(f"/events/{eid}/doc/photo_key.pdf").status_code in (302, 404)  # never secrets
    assert cy.get(f"/events/{eid}/doc/photo_key.pdf").status_code == 200  # members see the keys, once it has run
    assert cy.get(f"/events/{eid}/results").status_code == 404           # results are never public


def test_the_course_lists_its_events(app, client, setup):
    bob, val, wes, cy, rid, eid = setup
    assert "Events run on it" not in cy.get(f"/routes/{rid}").get_data(as_text=True)   # a draft isn't announced
    set_stage(client(), eid, "closed", "scoring")
    page = cy.get(f"/routes/{rid}").get_data(as_text=True)
    assert "Events run on it" in page and "2030-04-12" in page and "Example SCC" in page
    assert "Spring Photo Run" not in page                                # private: date and club only
    bob.post(f"/events/{eid}/audience", {"visibility": "public"})
    assert "Spring Photo Run" in cy.get(f"/routes/{rid}").get_data(as_text=True)


def test_a_public_course_is_locked(app, client):
    """Its roads change only with a reason; its own layer changes freely (phase 3)."""
    import examples
    text = examples.EXAMPLES["sample"]["text"]
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Sample", text, kind="tsd", visibility="public")
    n = lambda: row(app, "SELECT COUNT(*) AS n FROM route_versions WHERE route_id = ?", rid)["n"]
    r = bob.post(f"/routes/{rid}/save", {"title": "Sample", "data": text.replace("7.80 | Left at Y", "7.85 | Left at Y"),
                                         "action": "new_version", "visibility": "public"})
    assert r.status_code == 400 and "Say what changed on the road" in r.get_data(as_text=True) and n() == 1
    bob.post(f"/routes/{rid}/save", {"title": "Sample", "data": text.replace("| 35", "| 40"),
                                     "action": "new_version", "visibility": "public"})              # a speed: fine
    assert n() == 2
    bob.post(f"/routes/{rid}/save", {"title": "Sample", "data": text.replace("| 35", "| 40").replace("7.80 | Left at Y", "7.85 | Left at Y"),
                                     "action": "new_version", "visibility": "public", "note": "Re-measured"})
    assert n() == 3
    import course
    with app.app_context():
        c, _, _ = course.stored(row(app, "SELECT current_version_id AS v FROM routes WHERE id = ?", rid)["v"])
    r = bob.post(f"/routes/{rid}/course", {"course": c.replace("Left at Y", "Left at the Y")})
    assert r.status_code == 400 and n() == 3
    bob.post(f"/routes/{rid}/course", {"course": c.replace("Left at Y", "Left at the Y"), "note": "Sign renamed"})
    assert n() == 4


def test_make_the_course_public_once_the_event_has_run(app, client, setup):
    bob, val, wes, cy, rid, eid = setup
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'private' WHERE id = ?", rid)
    assert "Make the course public" not in bob.get(f"/events/{eid}").get_data(as_text=True)
    set_stage(client(), eid, "closed", "scoring")
    assert "Make the course public" in bob.get(f"/events/{eid}").get_data(as_text=True)
    bob.post(f"/events/{eid}/publish-course")
    assert row(app, "SELECT visibility FROM routes WHERE id = ?", rid)["visibility"] == "public"
    assert cy.get(f"/routes/{rid}").status_code == 200


def test_visibility_moves_over(app):
    """On start, a "Public on a date" course whose date has passed is public; "My club" becomes private."""
    import audience
    import db
    with app.app_context():
        db.run("INSERT INTO users (email, name, password_hash, created_at) VALUES ('x@example.com', 'X', 'x', ?)", db.now())
        for name, vis, after in (("Past", "public_after", "2020-01-01"), ("Future", "public_after", "2999-01-01"),
                                 ("Club", "club", None)):
            db.run("INSERT INTO routes (name, kind, owner_user_id, visibility, public_after, created_at, updated_at) "
                   "VALUES (?, 'drive', 1, ?, ?, ?, ?)", name, vis, after, db.now(), db.now())
        audience.migrate(db.get())
        got = {r["name"]: r["visibility"] for r in db.all("SELECT name, visibility FROM routes")}
    assert got == {"Past": "public", "Future": "public_after", "Club": "private"}
