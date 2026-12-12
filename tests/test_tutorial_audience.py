"""Tutorials by who's looking, and Open in the editor (1.1.1)."""
from test_route_management import make_route, row


ALL = ["start", "drive", "tsd", "photo", "qa", "poker", "trail", "markers", "tsdlive", "find", "routes", "events"]


def guides_on(page):
    import re
    return re.findall(r'href="/tutorial/([a-z]+)"', page.split("<script>")[0].split('class="hero')[-1])


def test_how_it_works_shows_every_guide(app, client):
    """How it Works: Getting started, the activities, then managing routes and events, for everyone; the plan
    badges say who can do what."""
    for c in (client(), client().signup("Ann", "ann@example.com", plan="free")):
        page = c.get("/tutorial").data.decode()
        assert guides_on(page) == ALL
        assert ">How It Works</h1>" in page and "Getting Started with Car Rallys" in page
        assert "Rally &amp; Driving Activities" in page and "Managing Routes &amp; Events" in page
        assert page.count('class="hw-plan premium"') == 4


def test_every_guide_opens_and_its_menu(client):
    c = client()
    for g in ALL:
        assert c.get(f"/tutorial/{g}").status_code == 200, g
    menu = c.get("/tutorial/trail").data.decode().split('<nav class="guides"')[1].split("</nav>")[0]
    assert all(f"/tutorial/{g}" in menu for g in ALL)
    for g in ("tsd", "drive"):           # visitors view and print: no editor, an invitation to join
        page = c.get(f"/tutorial/{g}").data.decode()
        assert "/editor?" not in page.replace("next=/editor?", "") and "Join free to try this in the app" in page
        assert "Building a route needs a free account." in page
    page = c.get("/tutorial/find").data.decode()
    assert "Open in the editor" not in page and "Copy Route" in page and "find-copy.png" in page
    start = c.get("/tutorial/start").data.decode()
    assert "Getting Started with Car Rallys" in start and 'href="/about#membership"' in start


def test_members_get_the_editor_in_tutorials(client):
    page = client().signup("Ann", "ann@example.com", plan="free").get("/tutorial/tsd").data.decode()
    assert 'href="/editor?example=simple"' in page and "Building a route needs a free account." not in page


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
