"""New event is a page of its own, like New route (no form folded into My routes & events)."""
from test_route_management import make_route, row


def test_new_event_page(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    dash = bob.get("/dashboard").get_data(as_text=True)
    assert '<a class="btn primary" href="/routes/new">+ New route</a>' in dash
    assert '<a class="btn primary" href="/events/new">+ New event</a>' in dash and 'id="new-event"' not in dash
    page = bob.get("/events/new").get_data(as_text=True)
    assert "<h1" in page and "New event" in page and f'<option value="{rid}" data-live="0">Autumn Classic (v1, TSD rally)' in page
    assert f'<option value="{rid}" data-live="0" selected>' in bob.get(f"/events/new?route={rid}").get_data(as_text=True)
    assert f'href="/events/new?route={rid}">Create an event</a>' in bob.get(f"/routes/{rid}").get_data(as_text=True)
    r = bob.post("/events/new", {"club_id": 1, "route_id": "", "title": "Kept", "event_date": "2027-10-02"})
    assert r.status_code == 400 and "Choose a route for the event." in r.get_data(as_text=True)
    assert 'value="Kept"' in r.get_data(as_text=True)                     # what was typed is kept
    r = bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "", "event_date": "2027-10-02"})
    assert r.headers["Location"].endswith("/events/1")
    assert row(app, "SELECT title FROM events")["title"] == "Autumn Classic"


def test_only_organizers_get_the_page(app, client, make_club):
    amy = client().signup("Amy", "amy@example.com")
    r = amy.get("/events/new")
    assert r.status_code == 302 and "+ New event" not in amy.get("/dashboard").get_data(as_text=True)
