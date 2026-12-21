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
