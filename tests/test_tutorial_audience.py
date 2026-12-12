"""Tutorials by who's looking, and Open in the editor (1.1.1)."""
from test_route_management import make_route, row


def guides_on(page):
    import re
    return re.findall(r'href="/tutorial/([a-z]+)"', page.split('<div class="note">')[0])


def test_hub_for_a_visitor(client):
    page = client().get("/tutorial").data.decode()
    assert guides_on(page) == ["find", "tsd", "drive"]
    assert "Sign up free" in page and "Show all tutorials" in page
    page = client().get("/tutorial?all=1").data.decode()
    assert guides_on(page) == ["find", "routes", "tsd", "drive", "events", "tsdlive", "photo", "qa", "poker", "markers",
                               "trail"]
    assert "Show only the route tutorials" in page


def test_hub_for_an_account_and_an_organizer(app, client, make_club):
    ann = client().signup("Ann", "ann@example.com")
    page = ann.get("/tutorial").data.decode()
    assert guides_on(page) == ["find", "routes", "tsd", "drive"] and "is for club organizers" in page
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    page = bob.get("/tutorial").data.decode()
    assert guides_on(page)[:5] == ["find", "routes", "tsd", "drive", "events"] and len(guides_on(page)) == 11
    assert "Show all tutorials" not in page and '<h2 class="grp">Events</h2>' in page


def test_every_guide_opens_and_its_menu(client):
    c = client()
    for g in ("find", "routes", "tsd", "drive", "events", "tsdlive", "photo", "qa", "poker", "markers", "trail"):
        assert c.get(f"/tutorial/{g}").status_code == 200
    page = c.get("/tutorial/trail").data.decode()
    menu = page.split('<nav class="guides"')[1].split("</nav>")[0]
    assert "/tutorial/find" in menu and "/tutorial/trail" in menu and "/tutorial/photo" not in menu
    assert "/tutorial/routes" not in c.get("/tutorial/find").data.decode().split('<nav class="guides"')[1].split("</nav>")[0]


def test_open_in_the_editor(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    visitor = client()
    assert "Sign in" in visitor.get(f"/routes/{rid}/open", follow_redirects=True).data.decode()   # private: not offered
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    page = visitor.get(f"/routes/{rid}").data.decode()
    assert f'href="/routes/{rid}/open"' not in page          # the route page offers visitors Print and Copy only
    r = visitor.get(f"/routes/{rid}/open")                      # visitors don't edit: they're asked to join
    assert r.status_code == 302 and "tab=signup" in r.headers["Location"]
    cy = client().signup("Cy", "cy@example.com", plan="free")
    page = cy.get(f"/routes/{rid}/open").data.decode()
    assert 'id="copied-note"' in page and "A copy of" in page and 'value="Autumn Classic"' in page
    assert "Start of odometer check" in page
    assert f'href="/routes/{rid}/open"' not in bob.get(f"/routes/{rid}").data.decode()       # its editors edit it
    ann = client().signup("Ann", "ann@example.com")
    assert "Save to the library</b> to keep it online" in ann.get(f"/routes/{rid}/open").data.decode()
    n = row(app, "SELECT COUNT(*) AS n FROM route_versions")["n"]
    assert n == 1


def test_open_in_the_editor_from_a_share_link(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    bob.post(f"/share/route/{rid}/link")
    token = row(app, "SELECT token FROM share_links")["token"]
    visitor = client()
    visitor.get(f"/s/{token}")
    assert f'href="/routes/{rid}/open"' not in visitor.get(f"/routes/{rid}").data.decode()
    assert visitor.get(f"/routes/{rid}/open").status_code == 302           # visitors join first
