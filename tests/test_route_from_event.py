"""The route page reached from an event is for looking the route over (no sheets, downloads or
Create an event), with breadcrumbs through the event; and a route that ends in a transit zone just
ends."""
import pytest

from conftest import set_stage  # noqa: F401
from test_route_management import make_route, row

TSD = """[ODO]
0.00 | Start
1.00 | Odo check | 30
[RALLY]
0.00 | Out of the lot | 30
2.00 | LEFT at the barn
[TRANSIT: To lunch]
3.00 | RIGHT into the park
"""


@pytest.fixture()
def event(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Autumn Classic", TSD)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Autumn Classic 2027", "event_date": "2027-10-02"})
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, rid, eid


def test_from_the_library_the_page_is_whole(app, event):
    bob, rid, eid = event
    page = bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert "Print-ready sheets" in page and "Download ▾" in page and "Create an event" in page
    assert '>Route library</a> /' in page and "Back to the event" not in page


def test_from_the_event_it_is_for_looking_over(app, event):
    bob, rid, eid = event
    ev = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert f'href="/routes/{rid}?event={eid}">View route</a>' in ev
    page = bob.get(f"/routes/{rid}?event={eid}").get_data(as_text=True)
    assert "Print-ready sheets" not in page and "Download ▾" not in page and "Create an event" not in page
    assert "Open in editor" in page and "Version history" in page and "Back to the event: Autumn Classic 2027" in page
    assert f'<a href="/dashboard">My events</a> /\n <a href="/events/{eid}">Autumn Classic 2027</a> /' in page
    # the pages within the route keep the event's path
    v = bob.get(f"/routes/{rid}/v/1").get_data(as_text=True)
    assert f'<a href="/events/{eid}">Autumn Classic 2027</a> /' in v and "/ version 1</nav>" in v
    # the library forgets the event: the route page is whole again
    bob.get("/")
    assert "Print-ready sheets" in bob.get(f"/routes/{rid}").get_data(as_text=True)


def test_a_route_that_ends_in_a_transit_zone_just_ends(app, event):
    bob, rid, eid = event
    for mode in ("participant", "master"):
        r = bob.post("/generate", {"data": TSD, "kind": "tsd", "mode": mode, "title": "T"})
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert "RIGHT into the park" in html and "End of transit zone" not in html
