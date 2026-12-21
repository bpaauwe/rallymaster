"""Long lists on My routes & events (1.1.0): search and filters past a threshold, remembered filters."""
import json

from test_route_management import make_route, row


def setup_lists(app, client, make_club, n_routes=14, n_events=8):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    make_club("Sierra Rally Club", "bob@example.com")
    rids = [make_route(bob, f"Route {i:02d}") for i in range(n_routes)]
    for i in range(n_events):
        bob.post("/events/new", {"club_id": 1 + i % 2, "route_id": rids[i], "title": f"Event {i:02d}", "event_date": "2027-01-01"})
    import db
    with app.app_context():
        db.run("UPDATE events SET status = 'closed' WHERE title IN ('Event 00', 'Event 01', 'Event 02')")
    return bob


def test_short_lists_have_no_tools(app, client, make_club):
    bob = setup_lists(app, client, make_club, n_routes=3, n_events=2)
    page = bob.get("/dashboard").get_data(as_text=True)
    assert "data-search" not in page and 'data-list="events"' in page and "lists.js" in page


def test_long_lists_have_search_and_filters(app, client, make_club):
    bob = setup_lists(app, client, make_club)
    page = bob.get("/dashboard").get_data(as_text=True)
    assert 'placeholder="Search events, clubs, courses"' in page and 'placeholder="Search courses"' in page
    assert 'data-value="upcoming" aria-pressed="true">Upcoming<span class="n" data-n="upcoming">5</span>' in page   # the default
    assert 'data-n="past">3</span>' in page and 'data-n="all">8</span>' in page
    assert '<select class="lt-sel" data-filter="club"' in page                       # events in two clubs
    assert 'data-filter="kind"' not in page                                           # every route is a TSD rally
    assert 'data-text="event 05 sierra rally club route 05" data-when="upcoming" data-club="Sierra Rally Club"' in page
    assert 'data-box="6"' in page and 'data-box="12"' in page


def test_filters_are_remembered(app, client, make_club):
    bob = setup_lists(app, client, make_club)
    assert bob.post("/dashboard/lists", {"table": "events", "when": "past", "club": "Example SCC", "all_rows": "1"}).status_code == 204
    page = bob.get("/dashboard").get_data(as_text=True)
    assert 'data-value="past" aria-pressed="true"' in page and '<option selected>Example SCC</option>' in page
    assert 'id="my-events" data-list="events" data-box="6" data-phone="6" data-all-rows' in page
    bob.post("/dashboard/lists", {"table": "events", "when": "nonsense"})              # a bad value falls back
    assert 'data-value="upcoming" aria-pressed="true"' in bob.get("/dashboard").get_data(as_text=True)
    assert bob.post("/dashboard/lists", {"table": "users"}).status_code == 400
    prefs = json.loads(row(app, "SELECT prefs FROM users WHERE email = 'bob@example.com'")["prefs"])
    assert prefs["filter_events"] == {"when": "upcoming", "club": "", "all_rows": False}


def test_saving_needs_the_form_token(app, client, make_club):
    bob = setup_lists(app, client, make_club, n_routes=1, n_events=0)
    r = bob.c.post("/dashboard/lists", data={"table": "events", "when": "past"})
    assert r.status_code == 400
