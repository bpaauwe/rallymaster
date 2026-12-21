"""Membership plans (plans.py): what visitors, Free and Premium members and Club accounts may do."""
import sqlite3

from test_route_management import DRIVE, make_route, row

MARKERS = "[ROUTE]\n0.00 | Start | S\n[STOPS]\nM1 | marker | @S +0.1\n"


def public(app, rid):
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)


def test_free_builds_the_paper_types_only(app, client):
    amy = client().signup("Amy", "amy@example.com", plan="free")
    for kind in ("drive", "tsd", "photo", "hunt", "poker"):
        assert amy.get(f"/routes/new?kind={kind}").status_code == 200, kind
    r = amy.get("/routes/new?kind=markers")
    assert r.status_code == 302 and r.headers["Location"].endswith("/create")
    r = amy.post("/routes/new", {"title": "M", "data": MARKERS, "kind": "markers", "action": "save"})
    assert r.status_code == 403
    page = amy.get("/create").get_data(as_text=True)
    assert 'href="/routes/new?kind=poker"' in page and 'href="/routes/new?kind=trail"' not in page
    assert page.count("Available with Premium") == 2


def test_free_members_view_clue_trails_and_course_markers_only(app, client):
    bob = client().signup("Bob", "bob@example.com")                       # Premium
    rid = make_route(bob, "Marker Run", MARKERS, kind="markers")
    public(app, rid)
    amy = client().signup("Amy", "amy@example.com", plan="free")
    page = amy.get(f"/routes/{rid}").get_data(as_text=True)
    assert 'class="rt-act locked"' in page and f'href="/routes/{rid}/print"' not in page
    assert amy.get(f"/routes/{rid}/print").status_code == 302                        # nothing printed
    assert amy.get(f"/routes/{rid}/download/participant.pdf").status_code == 403
    amy.post(f"/routes/{rid}/copy")                                                  # nor copied
    assert row(app, "SELECT COUNT(*) AS n FROM routes")["n"] == 1
    cy = client().signup("Cy", "cy@example.com")                                     # Premium prints and copies
    assert cy.get(f"/routes/{rid}/print").status_code == 200
    cy.post(f"/routes/{rid}/copy")
    assert row(app, "SELECT COUNT(*) AS n FROM routes")["n"] == 2


def test_print_page_offers_others_the_participant_sheet(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    public(app, rid)
    anon = client().get(f"/routes/{rid}/print").get_data(as_text=True)
    assert 'value="participant"' in anon and 'value="master"' not in anon and 'value="measure"' not in anon
    mine = bob.get(f"/routes/{rid}/print").get_data(as_text=True)
    assert 'value="master"' in mine and 'value="measure"' in mine


def test_free_members_run_their_own_events_on_paper(app, client, make_club):
    amy = client().signup("Amy", "amy@example.com", plan="free")
    page = amy.get("/events/new").get_data(as_text=True)
    assert '<option value="personal">My own events</option>' in page and 'data-paper="personal"' in page
    assert 'id="my-events"' in amy.get("/dashboard").get_data(as_text=True)
    rid = make_route(amy, "Fall Colors", DRIVE, kind="drive")
    r = amy.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Colors", "car_count": "12"})
    assert r.status_code == 302
    e = row(app, "SELECT * FROM events")
    assert e["paper"] == 1 and e["car_count"] == 12
    page = amy.get(f"/events/{e['id']}").get_data(as_text=True)
    assert "Runs on" in page and "Premium" in page and 'id="drive"' not in page    # no drive mode on paper


def test_premium_members_run_their_own_events(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    page = bob.get("/events/new").get_data(as_text=True)
    assert '<option value="personal">My own events</option>' in page
    r = bob.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Fall Colors 2027", "event_date": "2027-10-02"})
    assert r.headers["Location"].endswith("/events/1")
    club = row(app, "SELECT c.* FROM clubs c JOIN events e ON e.club_id = c.id")
    assert club["plan"] == "personal" and club["personal_user_id"] is not None
    dash = bob.get("/dashboard").get_data(as_text=True)
    assert "Fall Colors 2027" in dash and "(personal)" not in dash                 # listed as "My own", no club
    page = bob.get("/events/new").get_data(as_text=True)                            # the personal club is reused
    assert f'<option value="{club["id"]}">My own events</option>' in page and 'value="personal"' not in page


def test_club_events_need_a_club_account(app, client, make_club):
    sue = client().signup("Sue", "sue@example.com", plan="free")
    make_club("Example SCC", "sue@example.com")                                     # Sue is its admin
    rid = make_route(sue, "Fall Colors", DRIVE, kind="drive")
    assert '<option value="1">Example SCC</option>' in sue.get("/events/new").get_data(as_text=True)
    import db
    with app.app_context():
        db.run("UPDATE clubs SET plan = 'none'")
    assert "Example SCC</option>" not in sue.get("/events/new").get_data(as_text=True)   # no account: no club events
    with app.app_context():
        db.run("UPDATE clubs SET plan = 'club'")
    ned = client().signup("Ned", "ned@example.com", plan="free")
    with app.app_context():
        db.run("INSERT INTO club_members (club_id, user_id, role, status, joined_at) VALUES (1, "
               "(SELECT id FROM users WHERE email = 'ned@example.com'), 'organizer', 'active', ?)", db.now())
    # an organizer seat brings the role's abilities, whatever the person's own plan (seats.py)
    assert '<option value="1">Example SCC</option>' in ned.get("/events/new").get_data(as_text=True)
    assert 'value="markers"' in ned.get("/routes/new").get_data(as_text=True)      # the live-only types too
    with app.app_context():
        db.run("DELETE FROM club_members WHERE user_id = (SELECT id FROM users WHERE email = 'ned@example.com')")
    assert "Example SCC</option>" not in ned.get("/events/new").get_data(as_text=True)   # seat gone: Free again
    assert 'value="markers"' not in ned.get("/routes/new").get_data(as_text=True)
    assert sue.post("/events/new", {"club_id": "1", "route_id": rid, "title": "T"}).status_code == 302


def test_site_admins_set_plans(app, client, master, make_club):
    admin = master
    amy = client().signup("Amy", "amy@example.com", plan="free")
    uid = row(app, "SELECT id FROM users WHERE email = 'amy@example.com'")["id"]
    admin.post(f"/admin/users/{uid}", {"action": "plan", "plan": "premium"})
    assert row(app, "SELECT plan FROM users WHERE id = ?", uid)["plan"] == "premium"
    assert 'value="markers"' in amy.get("/routes/new").get_data(as_text=True)
    make_club("Example SCC", "amy@example.com")
    admin.post("/admin/clubs/plan", {"club_id": 1, "plan": "none"})
    assert row(app, "SELECT plan FROM clubs WHERE id = 1")["plan"] == "none"


def test_existing_accounts_keep_what_they_do(tmp_path):
    """The first start with plans: club admins, organizers and site admins become Premium, clubs Club accounts."""
    import plans
    con = sqlite3.connect(tmp_path / "old.sqlite3")
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, is_site_admin INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE clubs (id INTEGER PRIMARY KEY);
        CREATE TABLE club_members (club_id INTEGER, user_id INTEGER, role TEXT, status TEXT);
        INSERT INTO users (id, is_site_admin) VALUES (1, 0), (2, 0), (3, 0), (4, 1);
        INSERT INTO clubs (id) VALUES (1);
        INSERT INTO club_members VALUES (1, 1, 'admin', 'active'), (1, 2, 'organizer', 'active'), (1, 3, 'member', 'active');
    """)
    plans.migrate(con)
    got = {r["id"]: r["plan"] for r in con.execute("SELECT id, plan FROM users")}
    assert got == {1: "premium", 2: "premium", 3: "free", 4: "premium"}
    assert con.execute("SELECT plan FROM clubs").fetchone()["plan"] == "club"
    plans.migrate(con)                                       # only once: a later start changes nothing
    con.execute("UPDATE users SET plan = 'free' WHERE id = 2")
    plans.migrate(con)
    assert con.execute("SELECT plan FROM users WHERE id = 2").fetchone()["plan"] == "free"
