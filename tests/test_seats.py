"""Club account levels and seats (seats.py)."""
from test_route_management import row


def setup(app, client, make_club, master):
    sue = client().signup("Sue", "sue@example.com", plan="free")
    make_club("Example SCC", "sue@example.com")                     # Sue: the club's admin (1 of 3 admin seats)
    import db
    with app.app_context():
        slug = db.one("SELECT slug FROM clubs")["slug"]
    return sue, slug


def test_organizer_seats_are_limited(app, client, make_club, master):
    sue, slug = setup(app, client, make_club, master)
    # Basic: 5 organizer seats. Add five organizers by email (new people get free accounts, invited)
    for i in range(5):
        sue.post(f"/clubs/{slug}/add", {"name": f"Org {i}", "email": f"org{i}@example.com", "role": "organizer"})
    assert row(app, "SELECT COUNT(*) AS n FROM club_members WHERE role = 'organizer'")["n"] == 5
    assert row(app, "SELECT plan FROM users WHERE email = 'org0@example.com'")["plan"] == "free"
    r = sue.post(f"/clubs/{slug}/add", {"name": "Six", "email": "six@example.com", "role": "organizer"}, follow_redirects=True)
    assert "no organizer seat left" in r.get_data(as_text=True)
    assert row(app, "SELECT 1 AS x FROM users WHERE email = 'six@example.com'") is None       # no account made either
    # as a member it's fine; promoting them is refused while the seats are full
    sue.post(f"/clubs/{slug}/add", {"name": "Six", "email": "six@example.com", "role": "member"})
    six = row(app, "SELECT id FROM users WHERE email = 'six@example.com'")["id"]
    r = sue.post(f"/clubs/{slug}/members", {"user_id": six, "action": "role", "role": "organizer"}, follow_redirects=True)
    assert "no organizer seat left" in r.get_data(as_text=True)
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", six)["role"] == "member"
    page = sue.get(f"/clubs/{slug}").get_data(as_text=True)
    assert "Organizers: 5 of 5" in page and "Administrators: 1 of 3" in page and "Basic level" in page
    # an add-on seat from a site admin makes room
    cid = row(app, "SELECT id FROM clubs")["id"]
    master.post("/admin/clubs/seats", {"club_id": cid, "level": "basic", "extra_admins": "0", "extra_organizers": "1"})
    sue.post(f"/clubs/{slug}/members", {"user_id": six, "action": "role", "role": "organizer"})
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", six)["role"] == "organizer"
    # a lower level keeps everyone, but no new seats
    master.post("/admin/clubs/seats", {"club_id": cid, "level": "basic", "extra_admins": "0", "extra_organizers": "0"})
    assert row(app, "SELECT COUNT(*) AS n FROM club_members WHERE role = 'organizer'")["n"] == 6
    assert "Over the limit" in sue.get(f"/clubs/{slug}").get_data(as_text=True)
    # Top tier: unlimited
    master.post("/admin/clubs/seats", {"club_id": cid, "level": "top", "extra_admins": "0", "extra_organizers": "0"})
    sue.post(f"/clubs/{slug}/add", {"name": "Seven", "email": "seven@example.com", "role": "organizer"})
    assert row(app, "SELECT role FROM club_members m JOIN users u ON u.id = m.user_id WHERE u.email = 'seven@example.com'")["role"] == "organizer"


def test_a_seat_brings_the_roles_abilities(app, client, make_club, master):
    sue, slug = setup(app, client, make_club, master)                # Sue's own plan is Free
    assert '<option value="1">Example SCC</option>' in sue.get("/events/new").get_data(as_text=True)
    assert 'value="trail"' in sue.get("/routes/new").get_data(as_text=True)
    cid = row(app, "SELECT id FROM clubs")["id"]
    master.post("/admin/clubs/plan", {"club_id": cid, "plan": "none"})           # no Club account: no seats
    page = sue.get("/events/new").get_data(as_text=True)                          # her own paper events only
    assert "Example SCC</option>" not in page and '<option value="personal">My own events</option>' in page
    assert 'value="trail"' not in sue.get("/routes/new").get_data(as_text=True)


def test_levels_are_data(app, client, master):
    page = master.get("/admin/clubs").get_data(as_text=True)
    assert "Club account levels" in page and 'value="Intermediate"' in page
    master.post("/admin/clubs/levels", {"action": "add", "name": "Chapter", "admins": "2", "organizers": "",
                                        "offered": "1"})
    lv = row(app, "SELECT * FROM club_levels WHERE key = 'chapter'")
    assert lv["admins"] == 2 and lv["organizers"] is None                          # blank: unlimited
    master.post("/admin/clubs/levels", {"action": "save", "key": "basic", "name": "Basic", "admins": "4", "organizers": "8",
                                        "price": "$150 a year", "sort": "10", "offered": "1"})
    about = client().get("/about").get_data(as_text=True)
    assert "Chapter" in about and "Unlimited" in about and "Price to be set" in about   # no Stripe price yet
    assert "Set a price" in master.get("/admin/clubs").get_data(as_text=True)
    master.post("/admin/clubs/levels", {"action": "delete", "key": "chapter"})
    assert row(app, "SELECT 1 AS x FROM club_levels WHERE key = 'chapter'") is None
    assert client().signup("Cy", "cy@example.com").post("/admin/clubs/levels", {"action": "delete", "key": "basic"}).status_code == 404


def test_the_old_price_note_is_dropped():
    """Levels used to carry a price note; prices are Stripe's now, so the column goes, on any SQLite."""
    import sqlite3
    import seats
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""CREATE TABLE club_levels (key TEXT PRIMARY KEY, name TEXT NOT NULL, admins INTEGER,
        organizers INTEGER, price TEXT NOT NULL DEFAULT '', sort INTEGER NOT NULL DEFAULT 0, hidden INTEGER NOT NULL DEFAULT 0);
        INSERT INTO club_levels VALUES ('basic', 'Basic', 3, 5, '$xxx a year', 10, 0), ('vip', 'VIP', NULL, NULL, '', 40, 1);
        CREATE TABLE clubs (id INTEGER PRIMARY KEY, level TEXT NOT NULL DEFAULT 'basic', extra_admins INTEGER NOT NULL DEFAULT 0,
        extra_organizers INTEGER NOT NULL DEFAULT 0);""")
    seats.migrate(con)
    cols = [r["name"] for r in con.execute("PRAGMA table_info(club_levels)")]
    assert "price" not in cols and cols == ["key", "name", "admins", "organizers", "sort", "hidden"]
    assert [tuple(r) for r in con.execute("SELECT * FROM club_levels ORDER BY sort")] == [
        ("basic", "Basic", 3, 5, 10, 0), ("vip", "VIP", None, None, 40, 1)]
    seats.migrate(con)                                                         # again: nothing to do
