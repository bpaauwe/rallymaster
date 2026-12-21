"""New event is a page of its own, like New route (no form folded into My routes & events)."""
from test_route_management import make_route, row


def test_new_event_page(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    dash = bob.get("/dashboard").get_data(as_text=True)
    assert '<a class="btn primary" href="/routes/new">+ New course</a>' in dash
    assert '>New route</a>' not in dash.split('<nav class="sn-links"')[1].split("</nav>")[0]     # not in the top menu
    home = bob.get("/").get_data(as_text=True)          # the home page: no intro line and no New route button
    anon = client().get("/").get_data(as_text=True)
    assert "run it again" not in home and "Search our public list" not in anon and '+ New course</a>' not in home
    assert '<a class="btn primary" href="/events/new">+ New event</a>' in dash and 'id="new-event"' not in dash
    page = bob.get("/events/new").get_data(as_text=True)
    assert "<h1" in page and "New event" in page and f'<option value="{rid}" data-live="0" data-choose="0">Autumn Classic (v1, TSD rally)' in page
    assert f'<option value="{rid}" data-live="0" data-choose="0" selected>' in bob.get(f"/events/new?route={rid}").get_data(as_text=True)
    assert f'href="/events/new?route={rid}">Create an event</a>' in bob.get(f"/routes/{rid}").get_data(as_text=True)
    r = bob.post("/events/new", {"club_id": 1, "route_id": "", "title": "Kept", "event_date": "2027-10-02"})
    assert r.status_code == 400 and "Choose a course for the event." in r.get_data(as_text=True)
    assert 'value="Kept"' in r.get_data(as_text=True)                     # what was typed is kept
    r = bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "", "event_date": "2027-10-02"})
    assert r.headers["Location"].endswith("/events/1")
    assert row(app, "SELECT title FROM events")["title"] == "Autumn Classic"


def test_every_member_gets_the_page(app, client, make_club):
    amy = client().signup("Amy", "amy@example.com", plan="free")       # Free, in no club: her own, on paper
    page = amy.get("/events/new").get_data(as_text=True)
    assert '<option value="personal">My own events</option>' in page and "run on paper on Free" in page
    assert "+ New event" in amy.get("/dashboard").get_data(as_text=True)
    assert client().get("/events/new").status_code == 302                   # visitors sign in first


def test_tutorials_have_the_top_menu(app, client):
    page = client().get("/tutorial/markers").get_data(as_text=True)
    assert '<header class="sn-bar">' in page and 'aria-current="page">How it Works</a>' in page and "Back to the app" not in page
    assert '<a href="/tutorial">&larr; All tutorials</a>' in page
    bob = client().signup("Bob", "bob@example.com")
    assert '>My Dashboard</a>' in bob.get("/tutorial").get_data(as_text=True)


def test_the_site_version_shows_only_on_site_admin(app, client, master):
    import version
    for url in ("/admin/users", "/admin/clubs", "/admin/routes"):
        assert f"CarRallys version {version.VERSION}" in master.get(url).get_data(as_text=True)
    assert version.VERSION not in master.get("/dashboard").get_data(as_text=True)
    bob = client().signup("Bob", "bob@example.com")
    assert version.VERSION not in bob.get("/dashboard").get_data(as_text=True)
    assert version.VERSION not in client().get("/").get_data(as_text=True)
