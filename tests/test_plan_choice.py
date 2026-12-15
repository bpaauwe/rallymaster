"""Choosing a plan at sign-up (checkout.py), hidden Club account levels, and club regions."""
from test_route_management import row


def signup(client, email, **extra):
    c = client()
    data = {"name": "Pat", "email": email, "password": "password123", "terms": "1"}
    data.update(extra)
    return c, c.post("/signup", data)


def test_sign_up_offers_the_plans(app, client):
    page = client().get("/login?tab=signup").get_data(as_text=True)
    assert 'name="plan" value="free" checked' in page and 'value="premium"' in page and 'value="club"' in page
    assert 'value="basic"' in page and 'value="top"' in page
    # a link from the About page picks the plan and opens the sign-up tab
    page = client().get("/login?plan=premium").get_data(as_text=True)
    assert 'name="plan" value="premium" checked' in page


def test_free_goes_straight_in(app, client):
    c, r = signup(client, "free@example.com", plan="free")
    assert r.status_code == 302 and "/checkout" not in r.headers["Location"]
    assert row(app, "SELECT plan FROM users WHERE email = 'free@example.com'")["plan"] == "free"


def test_paid_plans_go_to_the_unfinished_checkout(app, client):
    c, r = signup(client, "prem@example.com", plan="premium")
    assert "/plans/checkout?plan=premium" in r.headers["Location"]
    assert row(app, "SELECT plan FROM users WHERE email = 'prem@example.com'")["plan"] == "free"   # nothing bought
    page = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Not available yet" in page and "on Free for now" in page

    c, r = signup(client, "club@example.com", plan="club", level="intermediate")
    assert "plan=club" in r.headers["Location"] and "level=intermediate" in r.headers["Location"]
    page = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Club account: Intermediate" in page and "Not available yet" in page
    # the page needs an account; Free just goes on
    assert client().get("/plans/checkout?plan=premium").status_code == 302
    assert c.get("/plans/checkout?plan=free").status_code == 302


def test_hidden_levels(app, client, make_club, master):
    master.post("/admin/clubs/levels", {"action": "add", "name": "Special", "admins": "", "organizers": "20", "price": ""})
    assert row(app, "SELECT hidden FROM club_levels WHERE key = 'special'")["hidden"] == 1      # Offered left unticked
    master.post("/admin/clubs/levels", {"action": "add", "name": "Chapter", "admins": "2", "organizers": "2",
                                        "price": "$50", "offered": "1"})
    assert row(app, "SELECT hidden FROM club_levels WHERE key = 'chapter'")["hidden"] == 0
    # not offered at sign-up, on the About page or at checkout
    signup_page = client().get("/login?tab=signup").get_data(as_text=True)
    assert 'value="special"' not in signup_page and 'value="chapter"' in signup_page
    about = client().get("/about").get_data(as_text=True)
    assert "Special" not in about and "Chapter" in about
    c, r = signup(client, "sneak@example.com", plan="club", level="special")
    assert "level=special" not in r.headers["Location"]
    # but a site admin can put a club on it, and its seats apply
    make_club("Example SCC")
    cid = row(app, "SELECT id FROM clubs WHERE name = 'Example SCC'")["id"]
    assert "Special (hidden)" in master.get("/admin/clubs").get_data(as_text=True)
    master.post("/admin/clubs/seats", {"club_id": cid, "level": "special", "extra_admins": "0", "extra_organizers": "0"})
    import seats
    with app.app_context():
        import db
        lim = seats.limits(db.one("SELECT * FROM clubs WHERE id = ?", cid))
    assert lim["organizer"] == 20 and lim["admin"] is None
    # hiding and showing again
    master.post("/admin/clubs/levels", {"action": "save", "key": "chapter", "name": "Chapter", "admins": "2",
                                        "organizers": "2", "price": "$50", "sort": "50"})
    assert row(app, "SELECT hidden FROM club_levels WHERE key = 'chapter'")["hidden"] == 1


def test_club_regions(app, client, make_club, master):
    sue = client().signup("Sue", "sue@example.com")
    ids = {r["name"]: r["id"] for r in [row(app, "SELECT id, name FROM regions WHERE name = ?", n)
                                         for n in ("Northern California", "Oregon")]}
    master.post("/admin/clubs/new", {"name": "Example SCC", "admin_email": "sue@example.com",
                                     "region": [str(ids["Northern California"])]})
    slug = row(app, "SELECT slug FROM clubs WHERE name = 'Example SCC'")["slug"]
    page = sue.get(f"/clubs/{slug}").get_data(as_text=True)
    assert "Northern California ·" in page and "data-region-picker" in page
    sue.post(f"/clubs/{slug}/settings", {"name": "Example SCC", "regions_sent": "1",
                                         "region": [str(ids["Northern California"]), str(ids["Oregon"])]})
    assert "Oregon, Northern California ·" in sue.get(f"/clubs/{slug}").get_data(as_text=True)
    assert "Oregon, Northern California" in master.get("/admin/clubs").get_data(as_text=True)


def test_typed_club_regions_carry_over(app):
    import db
    import regions
    with app.app_context():
        db.run("INSERT INTO clubs (name, slug, region, created_at) VALUES ('A', 'a', 'oregon', ?)", db.now())
        db.run("INSERT INTO clubs (name, slug, region, created_at) VALUES ('B', 'b', 'Bay Area-ish', ?)", db.now())
        regions._match_club_text(db.get())
        a = db.one("SELECT * FROM clubs WHERE slug = 'a'")
        b = db.one("SELECT * FROM clubs WHERE slug = 'b'")
        regions.invalidate()
        assert [r["name"] for r in regions.of_club(a["id"])] == ["Oregon"] and a["region"] == ""
        assert regions.club_text(b) == "Bay Area-ish"                       # no match: the text stays


def test_sign_up_asks_to_join_chosen_clubs(app, client, make_club):
    make_club("Example SCC")
    make_club("Valley Rally Club")
    page = client().get("/login?tab=signup").get_data(as_text=True)
    assert 'name="club" value="Example SCC"' in page and 'name="club" value="Valley Rally Club"' in page
    assert "make sheets without an account" not in page
    c, r = signup(client, "joiner@example.com", club=["Example SCC", "Valley Rally Club"])
    assert r.status_code == 302
    n = row(app, "SELECT COUNT(*) AS n FROM club_members m JOIN users u ON u.id = m.user_id "
                 "WHERE u.email = 'joiner@example.com' AND m.status = 'pending'")["n"]
    assert n == 2
    c, r = signup(client, "typo@example.com", club=["Nope Club"])
    assert r.status_code == 400 and row(app, "SELECT 1 AS x FROM users WHERE email = 'typo@example.com'") is None


def test_site_admin_gets_back_to_club_list(app, make_club, master):
    make_club("Example SCC")
    c = row(app, "SELECT id, slug FROM clubs WHERE name = 'Example SCC'")
    page = master.get(f"/clubs/{c['slug']}").get_data(as_text=True)
    assert f'href="/admin/clubs#club-{c["id"]}"' in page and "Site admin: Clubs" in page
