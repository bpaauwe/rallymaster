"""Tutorials by who's looking, and Open in the editor (1.1.1)."""
from test_route_management import make_route, row


ALL = ["start", "drive", "tsd", "photo", "qa", "poker", "trail", "markers", "tsdlive", "find", "routes", "measure", "events", "registration"]


def guides_on(page):
    import re
    return re.findall(r'href="/tutorial/([a-z]+)"', page.split("<script>")[0].split('class="hero')[-1])


def test_how_it_works_shows_every_guide(app, client):
    """How it Works: Getting started, the activities, then managing routes and events, for everyone; the plan
    badges say who can do what."""
    for c in (client(), client().signup("Ann", "ann@example.com", plan="free")):
        page = c.get("/tutorial").data.decode()
        assert guides_on(page) == ALL
        assert ">How It Works</h1>" in page and "Getting Started with CarRallys" in page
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
    assert "Getting Started with CarRallys" in start and 'href="/about#membership"' in start


def test_members_get_the_editor_in_tutorials(client):
    page = client().signup("Ann", "ann@example.com", plan="free").get("/tutorial/tsd").data.decode()
    assert 'href="/editor?example=simple"' in page and "Building a route needs a free account." not in page


def test_open_in_the_editor_is_gone(app, client):
    """The old "Open in the editor" went to the scratch editor; old links now land on the route's page,
    where Copy Route makes a copy of your own (phase 2, step 6)."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    cy = client().signup("Cy", "cy@example.com", plan="free")
    r = cy.get(f"/routes/{rid}/open")
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/routes/{rid}")
    assert f'href="/routes/{rid}/open"' not in cy.get(f"/routes/{rid}").data.decode()


def test_a_copy_of_a_tutorial_example(app, client):
    cy = client().signup("Cy", "cy@example.com", plan="free")
    r = cy.get("/editor?example=photo")
    rid = int(r.headers["Location"].split("/")[2])
    again = cy.get("/editor?example=photo")
    assert again.headers["Location"] == r.headers["Location"]                    # the same copy each time
    mine = row(app, "SELECT * FROM routes WHERE id = ?", rid)
    assert mine["visibility"] == "private" and mine["kind"] == "photo" and mine["source_ref"] == "example:photo"
    assert row(app, "SELECT COUNT(*) AS n FROM route_stops s JOIN routes r ON r.current_version_id = s.route_version_id "
                    "WHERE r.id = ?", rid)["n"] > 0                                 # its photo spots came along
    assert "Make me a copy of this example" in cy.get("/tutorial/photo").data.decode()
    visitor = client().get("/editor?example=photo")
    assert "tab=signup" in visitor.headers["Location"]


def test_registration_guide_pictures_exist(client):
    import pathlib
    import re as re_mod
    page = client().get("/tutorial/registration").data.decode()
    files = re_mod.findall(r'/static/tutorial/(reg-[a-z-]+\.png)', page)
    assert len(files) >= 14
    here = pathlib.Path(__file__).resolve().parent.parent / "tsd_rally" / "static" / "tutorial"
    assert all((here / f).exists() for f in files), [f for f in files if not (here / f).exists()]


def test_the_group_drive_tutorial_has_its_video(client):
    """The Group drive video (YouTube, the privacy-enhanced player) at the top of its tutorial, and a link to it
    from Map & Measure in the Your routes tutorial."""
    c = client()
    page = c.get("/tutorial/drive").data.decode()
    assert 'src="https://www.youtube-nocookie.com/embed/DeONcCeObVQ?rel=0"' in page and 'id="video"' in page
    assert 'href="https://youtu.be/DeONcCeObVQ"' in page
    routes = c.get("/tutorial/routes").data.decode()
    assert 'href="/tutorial/drive#video"' in routes
