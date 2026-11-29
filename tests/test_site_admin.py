"""Site administration: the master account, site admins, clubs, adding people, disabling and deleting.

Run from the repository root:  python -m pytest tests
"""
import re
import sqlite3

from examples import SIMPLE
from test_route_management import make_route, row


def invite_link(app):
    body = app.extensions["outbox"][-1]["body"]
    return re.search(r"http://localhost(/welcome/\S+)", body).group(1)


def uid(app, email):
    return row(app, "SELECT id FROM users WHERE email = ?", email)["id"]


def test_master_account_is_created_once(app, tmp_path):
    m = row(app, "SELECT * FROM users WHERE email = 'master@example.com'")
    assert m["is_site_admin"] == 1 and m["email_verified_at"] and m["name"] == "Master"
    import app as app_module
    # started again without the password: still there, password unchanged
    again = app_module.create_app({"DATABASE": app.config["DATABASE"], "SECRET_KEY": "test",
                                   "ADMIN_EMAIL": "master@example.com", "ADMIN_PASSWORD": ""})
    with again.app_context():
        import db
        assert db.one("SELECT password_hash FROM users WHERE email = 'master@example.com'")[0] == m["password_hash"]


def test_existing_account_can_become_master(client, tmp_path):
    import app as app_module
    a = app_module.create_app({"DATABASE": str(tmp_path / "x.sqlite3"), "SECRET_KEY": "t"})
    from conftest import Client
    Client(a).signup("Bob", "bob@example.com")
    b = app_module.create_app({"DATABASE": str(tmp_path / "x.sqlite3"), "SECRET_KEY": "t", "ADMIN_EMAIL": "BOB@example.com"})
    with b.app_context():
        import db
        assert db.one("SELECT is_site_admin FROM users WHERE email = 'bob@example.com'")[0] == 1
    assert Client(b).login("bob@example.com").status_code == 302      # own password kept


def test_older_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.sqlite3"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, "
                "password_hash TEXT NOT NULL, email_verified_at TEXT, is_site_admin INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)")
    con.commit(); con.close()
    import app as app_module
    app_module.create_app({"DATABASE": str(path), "SECRET_KEY": "t"})
    cols = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(users)")}
    assert {"disabled_at", "last_login_at"} <= cols


def test_only_site_admins_see_admin_pages_and_create_clubs(app, client, master):
    bob = client().signup("Bob", "bob@example.com")
    assert bob.get("/admin/users").status_code == 404
    assert bob.post("/admin/clubs/new", {"name": "Bob's Club"}).status_code == 404
    assert bob.post("/clubs/new", {"name": "Bob's Club"}).status_code in (404, 405)
    assert row(app, "SELECT COUNT(*) n FROM clubs")["n"] == 0
    assert b"Site admin" not in bob.get("/dashboard").data
    assert b"Site admin" in master.get("/dashboard").data
    assert master.get("/admin/users").status_code == 200 and master.get("/admin/clubs").status_code == 200


def test_master_makes_site_admins_and_site_admins_cannot(app, client, master):
    client().signup("Ann", "ann@example.com")
    client().signup("Bob", "bob@example.com")
    ann = client(); ann.login("ann@example.com")
    master.post(f"/admin/users/{uid(app, 'ann@example.com')}", {"action": "site_role", "site_role": "admin"})
    assert row(app, "SELECT is_site_admin FROM users WHERE email = 'ann@example.com'")["is_site_admin"] == 1
    assert ann.get("/admin/users").status_code == 200
    ann.post(f"/admin/users/{uid(app, 'bob@example.com')}", {"action": "site_role", "site_role": "admin"})
    assert row(app, "SELECT is_site_admin FROM users WHERE email = 'bob@example.com'")["is_site_admin"] == 0
    # the master can't be touched; a site admin can't disable another site admin
    m = uid(app, "master@example.com")
    for action in ("disable", "delete", "site_role"):
        ann.post(f"/admin/users/{m}", {"action": action, "site_role": "user"})
    assert row(app, "SELECT is_site_admin, disabled_at FROM users WHERE id = ?", m)["is_site_admin"] == 1
    master.post(f"/admin/users/{uid(app, 'bob@example.com')}", {"action": "site_role", "site_role": "admin"})
    ann.post(f"/admin/users/{uid(app, 'bob@example.com')}", {"action": "disable"})
    assert row(app, "SELECT disabled_at FROM users WHERE email = 'bob@example.com'")["disabled_at"] is None


def test_site_admin_creates_club_and_invites_its_admin(app, client, master):
    r = master.post("/admin/clubs/new", {"name": "Example SCC", "admin_email": "new.admin@example.com", "admin_name": "Nia"},
                    follow_redirects=True)
    assert b"Created Example SCC" in r.data and b"emailed a link" in r.data
    link = invite_link(app)
    nia = client()
    page = nia.get(link)
    assert b"Welcome! Choose your password" in page.data
    assert nia.post(link, {"password": "niapassword"}).status_code == 302
    u = row(app, "SELECT * FROM users WHERE email = 'new.admin@example.com'")
    assert u["email_verified_at"] and u["last_login_at"]
    assert row(app, "SELECT role, status FROM club_members WHERE user_id = ?", u["id"])["role"] == "admin"
    assert nia.get("/clubs/example-scc").status_code == 200
    assert b"already been used" in client().get(link, follow_redirects=True).data


def test_club_admin_adds_members_and_makes_organizers_only(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    client().signup("Sue", "sue@example.com")
    # a new person: account made, active member, invited
    r = bob.post("/clubs/example-scc/add", {"name": "Pat", "email": "pat@example.com", "role": "organizer"}, follow_redirects=True)
    assert b"emailed a link" in r.data
    pat = uid(app, "pat@example.com")
    assert dict(row(app, "SELECT role, status FROM club_members WHERE user_id = ?", pat)) == {"role": "organizer", "status": "active"}
    # an existing account, and no making admins
    bob.post("/clubs/example-scc/add", {"email": "sue@example.com", "role": "admin"})
    sue = uid(app, "sue@example.com")
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", sue)["role"] == "member"
    bob.post("/clubs/example-scc/members", {"user_id": sue, "action": "role", "role": "admin"})
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", sue)["role"] == "member"
    bob.post("/clubs/example-scc/members", {"user_id": sue, "action": "role", "role": "organizer"})
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", sue)["role"] == "organizer"
    # a club admin can't change or remove another club admin
    client().signup("Ann", "ann@example.com")
    make_club("Other", "ann@example.com")
    ann = client(); ann.login("ann@example.com")
    ann.post("/clubs/example-scc/join")
    bob.post("/clubs/example-scc/members", {"user_id": uid(app, "ann@example.com"), "action": "approve"})
    row_id = uid(app, "ann@example.com")
    import db
    with app.app_context():
        db.run("UPDATE club_members SET role = 'admin' WHERE user_id = ? AND club_id = 1", row_id)
    bob.post("/clubs/example-scc/members", {"user_id": row_id, "action": "remove"})
    assert row(app, "SELECT role FROM club_members WHERE user_id = ? AND club_id = 1", row_id)["role"] == "admin"
    # a regular member can't add anyone
    sue_c = client(); sue_c.login("sue@example.com")
    assert sue_c.post("/clubs/example-scc/add", {"email": "x@example.com"}).status_code == 403


def test_disable_and_enable(app, client, master):
    bob = client().signup("Bob", "bob@example.com")
    b = uid(app, "bob@example.com")
    master.post(f"/admin/users/{b}", {"action": "disable"})
    assert bob.get("/dashboard").status_code == 302                       # signed out
    assert client().login("bob@example.com").status_code == 403
    master.post(f"/admin/users/{b}", {"action": "enable"})
    assert client().login("bob@example.com").status_code == 302


def test_delete_moves_or_removes_routes(app, client, master, make_club):
    bob = client().signup("Bob", "bob@example.com")
    keep = make_route(bob, "Keeper", SIMPLE)
    master.post(f"/admin/users/{uid(app, 'bob@example.com')}", {"action": "delete", "routes": "me"})
    assert row(app, "SELECT COUNT(*) n FROM users WHERE email = 'bob@example.com'")["n"] == 0
    assert row(app, "SELECT owner_user_id FROM routes WHERE id = ?", keep)["owner_user_id"] == uid(app, "master@example.com")
    # spam: routes deleted, except one an event uses
    spam = client().signup("Spam", "spam@example.com")
    junk = make_route(spam, "Junk", SIMPLE)
    used = make_route(spam, "Used", SIMPLE, visibility="public")
    make_club("Example SCC", "master@example.com")
    master.post("/events/new", {"club_id": 1, "route_id": used})
    master.post(f"/admin/users/{uid(app, 'spam@example.com')}", {"action": "delete", "routes": "delete"})
    assert row(app, "SELECT COUNT(*) n FROM routes WHERE id = ?", junk)["n"] == 0
    assert row(app, "SELECT owner_user_id FROM routes WHERE id = ?", used)["owner_user_id"] == uid(app, "master@example.com")
    assert master.get("/admin/users").status_code == 200


def test_admin_adds_user_with_club_role(app, client, master, make_club):
    make_club("Example SCC")
    master.post("/admin/users/new", {"name": "Lee", "email": "lee@example.com", "club_id": "1", "club_role": "admin",
                                     "site_admin": "1"})
    u = row(app, "SELECT * FROM users WHERE email = 'lee@example.com'")
    assert u["is_site_admin"] == 1
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", u["id"])["role"] == "admin"
    assert b"Lee" in master.get(f"/admin/users?u={u['id']}").data
    assert b"Email not confirmed" in master.get("/admin/users?filter=unverified").data
